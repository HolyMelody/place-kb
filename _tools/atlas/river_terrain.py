"""宾居河地图与汇水复算。读取本地图集缓存，写入新的 JSON，不改原栅格。"""
import argparse
import hashlib
import json
import math
from pathlib import Path

import numpy as np
from shapely.geometry import LineString, Point, box
from shapely.ops import unary_union


OUTPUT = Path(__file__).resolve().parents[2] / "02-自然/地形水系/宾居河_汇水复核.json"
INPUTS = {
    "vol3/dem_route.npy": "9de2a67f70de8ab2aac10676556b188a9e2cdab56adef44acc2644aae02dd0e1",
    "vol3/tiles/12/3188/1743.png": "9aa8e86bd15d624ea1e24318ff9774561c50fb23bb59bd1e9ca658a083d3be46",
    "vol3/tiles/12/3188/1744.png": "06030bf8968ecc9229ee7b38f773ad7a4b9a305e08b02a7aca830e5f9508e1fd",
    "vol3/tiles/12/3188/1745.png": "b63c1af2c886d7bb5b9d039f857def232e11d4b10f89b112dfb8e6765b250ba7",
    "vol3/tiles/12/3188/1746.png": "de7c85eddc0cb1be7cd6ff17fc3702bc7e8d30fc19c2510d1ac707bd5d53ceae",
    "vol3/tiles/12/3188/1747.png": "47ea9b48c6e1a5583725a606e5289de8a056566bf0510aa77adf6a7b838dfe16",
    "vol3/tiles/12/3188/1748.png": "86db48e618a422fff90d137e82f155a67f831025cfa2bbeb17be39e0907a9b7a",
    "osm/water.json": "1b26158ea91ca21aa5b8b59b4f4443a97325466bf6132c3ea76b2e11718493d1",
    "vol3/watershed30.npz": "f4f8653187d6a3a5723656286c892fd709c802e6d4f71cad13b7e0e1c910f9e2",
    "vol3/meta30.json": "aa5db9c3d3eababd38849a53f36bb3725a72619093d6527e3c5509a78864bc43",
}
PLACES = {"沙中村": [100.457622, 25.710283], "龙口村委会": [100.477173, 25.709282]}
DIRS = [(-1, 0), (-1, 1), (0, 1), (1, 1), (1, 0), (1, -1), (0, -1), (-1, -1)]


def d8(w, sx, sy):
    """Follow figs3_calc.py's direction order for ties."""
    ny, nx = w.shape
    best = np.zeros_like(w)
    down = np.full(w.shape, -1, dtype=np.int32)
    index = np.arange(w.size, dtype=np.int32).reshape(w.shape)
    for dy, dx in DIRS:
        source = (slice(max(0, -dy), ny - max(0, dy)), slice(max(0, -dx), nx - max(0, dx)))
        target = (slice(max(0, dy), ny - max(0, -dy)), slice(max(0, dx), nx - max(0, -dx)))
        drop = (w[source] - w[target]) / math.hypot(dy * sy, dx * sx)
        take = drop > best[source]
        down[source][take] = index[target][take]
        best[source][take] = drop[take]
    return down.ravel()


def outline(upstream, nx, meta, west_cols, cell_size_m, tolerance=2):
    """Union row runs in grid coordinates, then simplify for the overview map."""
    rectangles = []
    for row, used in enumerate(upstream.reshape(-1, nx)):
        if not used.any():
            continue
        edges = np.flatnonzero(np.diff(np.r_[False, used, False]))
        for start, stop in zip(edges[::2], edges[1::2]):
            rectangles.append(box(start - .5, row - .5, stop - .5, row + .5))
    exact = unary_union(rectangles)
    if not exact.is_valid or exact.area != int(upstream.sum()):
        raise ValueError("Catchment outline differs from raster count")
    simplified = exact.simplify(tolerance, preserve_topology=True)
    change = abs(simplified.area - exact.area) / exact.area
    if not simplified.is_valid or change > .01:
        raise ValueError("Catchment outline simplification changed the area")
    dlon = (meta["lon1"] - meta["lon0"]) / (meta["nx"] - 1)
    dlat = (meta["lat1"] - meta["lat0"]) / (meta["ny"] - 1)

    def ring(coords):
        return [[round(meta["lon0"] + (col - west_cols) * dlon, 7),
                 round(meta["lat1"] - row * dlat, 7)] for col, row in coords]

    polygons = simplified.geoms if simplified.geom_type == "MultiPolygon" else [simplified]
    return {
        "display_simplification_grid_cells": tolerance,
        "approx_display_simplification_m": round(tolerance * max(cell_size_m)),
        "area_difference_percent": round(change * 100, 4),
        "geometry": {"type": "MultiPolygon", "coordinates": [
            [ring(p.exterior.coords)] + [ring(hole.coords) for hole in p.interiors]
            for p in sorted(polygons, key=lambda p: (-p.area, p.bounds))
        ]},
    }


def extend_west(cache, meta, dem, original_w, outlet, sx, sy, tributaries, partition=None):
    """Use the existing uncropped west tiles. Hold the eastern 1000+ columns fixed."""
    from PIL import Image
    from scipy.ndimage import gaussian_filter

    x = int(((meta["lon0"] + 180) / 360 * 4096 - 3188) * 256)
    lat = math.radians(meta["lat1"])
    y = int(((1 - math.asinh(math.tan(lat)) / math.pi) * 2048 - 1743) * 256)
    tiles = []
    for row in range(1743, 1749):
        path = cache / "vol3/tiles/12/3188" / f"{row}.png"
        with Image.open(path) as im:
            rgb = np.asarray(im.convert("RGB"), dtype=float)
        tiles.append(rgb[:, :, 0] * 256 + rgb[:, :, 1] + rgb[:, :, 2] / 256 - 32768)
    west = np.vstack(tiles)[y:y + original_w.shape[0]]
    if not np.array_equal(west[:, x:], dem[:, :256 - x]):
        raise ValueError("Terrarium tile seam mismatch")
    raw = np.hstack((west[:, :x], dem))
    route = np.load(cache / "vol3/dem_route.npy").astype(float)
    # Extend the same smoothing through the old clip boundary without adding channel burns.
    cut = 96
    filtered = gaussian_filter(raw[:, :x + cut + 5], 1.0)
    if not np.allclose(filtered[:, x + 5:x + cut], route[:, 5:cut], atol=0.001, rtol=0):
        raise ValueError("Western strip differs from unburned DEM")
    ground = filtered[:, :x + cut]
    filled = ground.copy()
    filled[1:-1, 1:-1] = 5000
    filled[:, -1] = original_w[:, cut - 1]
    for _ in range(800):
        previous = filled[1:-1, 1:-1].copy()
        low = np.minimum.reduce([filled[1 + dr:filled.shape[0] - 1 + dr,
                                        1 + dc:filled.shape[1] - 1 + dc] for dr, dc in DIRS])
        filled[1:-1, 1:-1] = np.maximum(ground[1:-1, 1:-1], low + 0.10)
        if np.array_equal(previous, filled[1:-1, 1:-1]):
            break
    else:
        raise ValueError("West-side fill did not converge")
    expanded = np.hstack((filled.astype(np.float32), original_w[:, cut:]))
    seam_delta = np.abs(expanded[:, x + cut - 5:x + cut] - original_w[:, cut - 5:cut])
    down = d8(expanded, sx, sy)
    ny, nx = expanded.shape
    r, c = divmod(outlet, original_w.shape[1])
    sink = r * nx + c + x
    upstream = np.zeros(expanded.size, dtype=bool)
    upstream[sink] = True
    order = []
    stack = [sink]
    while stack:
        index = stack.pop()
        row, col = divmod(index, nx)
        order.append(index)
        for dr, dc in DIRS:
            if 0 <= row + dr < ny and 0 <= col + dc < nx:
                other = index + dr * nx + dc
                if down[other] == index:
                    upstream[other] = True
                    stack.append(other)
    rows, cols = np.where(upstream.reshape(expanded.shape))
    margin = min(rows.min(), cols.min(), ny - 1 - rows.max(), nx - 1 - cols.max())
    # Only upstream cells and their neighbours can affect this basin.
    seam_rows = upstream.reshape(expanded.shape)[:, x + cut - 6:x + cut + 1].any(axis=1)
    seam_rows = np.convolve(seam_rows.astype(int), [1, 1, 1], mode="same") > 0
    if margin <= 0 or np.any(seam_delta[seam_rows] > 0.001):
        raise ValueError("Expanded basin touches a seam mismatch or the grid edge")
    counts = upstream.astype(np.int32)
    for index in reversed(order[1:]):
        counts[down[index]] += counts[index]
    if counts[sink] != len(rows):
        raise ValueError("Expanded accumulation differs from upstream count")
    for branch in tributaries:
        br, bc = branch["branch_first_cell"]["row_col"]
        jr, jc = branch["confluence"]["row_col"]
        leaf = br * nx + bc + x
        confluence = jr * nx + jc + x
        if not upstream[leaf] or down[leaf] != confluence:
            raise ValueError("A tributary now takes a different route")
        branch["extended_branch_km2"] = round(float(counts[leaf] * (sx * sy / 1e6)), 5)
    if partition is not None:
        partition(meta, expanded.shape, x, sx, sy, order, down, counts, tributaries)
    return {
        "extra_west_columns": x,
        "boundary_margin_cells": int(margin),
        "upstream_cell_count": len(rows),
        "upstream_cells_outside_old_clip": int(np.sum(cols < x)),
        "extended_catchment_km2": round(len(rows) * sx * sy / 1e6, 5),
    }, outline(upstream, nx, meta, x, (sx, sy))


def analyze(cache, partition=None):
    for filename, expected in INPUTS.items():
        if hashlib.sha256((cache / filename).read_bytes()).hexdigest() != expected:
            raise ValueError(f"Snapshot changed: {filename}")
    meta = json.loads((cache / "vol3/meta30.json").read_text(encoding="utf-8"))
    with np.load(cache / "vol3/watershed30.npz") as data:
        w = data["W"].astype(float)
        acc = data["acc_area"].ravel().astype(float)
        dem = data["dem"].ravel()
    ny, nx = w.shape
    sx, sy = meta["sx"], meta["sy"]
    cell_area = sx * sy / 1e6
    origin = np.array([meta["lon0"], meta["lat1"]])
    scale = np.array([sx * (nx - 1) / (meta["lon1"] - meta["lon0"]),
                      sy * (ny - 1) / (meta["lat1"] - meta["lat0"])])

    def ll(xy):
        return (origin + np.array(xy) / scale).round(7).tolist()

    def xy(index):
        row, col = divmod(index, nx)
        return np.array([col * sx, -row * sy])

    osm = json.loads((cache / "osm/water.json").read_text(encoding="utf-8"))
    ways = {e["id"]: e for e in osm["elements"] if e["type"] == "way"}

    def way(way_id):
        e = ways[way_id]
        return {"id": way_id, "name": e["tags"].get("name"),
                "coordinates": [[p["lon"], p["lat"]] for p in e["geometry"]]}

    river = way(391247200)
    west = way(839422876)
    before, after = way(36715634), way(391247203)
    junction = river["coordinates"][-1]
    if not (before["coordinates"][-1] == junction == after["coordinates"][0]
            and west["coordinates"][-1] == river["coordinates"][0]):
        raise ValueError("Check OSM contacts")
    line = LineString((river["coordinates"] - origin) * scale)
    river["length_km"] = round(line.length / 1000, 2)
    places = {}
    for name, coordinate in PLACES.items():
        point = Point((coordinate - origin) * scale)
        station = line.project(point)
        places[name] = {
            "representative_point": coordinate,
            "nearest_named_river_point": ll(line.interpolate(station).coords[0]),
            "distance_m": round(line.distance(point)),
            "station_m_from_west_end": round(station),
        }

    down = d8(w, sx, sy)
    outlet = 445 * nx + 843
    joined = int(down[outlet])
    if divmod(joined, nx) != (444, 844):
        raise ValueError("River junction changed")

    def node(index):
        return {
            "row_col": list(divmod(index, nx)),
            "point": ll(xy(index)),
            "dem_elevation_m": float(dem[index]),
            "catchment_km2": round(float(acc[index]), 5),
        }

    def incoming(index):
        row, col = divmod(index, nx)
        neighbors = []
        for dr, dc in DIRS:
            if 0 <= row + dr < ny and 0 <= col + dc < nx:
                other = index + dr * nx + dc
                if down[other] == index:
                    neighbors.append(other)
        return sorted(neighbors, key=lambda j: acc[j], reverse=True)

    def trace(index):
        path = [index]
        while upstream := incoming(path[-1]):
            path.append(upstream[0])
        return path

    # Test closure at every upstream cell, not only at the outlet.
    cells = np.rint(acc / cell_area).astype(int)
    margin = min(ny, nx)
    count = 0
    edge = []
    stack = [outlet]
    while stack:
        current = stack.pop()
        row, col = divmod(current, nx)
        margin = min(margin, row, ny - 1 - row, col, nx - 1 - col)
        if row in (0, ny - 1) or col in (0, nx - 1):
            edge.append(current)
        count += 1
        parents = incoming(current)
        if 1 + sum(cells[j] for j in parents) != cells[current]:
            raise ValueError(f"Accumulation mismatch at {(row, col)}")
        stack.extend(parents)
    if count != cells[outlet]:
        raise ValueError("Inconsistent catchment")

    main = trace(outlet)
    main_line = LineString([xy(j) for j in reversed(main)])
    tributaries = []
    for current in reversed(main[:-1]):
        upstream = incoming(current)
        point = Point(xy(current))
        offset = line.distance(point)
        station = line.project(point)
        local = [name for name, place in places.items()
                 if abs(station - place["station_m_from_west_end"]) <= 1000 and offset <= 250]
        for other in upstream[1:]:
            area = float(acc[other])
            if area < 7 and (not local or area < 0.7):
                continue
            branch = LineString([xy(j) for j in [current] + trace(other)])
            sample = branch.interpolate(400).coords[0]
            dx, dy = sample - xy(current)
            azimuth = math.degrees(math.atan2(dx, dy)) % 360
            direction = ("北", "东北", "东", "东南", "南", "西南", "西", "西北")[round(azimuth / 45) % 8]
            tributaries.append({
                "confluence": node(current),
                "branch_first_cell": node(other),
                "main_inflow_catchment_km2": round(float(acc[upstream[0]]), 5),
                "catchment_km2": round(area, 5),
                "direction_400m_upstream": direction,
                "upstream_400m_point": ll(sample),
                "length_km": round(branch.length / 1000, 3),
                "near_representative_places": local,
                "distance_to_named_osm_way_m": round(offset),
                "coordinates": ll(branch.simplify(55, preserve_topology=False).coords),
            })
    extended, basin_outline = extend_west(cache, meta, dem.reshape(w.shape), w, outlet, sx, sy, tributaries, partition)
    return {
        "version": 1,
        "coordinate_order": "WGS84 longitude, latitude",
        "input_sha256": INPUTS,
        "osm": {
            "attribution": "© OpenStreetMap contributors, ODbL 1.0",
            "attribution_url": "https://www.openstreetmap.org/copyright",
            "snapshot_utc": osm["osm3s"]["timestamp_osm_base"],
            "named_binjuriver": river,
            "unnamed_join_at_west_end": west,
            "sangyuan_upstream_way": before,
            "sangyuan_downstream_way": after,
            "confluence": junction,
            "representative_points": places,
        },
        "model": {
            "method": "D8 on conditioned Terrarium DEM; OSM-informed, not independent",
            "cell_size_m": [round(sx, 4), round(sy, 4)],
            "outlet_before_osm_confluence": node(outlet),
            "next_cell_with_sangyuan_inflow": node(joined),
            "extension_check": extended,
            "catchment_display_outline": basin_outline,
            "outlet_check": {
                "verified_upstream_cell_count": count,
                "recomputed_catchment_km2": round(count * cell_area, 5),
                "boundary_margin_cells": margin,
                "boundary_touch_count": len(edge),
                "boundary_points": [ll(xy(k)) for k in edge],
            },
            "model_to_osm_confluence_distance_m": round(np.linalg.norm(xy(joined) - (junction - origin) * scale)),
            "line_simplification_tolerance_m": 55,
            "main_trace": {
                "model_head": node(main[-1]),
                "length_km": round(main_line.length / 1000, 3),
                "coordinates": ll(main_line.simplify(55, preserve_topology=False).coords),
            },
            "tributary_selection": {
                "min_catchment_km2": 7,
                "min_local_catchment_km2": 0.7,
                "max_station_distance_from_place_m": 1000,
                "max_local_offset_from_osm_way_m": 250,
            },
            "tributaries": tributaries,
        },
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, default=Path("C:/tmp/geo"))
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    payload = analyze(args.cache)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(args.output, payload["model"]["extension_check"])
