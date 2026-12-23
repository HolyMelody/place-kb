# -*- coding: utf-8 -*-
"""ESA WorldCover 2021 v200 10m 土地覆盖：裁宾居镇界，逐类算面积。

面积算法：源栅格 EPSG:4326、约 8.33e-5 度/像素。逐行按该行中心纬度算
cos 变化的地面面积（每像素 = dLat*h * dLon*h * cos(lat)，h=每度米数），
再乘该行落在镇界内的像素数。镇域 18km 跨度内该法误差 <0.05%。
"""
import json
import math

import numpy as np
import rasterio
from rasterio.features import rasterize
from rasterio.windows import from_bounds

URL = ("https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/"
       "ESA_WorldCover_10m_2021_v200_N24E099_Map.tif")
BD = r"D:\Place\人类阅读\_map\boundary.json"
OUT = r"C:\tmp\esa"

b = json.load(open(BD, encoding="utf-8"))
f = b["features"][0]
gj = f["geojson"]
bb = [float(x) for x in f["boundingbox"]]  # [south, north, west, east]
ring = gj["coordinates"][0]
xs = [p[0] for p in ring]
ys = [p[1] for p in ring]
print("geojson", gj["type"], "rings", len(gj["coordinates"]), "pts", len(ring))
print("ring bbox lon %.5f..%.5f lat %.5f..%.5f" % (min(xs), max(xs), min(ys), max(ys)))

PAD = 0.004
left, right = min(xs) - PAD, max(xs) + PAD
bottom, top = min(ys) - PAD, max(ys) + PAD

with rasterio.open(URL) as ds:
    print("src", ds.crs, ds.width, ds.height, ds.dtypes[0], ds.nodata)
    win = from_bounds(left, bottom, right, top, ds.transform).round_offsets().round_lengths()
    data = ds.read(1, window=win)
    tr = ds.window_transform(win)
    print("window", data.shape, "res %.6f,%.6f" % (tr.a, tr.e))

vals, counts = np.unique(data, return_counts=True)
print("raw classes:", dict(zip(vals.tolist(), counts.tolist())))

h, w = data.shape
mask = rasterize([(gj, 1)], out_shape=(h, w), transform=tr, fill=0, dtype="uint8")
print("mask px", int(mask.sum()), "of", h * w)

# 每行像素面积
lat_center = tr.f + (np.arange(h) + 0.5) * tr.e
R = 6371008.8
h_deg = math.pi / 180.0 * R
dlat = abs(tr.e)
dlon = abs(tr.a)
row_px_m2 = (dlat * h_deg) * (dlon * h_deg * np.cos(np.radians(lat_center)))

NAMES = {
    10: "Tree cover 树冠覆盖（林/果园成林）",
    20: "Shrubland 灌丛",
    30: "Grassland 草地",
    40: "Cropland 耕地",
    50: "Built-up 建成区",
    60: "Bare/sparse 裸地·稀疏",
    70: "Snow/ice 雪冰",
    80: "Water 水体",
    90: "Herbaceous wetland 草本湿地",
    95: "Mangrove 红树林",
    100: "Moss/lichen 苔藓",
}

total = 0.0
rows = []
for c in vals:
    if c == 0:
        continue
    m = (mask == 1) & (data == c)
    if not m.any():
        continue
    km2 = float((m.sum(axis=1) * row_px_m2).sum() / 1e6)
    total += km2
    rows.append((int(c), NAMES.get(int(c), "cls%d" % c), km2, int(m.sum())))

rows.sort(key=lambda r: -r[2])
print("\n%-4s %-34s %9s %8s %7s" % ("cls", "name", "km2", "%", "px"))
for c, n, a, p in rows:
    print("%-4d %-34s %9.3f %7.2f%% %7d" % (c, n, a, a / total * 100, p))
print("\n镇界内合计 %.3f km2（对外口径全镇 158.23 km2）" % total)

json.dump({"total_km2": round(total, 3),
           "rows": [{"cls": c, "name": n, "km2": round(a, 3), "px": p} for c, n, a, p in rows]},
          open(OUT + r"\stat.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
np.save(OUT + r"\cls.npy", data)
np.save(OUT + r"\mask.npy", mask)
meta = {"transform": list(tr)[:6], "shape": [h, w], "left": left, "bottom": bottom,
        "right": right, "top": top, "src": URL}
json.dump(meta, open(OUT + r"\meta.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("saved npy + meta")
