"""Match fixed place points and their 150 m neighbourhoods to D8 tributary zones."""
import argparse
import hashlib
import json
import math
from pathlib import Path

import numpy as np

from river_terrain import INPUTS, PLACES, analyze, outline


PLACES_HASH = "ab979d72dc51b9948ac39b29ead8ad12189c82dfab99b56a340b7e54e30e1564"
OUTPUT = Path(__file__).resolve().parents[2] / "02-自然/地形水系/宾居河_上游地名对照.json"
RADIUS = 150


def run(cache):
    raw = (cache / "osm/places.json").read_bytes()
    if hashlib.sha256(raw).hexdigest() != PLACES_HASH:
        raise ValueError("Place snapshot changed")
    osm = json.loads(raw)
    points = [
        (e["tags"]["name"], [e["lon"], e["lat"]], e["id"])
        for e in osm["elements"]
        if e["type"] == "node" and e.get("tags", {}).get("name") not in (None, "", "村庄")
    ] + [(name, xy, None) for name, xy in PLACES.items()]
    result = {}

    def partition(meta, shape, west, sx, sy, order, down, counts, branches):
        ny, nx = shape
        seeds = {
            row * nx + col + west: number
            for number, b in enumerate(branches, 1)
            for row, col in [b["branch_first_cell"]["row_col"]]
        }
        if len(seeds) != len(branches):
            raise ValueError("Tributary seeds overlap")
        labels = np.full(ny * nx, -1, dtype=np.int8)
        labels[order[0]] = 0
        for i in order[1:]:
            labels[i] = seeds.get(i, labels[down[i]])
        if np.any(labels[order] < 0):
            raise ValueError("Some upstream cells were not assigned")
        groups = np.bincount(labels[order], minlength=len(branches) + 1)
        if groups.sum() != len(order) or any(groups[n] != counts[i] for i, n in seeds.items()):
            raise ValueError("Partition must reproduce every branch count and the outlet total")
        dlon = (meta["lon1"] - meta["lon0"]) / (meta["nx"] - 1)
        dlat = (meta["lat1"] - meta["lat0"]) / (meta["ny"] - 1)
        rows = []
        for name, (lon, lat), osm_id in sorted(points, key=lambda p: (p[1][0], p[1][1])):
            xf, yf = (lon - meta["lon0"]) / dlon + west, (meta["lat1"] - lat) / dlat
            x, y = round(xf), round(yf)
            if not (0 <= x < nx and 0 <= y < ny):
                continue
            center = int(labels[y * nx + x])
            nearby = [
                int(labels[row * nx + col])
                for row in range(max(0, math.ceil(yf - RADIUS / sy)),
                                 min(ny, math.floor(yf + RADIUS / sy) + 1))
                for col in range(max(0, math.ceil(xf - RADIUS / sx)),
                                 min(nx, math.floor(xf + RADIUS / sx) + 1))
                if math.hypot((col - xf) * sx, (row - yf) * sy) <= RADIUS
            ]
            if center == -1 and max(nearby, default=-1) == -1 and osm_id is not None:
                continue
            rows.append({
                "name": name, "coordinate": [lon, lat], "osm_node": osm_id,
                "nearest_cell_group": center,
                "group_samples": {str(n): nearby.count(n) for n in sorted(set(nearby))},
            })
        result.update({
            "version": 1, "radius_m": RADIUS, "coordinate_order": "WGS84 longitude, latitude",
            "group_meanings": {"-1": "outside modeled basin", "0": "reaches the outlet without using the 12 selected tributary seeds",
                               "1-12": "candidate tributary number in west-to-east order"},
            "places_snapshot_utc": osm["osm3s"]["timestamp_osm_base"],
            "places_sha256": PLACES_HASH, "terrain_inputs": INPUTS,
            "group_cell_counts": [int(n) for n in groups],
            "group_areas_km2": [round(float(n) * sx * sy / 1e6, 5) for n in groups],
            "points": rows,
            "zones": [outline(labels == n, nx, meta, west, (sx, sy), tolerance=0)["geometry"]
                      for n in range(1, len(groups))],
        })

    analyze(cache, partition)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, default=Path("C:/tmp/geo"))
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    data = run(args.cache)
    args.output.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf8", newline="\n")
    print(args.output, len(data["points"]), data["group_cell_counts"])
