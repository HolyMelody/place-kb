# -*- coding: utf-8 -*-
"""第三部《水与流域》计算件：z12 大范围 DEM 平滑+河道灌网、填洼、D8、汇流累积、
流域/子流域、纵剖面、面积高程、洼地清单、固定点指标、风险网格。缓存于 vol3。"""
import urllib.request, math, io, os, json
import numpy as np
from PIL import Image
from scipy import ndimage
from scipy.ndimage import gaussian_filter

G = r"C:\tmp\geo"
V = os.path.join(G, "vol3")
os.makedirs(V, exist_ok=True)
TILE = os.path.join(V, "tiles")

Z = 12
LON0, LON1, LAT0, LAT1 = 100.28, 100.66, 25.47, 25.86
TOWN = (100.5208, 25.6908)
M = json.load(open(os.path.join(G, "dem_meta.json"), encoding="utf-8"))
LOC = (M["lon0"], M["lon1"], M["lat0"], M["lat1"])

osm_w = json.load(open(os.path.join(G, "osm", "water_slim.json"), encoding="utf-8"))
osm_p = json.load(open(os.path.join(G, "osm", "places_slim.json"), encoding="utf-8"))


def lon2x(lon, z=Z):
    return (lon + 180) / 360 * 2 ** z


def lat2y(lat, z=Z):
    r = math.radians(lat)
    return (1 - math.log(math.tan(r) + 1 / math.cos(r)) / math.pi) / 2 * 2 ** z


# ---------- 1. z12 瓦片拼接 ----------
cache_npy = os.path.join(V, "dem30.npy")
meta_path = os.path.join(V, "meta30.json")
if os.path.exists(cache_npy):
    dem0 = np.load(cache_npy).astype(np.float64)
    meta = json.load(open(meta_path, encoding="utf-8"))
    print("cached dem30", dem0.shape)
else:
    x0, x1 = int(lon2x(LON0)), int(lon2x(LON1))
    y0, y1 = int(lat2y(LAT1)), int(lat2y(LAT0))
    nx_t, ny_t = x1 - x0 + 1, y1 - y0 + 1
    mosaic = np.zeros((ny_t * 256, nx_t * 256), dtype=np.float32)
    for j, ty in enumerate(range(y0, y1 + 1)):
        for i, tx in enumerate(range(x0, x1 + 1)):
            tdir = os.path.join(TILE, str(Z), str(tx))
            os.makedirs(tdir, exist_ok=True)
            tp = os.path.join(tdir, f"{ty}.png")
            if os.path.exists(tp):
                d = open(tp, "rb").read()
            else:
                url = f"https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{Z}/{tx}/{ty}.png"
                for att in range(3):
                    try:
                        d = urllib.request.urlopen(url, timeout=30).read()
                        break
                    except Exception:
                        if att == 2:
                            raise
                open(tp, "wb").write(d)
            im = np.array(Image.open(io.BytesIO(d)).convert("RGB")).astype(np.float32)
            h = im[:, :, 0] * 256 + im[:, :, 1] + im[:, :, 2] / 256 - 32768
            mosaic[j * 256:(j + 1) * 256, i * 256:(i + 1) * 256] = h
    px_x0 = int((lon2x(LON0) - x0) * 256)
    px_x1 = int((lon2x(LON1) - x0) * 256)
    px_y0 = int((lat2y(LAT1) - y0) * 256)
    px_y1 = int((lat2y(LAT0) - y0) * 256)
    dem0 = mosaic[px_y0:px_y1, px_x0:px_x1].astype(np.float64)
    ny, nx = dem0.shape
    sx = (LON1 - LON0) / (nx - 1) * 111320 * math.cos(math.radians((LAT0 + LAT1) / 2))
    sy = (LAT1 - LAT0) / (ny - 1) * 110540
    meta = {"lon0": LON0, "lon1": LON1, "lat0": LAT0, "lat1": LAT1,
            "nx": int(nx), "ny": int(ny), "sx": sx, "sy": sy,
            "zmin": float(dem0.min()), "zmax": float(dem0.max())}
    np.save(cache_npy, dem0.astype(np.float32))
    json.dump(meta, open(meta_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("mosaic dem30", dem0.shape, round(sx, 2), round(sy, 2))

ny, nx = dem0.shape
SX, SY = meta["sx"], meta["sy"]
CELL_A = SX * SY


def rowlat(r):
    return LAT1 - r / (ny - 1) * (LAT1 - LAT0)


def collon(c):
    return LON0 + c / (nx - 1) * (LON1 - LON0)


def nearest_cell(lon, lat):
    cc = int(round((lon - LON0) / (LON1 - LON0) * (nx - 1)))
    rr = int(round((LAT1 - lat) / (LAT1 - LAT0) * (ny - 1)))
    return min(max(rr, 0), ny - 1), min(max(cc, 0), nx - 1)


# ---------- 2. 路由用 DEM：平滑 + 实测河道灌网 ----------
route_path = os.path.join(V, "dem_route.npy")
burn_path = os.path.join(V, "burn_mask.npy")
if os.path.exists(route_path):
    dem = np.load(route_path).astype(np.float64)
    burn = np.load(burn_path)
    print("cached dem_route")
else:
    dem = gaussian_filter(dem0, 1.0)
    burn = np.zeros(dem0.shape, bool)
    for e in osm_w:
        if e["name"] in ("宾居河", "大营河", "铁成河"):
            for a, b in zip(e["pts"][:-1], e["pts"][1:]):
                n = int(max(abs(b[0] - a[0]), abs(b[1] - a[1])) / ((LON1 - LON0) / nx)) + 2
                for t in np.linspace(0, 1, n):
                    r, c = nearest_cell(a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
                    burn[r, c] = True
    burn = ndimage.binary_dilation(burn, iterations=1)
    dem[burn] -= 12.0
    np.save(route_path, dem.astype(np.float32))
    np.save(burn_path, burn)
    print("route dem ready, burn cells", int(burn.sum()))

# ---------- 3. 填洼 ----------
fill_path = os.path.join(V, "filled_route.npy")
if os.path.exists(fill_path):
    W = np.load(fill_path).astype(np.float64)
    fill = W - dem
    print("cached filled_route")
else:
    eps = 0.10
    W = dem.copy()
    border = np.zeros_like(dem, dtype=bool)
    border[0, :] = border[-1, :] = border[:, 0] = border[:, -1] = True
    W[~border] = dem.max() + 10
    for k in range(800):
        Wp = np.pad(W, 1, mode="edge")
        mn = np.minimum.reduce([Wp[:-2, 1:-1], Wp[2:, 1:-1], Wp[1:-1, :-2], Wp[1:-1, 2:],
                                Wp[:-2, :-2], Wp[:-2, 2:], Wp[2:, :-2], Wp[2:, 2:]])
        Wn = np.maximum(dem, np.where(border, dem, mn + eps))
        if np.allclose(Wn, W, atol=1e-3):
            W = Wn
            break
        W = Wn
    fill = W - dem
    np.save(fill_path, W.astype(np.float32))
    print("fill iter", k + 1, "max m", round(float(fill.max()), 2))

# ---------- 4. D8 + 汇流累积 ----------
dirs = [(-1, 0), (-1, 1), (0, 1), (1, 1), (1, 0), (1, -1), (0, -1), (-1, -1)]
best = np.full(dem.shape, -1, dtype=np.int8)
bestdrop = np.zeros_like(dem)
for di, (dy, dx) in enumerate(dirs):
    dist = math.hypot(dy * SY, dx * SX)
    sh = np.full_like(W, np.nan)
    ys = slice(max(0, -dy), ny - max(0, dy)); yt = slice(max(0, dy), ny - max(0, -dy))
    xs = slice(max(0, -dx), nx - max(0, dx)); xt = slice(max(0, dx), nx - max(0, -dx))
    sh[ys, xs] = W[yt, xt]
    drop = (W - sh) / dist
    m = np.isfinite(drop) & (drop > bestdrop)
    bestdrop[m] = drop[m]; best[m] = di

pr = np.full(dem.shape, -1, dtype=np.int32)
pc = np.full(dem.shape, -1, dtype=np.int32)
for di, (dy, dx) in enumerate(dirs):
    rr, cc = np.where(best == di)
    pr[rr, cc] = rr + dy; pc[rr, cc] = cc + dx
valid = (pr >= 0) & (pc >= 0) & (pr < ny) & (pc < nx)
pr[~valid] = -1; pc[~valid] = -1

acc = np.ones(dem.shape)
flow_order = np.argsort(-W.ravel(), kind="stable")
pflat = pr.ravel(); cflat = pc.ravel(); vflat = valid.ravel()
for p in flow_order:
    if vflat[p]:
        acc[pflat[p], cflat[p]] += acc.ravel()[p]
acc_area = acc * CELL_A / 1e6
print("acc max km2", round(float(acc_area.max()), 2))

# ---------- 5. 出口：OSM 宾居河—桑园河汇口附近最大累积格 ----------
l0, l1, b0, b1 = LOC
in_loc = np.zeros(dem.shape, dtype=bool)
r0 = int((LAT1 - b1) / (LAT1 - LAT0) * ny); r1 = int((LAT1 - b0) / (LAT1 - LAT0) * ny)
c0 = int((l0 - LON0) / (LON1 - LON0) * nx); c1 = int((l1 - LON0) / (LON1 - LON0) * nx)
in_loc[r0:r1, c0:c1] = True

confluence = (100.57125, 25.72226)
cr, cc0 = nearest_cell(*confluence)
WIN = 25
sub = acc_area[max(0, cr - WIN):cr + WIN + 1, max(0, cc0 - WIN):cc0 + WIN + 1]
yr, xc = np.unravel_index(np.argmax(sub), sub.shape)
out_r = max(0, cr - WIN) + yr; out_c = max(0, cc0 - WIN) + xc
chain = [(out_r, out_c)]
seen = set()
while True:
    rr, cc = chain[-1]
    if not valid[rr, cc] or (rr, cc) in seen:
        break
    seen.add((rr, cc))
    nr, nc = int(pr[rr, cc]), int(pc[rr, cc])
    chain.append((nr, nc))
    if nr == 0 or nr == ny - 1 or nc == 0 or nc == nx - 1:
        break
out_lon, out_lat = collon(out_c), rowlat(out_r)
out_elev = float(dem0[out_r, out_c])
print("outlet", round(out_lon, 4), round(out_lat, 4), "elev", round(out_elev, 1),
      "acc km2", round(float(acc_area[out_r, out_c]), 2))

# ---------- 6. 流域反向 D8 填充 ----------
head = np.full(dem.size, -1, dtype=np.int32)
nxt = np.full(dem.size, -1, dtype=np.int32)
for p in range(dem.size):
    if vflat[p]:
        par = pflat[p] * nx + cflat[p]
        nxt[p] = head[par]; head[par] = p

basin = np.zeros(dem.shape, dtype=bool)
stack = [out_r * nx + out_c]
while stack:
    q = stack.pop()
    if basin.ravel()[q]:
        continue
    basin.ravel()[q] = True
    ch = head[q]
    while ch != -1:
        if not basin.ravel()[ch]:
            stack.append(ch)
        ch = nxt[ch]
basin_area = float(basin.sum() * CELL_A / 1e6)
print("basin area km2", round(basin_area, 2), "cells", int(basin.sum()))

# ---------- 7. Strahler 分级 ----------
STREAM_A = 1.0
stream = basin & (acc_area >= STREAM_A)
strahler = np.zeros(dem.shape, dtype=np.int8)
sfl = strahler.ravel()
for p in flow_order:
    if not basin.ravel()[p]:
        continue
    ch = head[p]; kids = []
    while ch != -1:
        kids.append(sfl[ch]); ch = nxt[ch]
    if not kids:
        sfl[p] = 1
    else:
        k = sorted(kids)
        sfl[p] = k[-1] + 1 if (len(k) >= 2 and k[-1] == k[-2]) else k[-1]
print("strahler max", int(strahler.max()), "stream cells", int(stream.sum()))

# ---------- 7b. OSM 河网对照（全网格河网，不限流域）----------
stream_all = acc_area >= STREAM_A
dt = ndimage.distance_transform_edt(~stream_all, sampling=(SY, SX))
named = {}
for e in osm_w:
    t = e.get("tags", {})
    if e["name"] and t.get("waterway") in ("river", "stream"):
        named.setdefault(e["name"], []).append(e["pts"])
osm_agree = {}
for nm, parts in named.items():
    dlist = []
    for pts in parts:
        for lon, lat in pts:
            if LON0 <= lon <= LON1 and LAT0 <= lat <= LAT1:
                rr, cc = nearest_cell(lon, lat)
                dlist.append(dt[rr, cc])
    if dlist:
        dlist = np.array(dlist)
        osm_agree[nm] = {"n": len(dlist), "median_m": round(float(np.median(dlist)), 1),
                          "p90_m": round(float(np.percentile(dlist, 90)), 1),
                          "mean_m": round(float(dlist.mean()), 1)}
print("osm agreement:", json.dumps(osm_agree, ensure_ascii=False))

# ---------- 8. 坡度（原始 DEM）----------
p = np.pad(dem0, 1, mode="edge")
dzdx = ((p[:-2, 2:] + 2 * p[1:-1, 2:] + p[2:, 2:]) - (p[:-2, :-2] + 2 * p[1:-1, :-2] + p[2:, :-2])) / (8 * SX)
dzdy = ((p[2:, :-2] + 2 * p[2:, 1:-1] + p[2:, 2:]) - (p[:-2, :-2] + 2 * p[:-2, 1:-1] + p[:-2, 2:])) / (8 * SY)
slope = np.degrees(np.arctan(np.hypot(dzdx, dzdy)))

# ---------- 9. 子流域（≥2 km²）----------
inflow_n = np.zeros(dem.shape, dtype=np.int8)
for p in range(dem.size):
    if stream.ravel()[p] and vflat[p]:
        inflow_n.ravel()[pflat[p] * nx + cflat[p]] += 1
junction = stream & (inflow_n >= 2)
lab = np.full(dem.shape, -1, dtype=np.int32)
jidx = np.where(junction)
jmap = {int(rr * nx + cc): k for k, (rr, cc) in enumerate(zip(*jidx))}
out_key = out_r * nx + out_c
n_j = len(jmap)
for rr, cc in zip(*np.where(basin)):
    p = rr * nx + cc; q = p; guard = 0
    while True:
        if q in jmap:
            lab.ravel()[p] = jmap[q]; break
        if q == out_key or not vflat[q]:
            lab.ravel()[p] = n_j; break
        q = pflat[q] * nx + cflat[q]; guard += 1
        if guard > 4000:
            lab.ravel()[p] = n_j; break

def stem_length(mask, out_p):
    chain_p = [out_p]; dist = 0.0
    while True:
        q = chain_p[-1]; ch = head[q]; best_ch, best_a = -1, -1
        while ch != -1:
            if mask.ravel()[ch] and acc_area.ravel()[ch] > best_a:
                best_a = acc_area.ravel()[ch]; best_ch = ch
            ch = nxt[ch]
        if best_ch == -1:
            break
        r0c, c0c = divmod(q, nx); r1c, c1c = divmod(best_ch, nx)
        dist += math.hypot(abs(r1c - r0c) * SY, abs(c1c - c0c) * SX)
        chain_p.append(best_ch)
    return dist, chain_p

subs = []
for k in range(n_j + 1):
    m = basin & (lab == k)
    a = float(m.sum() * CELL_A / 1e6)
    if a < 2.0:
        continue
    am = np.where(m, acc_area, -1)
    or_, oc_ = np.unravel_index(np.argmax(am), dem.shape)
    out_p = int(or_ * nx + oc_)
    glen, _ = stem_length(m, out_p)
    rr, cc = np.where(m)
    subs.append({"id": len(subs) + 1, "lab_id": k, "area_km2": round(a, 2),
                 "mean_slope": round(float(np.median(slope[m])), 1),
                 "elev_max": round(float(dem0[m].max()), 1),
                 "elev_min": round(float(dem0[m].min()), 1),
                 "out_lon": round(collon(oc_), 4), "out_lat": round(rowlat(or_), 4),
                 "gully_len_km": round(glen / 1000, 2),
                 "shape_factor": round(a / (glen / 1000) ** 2, 2) if glen > 0 else None})
print("subbasins >=2km2:", len(subs))

# ---------- 10. 高程带 / 坝区占比 ----------
bands = {"<1700": (0, 1700), "1700-2000": (1700, 2000),
         "2000-2400": (2000, 2400), ">2400": (2400, 1e9)}
band_area = {b: round(float((basin & (dem0 >= lo) & (dem0 < hi)).sum() * CELL_A / 1e6), 2)
             for b, (lo, hi) in bands.items()}
dam_box_area = float((basin & in_loc).sum() * CELL_A / 1e6)
dam_area = float((basin & in_loc & (dem0 < 1700)).sum() * CELL_A / 1e6)
print("bands", band_area, "dam box km2", round(dam_box_area, 2), "dam floor km2", round(dam_area, 2))

# ---------- 11. 干流纵剖面 ----------
stem_dist, stem_p = stem_length(basin, out_key)
stem_r, stem_c = divmod(np.array(stem_p), nx)
stem_elev = dem0[stem_r, stem_c]
dd = [0.0]
for i in range(1, len(stem_p)):
    r0c, c0c = divmod(stem_p[i - 1], nx); r1c, c1c = divmod(stem_p[i], nx)
    dd.append(dd[-1] + math.hypot(abs(r1c - r0c) * SY, abs(c1c - c0c) * SX))
stem_dist = np.array(dd) / 1000
stem_elev = np.array(stem_elev)
print("stem len km", round(float(stem_dist.max()), 2), "drop m",
      round(float(stem_elev.max() - stem_elev.min()), 1))

stem_loc = np.array([in_loc[r, c] for r, c in zip(stem_r, stem_c)])
if stem_loc.any():
    iloc = np.where(stem_loc)[0]
    i0, i1 = iloc[0], iloc[-1]
    dam_len = float(abs(stem_dist[i1] - stem_dist[i0]))
    dam_drop = abs(float(stem_elev[i1] - stem_elev[i0]))
    dam_slope = round(dam_drop / dam_len / 1000 * 100, 2) if dam_len > 0 else None
else:
    dam_drop = dam_len = 0.0; dam_slope = None
mountain_slope = round(float((stem_elev.max() - stem_elev.min()) / stem_dist.max() / 1000 * 100), 2)

# ---------- 12. 面积-高程曲线 & HI ----------
zb = dem0[basin]
zmin, zmax = float(zb.min()), float(zb.max())
hist, edges = np.histogram(zb, bins=40, range=(zmin, zmax))
area_cum = np.cumsum(hist[::-1])[::-1] / hist.sum()
HI = round((float(zb.mean()) - zmin) / (zmax - zmin), 3)
print("HI", HI, "z", round(zmin, 1), round(zmax, 1))

# ---------- 13. 局部洼地清单（40 m 网格，r40 填洼量）----------
R40 = np.load(os.path.join(G, "r40.npz"))
fill8 = R40["fill"].astype(float)
ny40, nx40 = fill8.shape
CS40 = float(json.load(open(os.path.join(G, "z40_meta.json"), encoding="utf-8"))["cs40"])
lab8, n8 = ndimage.label(fill8 > 0.15)
dep = []
for k in range(1, n8 + 1):
    m = lab8 == k
    if m.sum() < 4:
        continue
    area_m2 = int(m.sum() * CS40 * CS40)
    if area_m2 > 5e6:  # 大于 5 km² 的连片填充为谷底地形，不作为封闭洼地
        continue
    rr, cc = np.where(m)
    dep.append({"depth_max": round(float(fill8[m].max()), 2),
                "depth_mean": round(float(fill8[m].mean()), 2),
                "area_m2": area_m2,
                "lon": round(M["lon0"] + cc.mean() / nx40 * (M["lon1"] - M["lon0"]), 4),
                "lat": round(M["lat1"] - rr.mean() / ny40 * (M["lat1"] - M["lat0"]), 4)})
dep.sort(key=lambda d: -d["depth_max"])
dep = dep[:8]
print("local depressions:", len(dep))

# ---------- 14. 固定点指标（供第七部）----------
SPOTS = [
    ("P1", "集镇中心", 100.5164, 25.6898),
    ("P2", "坝区低洼田（干海子）", 100.4926, 25.6764),
    ("P3", "缓坡台地", 100.4700, 25.6600),
    ("P4", "半山（乌龙坝村）", 100.4401, 25.6450),
    ("P5", "沟底（大箐）", 100.4564, 25.6303),
]
lab2sub = {s["lab_id"]: s["id"] for s in subs}
spots = []
for sid, name, lon, lat in SPOTS:
    rr, cc = nearest_cell(lon, lat)
    p = rr * nx + cc
    in_basin = bool(basin.ravel()[p])
    up = np.zeros(dem.shape, dtype=bool)
    stk = [p]
    while stk:
        q = stk.pop()
        if up.ravel()[q]:
            continue
        up.ravel()[q] = True
        ch = head[q]
        while ch != -1:
            if not up.ravel()[ch]:
                stk.append(ch)
            ch = nxt[ch]
    up_area = float(up.sum() * CELL_A / 1e6)
    share_hi = round(100 * float((up & (dem0 > 1700)).sum()) / max(1, int(up.sum())), 1)
    sk = int(lab.ravel()[p])
    sub_name = ("子流域 %d" % lab2sub[sk]) if in_basin and sk in lab2sub else ("出口段" if in_basin else "未入本流域")
    sl = float(slope[rr, cc]); fl = float(fill[rr, cc])
    if not in_basin:
        risk = "坡地（非本流域）"
    elif acc_area.ravel()[p] > 5 and sl < 4:
        risk = "近河漫滩（暴雨口径）"
    elif fl > 0.2 and sl < 4:
        risk = "低洼易涝"
    elif sl > 15:
        risk = "沟坡（坡面冲刷）"
    else:
        risk = "坡地汇流"
    spots.append({"id": sid, "name": name, "lon": lon, "lat": lat,
                  "elev_m": round(float(dem0[rr, cc]), 1), "slope_deg": round(sl, 1),
                  "subbasin": sub_name, "acc_km2": round(float(acc_area.ravel()[p]), 2),
                  "fill_depth_m": round(fl, 2), "upstream_area_km2": round(up_area, 2),
                  "upstream_share_gt1700m_pct": share_hi, "flood_risk": risk})
json.dump({"vol": "3", "points": spots}, open(os.path.join(V, "spots.json"), "w", encoding="utf-8"),
          ensure_ascii=False, indent=1)
print("spots:", [(s["id"], s["elev_m"], s["flood_risk"]) for s in spots])

# ---------- 15. 风险分级网格（30 m 原网格，供第七部）----------
risk = np.zeros(dem.shape, dtype=np.uint8)
risk[basin & (slope < 10) & (acc_area >= 0.25)] = 1
risk[basin & (((slope < 5) & (acc_area >= 1.0)) | ((fill > 0.3) & (slope < 5)))] = 2
risk[basin & (slope < 3) & (acc_area >= 5.0)] = 3
np.save(os.path.join(V, "water_risk30.npy"), risk)
np.save(os.path.join(V, "acc30.npy"), acc_area.astype(np.float32))
json.dump({"grid": "water_risk30", "crs": "lonlat", "lon0": LON0, "lon1": LON1,
           "lat0": LAT0, "lat1": LAT1, "sx_m": SX, "sy_m": SY, "shape": [ny, nx],
           "row0": "north", "levels": {"0": "无风险", "1": "低", "2": "中", "3": "高"},
           "criteria": {"3": "流域内 坡度<3° 且 汇流面积≥5 km²（近河漫滩/沟口）",
                        "2": "流域内（坡度<5°且汇流面积≥1 km²）或（填洼>0.3 m 且坡度<5°）",
                        "1": "流域内 坡度<10° 且 汇流面积≥0.25 km²",
                        "0": "其余（坡地/流域外）"},
           "acc_file": "acc30.npy（km²/格）"},
          open(os.path.join(V, "risk30_meta.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("risk grid", np.bincount(risk.ravel()))

# ---------- 落盘 ----------
np.savez(os.path.join(V, "watershed30.npz"),
         dem=dem0.astype(np.float32), W=W.astype(np.float32), fill=fill.astype(np.float32),
         acc_area=acc_area.astype(np.float32), order=strahler, stream=stream, basin=basin,
         junction=junction, lab=lab, slope=slope.astype(np.float32),
         stem=np.array(stem_p, dtype=np.int32))

stats = {
    "meta": meta, "loc": list(LOC), "town": list(TOWN),
    "outlet": {"lon": round(out_lon, 4), "lat": round(out_lat, 4), "elev": round(out_elev, 1),
               "acc_km2": round(float(acc_area[out_r, out_c]), 2)},
    "basin_area_km2": round(basin_area, 2),
    "basin_touch_edge": bool(basin[0, :].any() or basin[-1, :].any() or basin[:, 0].any() or basin[:, -1].any()),
    "outlet_downstream": {"lon": round(collon(chain[-1][1]), 4), "lat": round(rowlat(chain[-1][0]), 4)},
    "stream_threshold_km2": STREAM_A,
    "strahler_max": int(strahler.max()),
    "subbasins": subs,
    "band_area_km2": band_area,
    "dam_area_km2": round(dam_area, 2),
    "dam_box_km2": round(dam_box_area, 2),
    "dam_share_pct": round(100 * dam_area / basin_area, 1),
    "stem": {"len_km": round(float(stem_dist.max()), 2),
             "drop_m": round(float(stem_elev.max() - stem_elev.min()), 1),
             "elev_max": round(float(stem_elev.max()), 1),
             "elev_min": round(float(stem_elev.min()), 1),
             "dam_len_km": round(dam_len, 2), "dam_drop_m": round(dam_drop, 1),
             "dam_slope_pct": dam_slope, "mountain_slope_pct": mountain_slope},
    "hyps": {"zmin": round(zmin, 1), "zmax": round(zmax, 1), "HI": HI,
             "edges": [round(float(e), 1) for e in edges],
             "area_cum": [round(float(a), 3) for a in area_cum]},
    "depressions": dep,
    "osm_agreement": osm_agree,
}
json.dump(stats, open(os.path.join(V, "stats30.json"), "w", encoding="utf-8"),
          ensure_ascii=False, indent=1)
print("saved stats30.json")
