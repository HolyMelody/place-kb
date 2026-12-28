"""GeoD（geo-downloader）能力核对：沙中 AOI 的 OSM 要素与 DEM 抽样。

用途：给“工具能不能替我们下数据”这件事留一份可复算的实测记录。
做法：不依赖 GeoD 的 GUI，用同一批公开源把沙中 AOI 的数据拉一遍，
      再与库里已有的 vol3 地形缓存对账。

运行：C:\\tmp\\geo\\atlas-venv\\Scripts\\python.exe _tools/atlas/geod_aoi_check.py
输出：_tools/atlas/geod_aoi_check_result.json
"""

import hashlib
import io
import json
import math
import os
import ssl
import urllib.parse
import urllib.request

import numpy as np
from PIL import Image

# 沙中 AOI：与 人类阅读/_tools/build-tiles.py 的 05-shazhong 同口径
LON0, LAT0, LON1, LAT1 = 100.4490, 25.6740, 100.5200, 25.7140
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "geod_aoi_check_result.json")
CACHE = r"C:\tmp\geo\vol3"
CTX = ssl.create_default_context()
CTX.check_hostname = False
CTX.verify_mode = ssl.CERT_NONE
UA = {"User-Agent": "place-kb-aoi-check/1.0"}


def fetch(url, data=None, timeout=120):
    req = urllib.request.Request(url, data=data, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout, context=CTX) as r:
        return r.status, r.read()


def overpass():
    q = f"""
[out:json][timeout:90];
(
  way["waterway"]({LAT0},{LON0},{LAT1},{LON1});
  way["highway"]({LAT0},{LON0},{LAT1},{LON1});
  node["place"]({LAT0},{LON0},{LAT1},{LON1});
);
out tags center;
"""
    body = urllib.parse.urlencode({"data": q}).encode()
    status, raw = fetch("https://overpass-api.de/api/interpreter", data=body, timeout=180)
    js = json.loads(raw)
    els = js.get("elements", [])
    kinds = {}
    for e in els:
        tags = e.get("tags", {})
        if "waterway" in tags:
            k = "waterway:" + str(tags["waterway"])
        elif "highway" in tags:
            k = "highway:" + str(tags["highway"])
        else:
            k = "place:" + str(tags.get("place"))
        kinds[k] = kinds.get(k, 0) + 1
    top = sorted(kinds.items(), key=lambda kv: -kv[1])[:12]
    return {
        "http": status,
        "bytes": len(raw),
        "sha256": hashlib.sha256(raw).hexdigest(),
        "elements": len(els),
        "top_tags": dict(top),
    }


def lonlat_to_tile(lon, lat, z):
    n = 2 ** z
    x = int((lon + 180.0) / 360.0 * n)
    y = int((1.0 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2.0 * n)
    return x, y


def tile_lonlat(x, y, z):
    n = 2 ** z
    lon = x / n * 360.0 - 180.0
    lat = math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * y / n))))
    return lon, lat


def terrarium_dem(z):
    x0, y0 = lonlat_to_tile(LON0, LAT1, z)
    x1, y1 = lonlat_to_tile(LON1, LAT0, z)
    rows = []
    used = []
    for ty in range(y0, y1 + 1):
        row = []
        for tx in range(x0, x1 + 1):
            url = f"https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{tx}/{ty}.png"
            status, raw = fetch(url, timeout=90)
            img = Image.open(io.BytesIO(raw)).convert("RGB")
            arr = np.asarray(img).astype(np.float64)
            elev = arr[:, :, 0] * 256.0 + arr[:, :, 1] + arr[:, :, 2] / 256.0 - 32768.0
            row.append(elev)
            used.append({"z": z, "x": tx, "y": ty, "http": status, "bytes": len(raw)})
        rows.append(np.hstack(row))
    mosaic = np.vstack(rows)
    west, north = tile_lonlat(x0, y0, z)
    east, south = tile_lonlat(x1 + 1, y1 + 1, z)
    return mosaic, west, north, east, south, used


def sample(mosaic, west, north, east, south):
    h, w = mosaic.shape
    cols = ((np.array([LON0, LON1]) - west) / (east - west) * w).astype(int)
    rows = ((north - np.array([LAT1, LAT0])) / (north - south) * h).astype(int)
    sub = mosaic[rows[0]:rows[1], cols[0]:cols[1]]
    return {
        "shape": list(sub.shape),
        "min_m": round(float(sub.min()), 1),
        "max_m": round(float(sub.max()), 1),
        "mean_m": round(float(sub.mean()), 1),
    }


def compare_cached(stats):
    meta = json.load(open(os.path.join(CACHE, "meta30.json"), encoding="utf-8"))
    dem = np.load(os.path.join(CACHE, "dem30.npy"))
    nx, ny = meta["nx"], meta["ny"]
    lon0, lon1, lat0, lat1 = meta["lon0"], meta["lon1"], meta["lat0"], meta["lat1"]
    dlon = (lon1 - lon0) / nx
    dlat = (lat1 - lat0) / ny
    c0 = max(0, int((LON0 - lon0) / dlon))
    c1 = min(nx, int((LON1 - lon0) / dlon))
    r0 = max(0, int((lat1 - LAT1) / dlat))
    r1 = min(ny, int((lat1 - LAT0) / dlat))
    sub = dem[r0:r1, c0:c1]
    diff = sub.astype(float) - np.full(sub.shape, stats["mean_m"])
    return {
        "cached_shape": [int(sub.shape[0]), int(sub.shape[1])],
        "cached_min_m": round(float(sub.min()), 1),
        "cached_max_m": round(float(sub.max()), 1),
        "cached_mean_m": round(float(sub.mean()), 1),
        "mean_gap_vs_fresh_m": round(float(diff.mean()), 2),
    }


def main():
    osm = overpass()
    mosaic, west, north, east, south, tiles = terrarium_dem(13)
    stats = sample(mosaic, west, north, east, south)
    result = {
        "aoi": {"lon0": LON0, "lat0": LAT0, "lon1": LON1, "lat1": LAT1},
        "overpass": osm,
        "dem_tiles": {"zoom": 13, "count": len(tiles), "tiles": tiles},
        "dem_sand": stats,
        "dem_cached": compare_cached(stats),
        "sources": {
            "osm": "https://overpass-api.de/api/interpreter (ODbL, © OpenStreetMap contributors)",
            "dem": "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png",
        },
    }
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=1)
    print(json.dumps(result, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
