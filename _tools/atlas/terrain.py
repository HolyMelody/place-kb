# -*- coding: utf-8 -*-
"""宾居镇地形派生：空洞修补、坡度/坡向/起伏/粗糙/曲率、洼地填平、汇流、太阳辐射、可照时数、视域、步行等时圈"""
import numpy as np, json, os, heapq
from scipy import ndimage

G = r"C:\tmp\geo"
dem = np.load(os.path.join(G, "dem.npy")).astype(np.float64)
meta = json.load(open(os.path.join(G, "dem_meta.json"), encoding="utf-8"))
SX, SY = meta["sx"], meta["sy"]

# ---- 修补空洞（<1200 m 视为无数据）----
bad = dem < 1200
if bad.any():
    idx = ndimage.distance_transform_edt(bad, return_distances=False, return_indices=True)
    dem = dem[tuple(idx)]
print("void fixed", int(bad.sum()))

ny, nx = dem.shape
sx, sy = SX, SY


def horn(z):
    p = np.pad(z, 1, mode="edge")
    a, b, c = p[:-2, :-2], p[:-2, 1:-1], p[:-2, 2:]
    d, e, f = p[1:-1, :-2], p[1:-1, 1:-1], p[1:-1, 2:]
    g, h, i = p[2:, :-2], p[2:, 1:-1], p[2:, 2:]
    dzdx = ((c + 2 * f + i) - (a + 2 * d + g)) / (8 * sx)
    dzdy = ((g + 2 * h + i) - (a + 2 * b + c)) / (8 * sy)
    return dzdx, dzdy


dzdx, dzdy = horn(dem)
slope = np.degrees(np.arctan(np.hypot(dzdx, dzdy)))
aspect = (np.degrees(np.arctan2(-dzdx, dzdy)) + 360) % 360   # 0=北, 90=东

relief = ndimage.maximum_filter(dem, size=11) - ndimage.minimum_filter(dem, size=11)

m1 = ndimage.uniform_filter(dem, 7)
m2 = ndimage.uniform_filter(dem * dem, 7)
rough = np.sqrt(np.maximum(m2 - m1 * m1, 0))

# 曲率：拉普拉斯近似（正=凸/脊，负=凹/谷）
lap = ndimage.laplace(ndimage.gaussian_filter(dem, 1.2))

# ---- 洼地填平（Planchon-Darboux 迭代）----
eps = 0.08
W = dem.copy()
border = np.zeros_like(dem, dtype=bool)
border[0, :] = border[-1, :] = border[:, 0] = border[:, -1] = True
W[~border] = dem.max() + 10
for k in range(600):
    Wp = np.pad(W, 1, mode="edge")
    mn = np.minimum.reduce([Wp[:-2, 1:-1], Wp[2:, 1:-1], Wp[1:-1, :-2], Wp[1:-1, 2:],
                            Wp[:-2, :-2], Wp[:-2, 2:], Wp[2:, :-2], Wp[2:, 2:]])
    Wn = np.maximum(dem, np.where(border, dem, mn + eps))
    if np.allclose(Wn, W, atol=1e-3):
        W = Wn
        break
    W = Wn
fill = W - dem
print("fill iter", k + 1, "max depth", round(float(fill.max()), 2), "mean", round(float(fill.mean()), 3))

# ---- D8 流向 + 汇流累积 ----
dirs = [(-1, 0), (-1, 1), (0, 1), (1, 1), (1, 0), (1, -1), (0, -1), (-1, -1)]
best = np.full(dem.shape, -1, dtype=np.int8)
bestdrop = np.zeros_like(dem)
for di, (dy, dx) in enumerate(dirs):
    dist = np.hypot(dy * sy, dx * sx)
    sh = np.zeros_like(W)
    ys = slice(max(0, dy), ny + min(0, dy)) if dy >= 0 else slice(0, ny + dy)
    yt = slice(max(0, -dy), ny - max(0, dy)) if dy >= 0 else slice(-dy, ny)
    xs = slice(max(0, dx), nx + min(0, dx)) if dx >= 0 else slice(0, nx + dx)
    xt = slice(max(0, -dx), nx - max(0, dx)) if dx >= 0 else slice(-dx, nx)
    sh[ys, xs] = W[yt, xt]
    drop = (W - sh) / dist
    m = drop > bestdrop
    bestdrop[m] = drop[m]
    best[m] = di

acc = np.ones(dem.shape)
order = np.argsort(-W.ravel())
flatW = W.ravel()
bi = best.ravel()
for p in order:
    d8 = bi[p]
    if d8 < 0:
        continue
    dy, dx = dirs[d8]
    r, c = divmod(int(p), nx)
    rr, cc = r + dy, c + dx
    if 0 <= rr < ny and 0 <= cc < nx:
        acc[rr, cc] += acc.ravel()[p]
accf = np.log10(np.maximum(acc, 1))
print("acc max", float(acc.max()), "cells", acc.size)

np.savez(os.path.join(G, "rasters.npz"),
         dem=dem.astype(np.float32), slope=slope.astype(np.float32), aspect=aspect.astype(np.float32),
         relief=relief.astype(np.float32), rough=rough.astype(np.float32), curv=lap.astype(np.float32),
         fill=fill.astype(np.float32), acc=accf.astype(np.float32), filled=W.astype(np.float32))

# ================= 40 m 网格：遮挡、辐射、视域、等时圈 =================
f = 5
ny2, nx2 = (ny // f) * f, (nx // f) * f
z40 = dem[:ny2, :nx2].reshape(ny2 // f, f, nx2 // f, f).mean(axis=(1, 3))
cs40 = sx * f
print("40m grid", z40.shape, round(cs40, 1), "m")

H, Wd = z40.shape
dirs16 = [(-np.cos(np.radians(a)), np.sin(np.radians(a))) for a in range(0, 360, 22)]  # az 0=北
np.save(os.path.join(G, "z40.npy"), z40.astype(np.float32))
json.dump({"cs40": cs40, "f": f, "shape": list(z40.shape)}, open(os.path.join(G, "z40_meta.json"), "w"), indent=1)


def horizon(z, az_deg, maxstep=90):
    """沿方位 az 每格的地平线仰角（度）"""
    az = np.radians(az_deg)
    dy, dx = -np.cos(az), np.sin(az)
    hor = np.full(z.shape, -90.0)
    for k in range(1, maxstep + 1):
        sy_, sx_ = int(round(dy * k)), int(round(dx * k))
        if (sy_, sx_) == (0, 0):
            continue
        sh = np.full(z.shape, -1e6)
        ys = slice(max(0, sy_), H + min(0, sy_)) if sy_ >= 0 else slice(0, H + sy_)
        yt = slice(max(0, -sy_), H - max(0, sy_)) if sy_ >= 0 else slice(-sy_, H)
        xs = slice(max(0, sx_), Wd + min(0, sx_)) if sx_ >= 0 else slice(0, Wd + sx_)
        xt = slice(max(0, -sx_), Wd - max(0, sx_)) if sx_ >= 0 else slice(-sx_, Wd)
        sh[ys, xs] = z[yt, xt]
        dist = np.hypot(sy_ * cs40, sx_ * cs40)
        hs = np.degrees(np.arctan((sh - z) / dist))
        hor = np.maximum(hor, hs)
    return hor


AZ = list(range(0, 360, 22))
hors = np.stack([horizon(z40, a) for a in AZ])
print("horizon done", hors.shape)

# ---- 年太阳辐射（晴空 + 地形遮挡，偏乐观）----
LAT = np.radians(25.69)
solar = np.zeros_like(z40)
daylight = np.zeros_like(z40)
dzdx40, dzdy40 = horn(z40)
slope40 = np.arctan(np.hypot(dzdx40, dzdy40))
aspect40 = np.arctan2(-dzdx40, dzdy40)   # 0=北
nx_, ny_ = -np.sin(slope40) * np.sin(aspect40), -np.sin(slope40) * np.cos(aspect40)
nz_ = np.cos(slope40)

for day in range(1, 366, 6):
    dec = np.radians(23.44) * np.sin(2 * np.pi * (day - 81) / 365)
    for hod in range(6, 19):
        ha = np.radians((hod - 12) * 15)
        sinz = np.sin(LAT) * np.sin(dec) + np.cos(LAT) * np.cos(dec) * np.cos(ha)
        el = np.degrees(np.arcsin(np.clip(sinz, -1, 1)))
        if el.max() <= 0:
            continue
        az = np.degrees(np.arctan2(np.sin(ha), np.cos(ha) * np.sin(LAT) - np.tan(dec) * np.cos(LAT))) + 180
        ai = np.clip((az % 360) / 22.0, 0, 15)
        a0 = np.floor(ai).astype(int) % 16
        a1 = (a0 + 1) % 16
        w = ai - np.floor(ai)
        hor = hors[a0] * (1 - w) + hors[a1] * w
        vis = el > hor
        daylight += vis * (el > 0)
        cx, cy, cz = np.cos(np.radians(el)) * np.sin(np.radians(az)), \
            np.cos(np.radians(el)) * np.cos(np.radians(az)), np.sin(np.radians(el))
        cosi = nx_ * cx + ny_ * cy + nz_ * cz
        # 大气质量与透过率（简化）
        am = 1.0 / np.maximum(cz + 0.15, 0.05)
        tr = 0.75 ** (am ** 0.678)
        irr = 1050 * np.clip(cosi, 0, None) * tr * vis
        solar += irr * 1.0   # 每步按 1 小时计

kwh = solar / 1000.0
hours = daylight * 6.0 / 24.0   # 步长 6 天 × 1 小时 → 折算到年小时
print("solar kWh", round(float(kwh.mean()), 1), round(float(kwh.max()), 1))
print("daylight h", round(float(hours.mean()), 0))

# ---- 视域：从集镇（越析广场附近）----
def lonlat2px(lon, lat):
    c = int((lon - meta["lon0"]) / (meta["lon1"] - meta["lon0"]) * nx) // f
    r = int((meta["lat1"] - lat) / (meta["lat1"] - meta["lat0"]) * ny) // f
    return r, c


R, C = lonlat2px(100.5208, 25.6908)
print("town px 40m", R, C, float(z40[R, C]))
vis = np.zeros_like(z40, dtype=bool)
vis[R, C] = True
for a in AZ:
    az = np.radians(a)
    dy, dx = -np.cos(az), np.sin(az)
    maxang = -90
    z0 = z40[R, C]
    for k in range(1, 200):
        rr, cc = int(round(R + dy * k)), int(round(C + dx * k))
        if not (0 <= rr < H and 0 <= cc < Wd):
            break
        dist = k * cs40
        ang = np.degrees(np.arctan((z40[rr, cc] - z0) / dist))
        if ang > maxang:
            vis[rr, cc] = True
            maxang = ang
print("viewshed %", round(100 * vis.mean(), 1))

# ---- 步行等时圈（Tobler）----
slope40_deg = np.degrees(slope40)
speed = 6 * np.exp(-3.5 * np.abs(np.tan(np.radians(slope40_deg)) + 0.05))
speed = np.clip(speed, 0.4, 5.0)
cost = cs40 / (speed * 1000 / 60)   # 分钟/格

INF = 1e18
dist_map = np.full(z40.shape, INF)
dist_map[R, C] = 0
pq = [(0.0, R, C)]
seen = np.zeros(z40.shape, dtype=bool)
while pq:
    d0, r, c = heapq.heappop(pq)
    if seen[r, c]:
        continue
    seen[r, c] = True
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            if dy == 0 and dx == 0:
                continue
            rr, cc = r + dy, c + dx
            if 0 <= rr < H and 0 <= cc < Wd:
                step = cost[rr, cc] * (1.414 if dy and dx else 1.0)
                nd = d0 + step
                if nd < dist_map[rr, cc]:
                    dist_map[rr, cc] = nd
                    heapq.heappush(pq, (nd, rr, cc))
print("iso max min", round(float(dist_map[seen].max()), 0))

np.savez(os.path.join(G, "r40.npz"), solar=kwh.astype(np.float32), daylight=hours.astype(np.float32),
         vis=vis, iso=np.where(seen, dist_map, np.nan).astype(np.float32),
         slope40=slope40_deg.astype(np.float32), aspect40=np.degrees(aspect40).astype(np.float32))

json.dump({"town_px": [int(R), int(C)], "town_z": float(z40[R, C]),
           "solar_mean": float(kwh.mean()), "solar_max": float(kwh.max()), "solar_min": float(np.percentile(kwh, 1)),
           "daylight_mean": float(hours.mean()), "daylight_max": float(hours.max()), "daylight_min": float(np.percentile(hours, 1)),
           "vis_pct": float(100 * vis.mean()), "iso_max": float(np.nanmax(dist_map[seen]))},
          open(os.path.join(G, "stats40.json"), "w"), ensure_ascii=False, indent=1)
print("done")
