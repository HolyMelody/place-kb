# -*- coding: utf-8 -*-
"""v2：40 m 网格上做水文/遮挡/视域/等时圈，8.6 m 只做形态量"""
import numpy as np, json, os, heapq
from scipy import ndimage

G = r"C:\tmp\geo"
dem = np.load(os.path.join(G, "dem.npy")).astype(np.float64)
meta = json.load(open(os.path.join(G, "dem_meta.json"), encoding="utf-8"))
SX, SY = meta["sx"], meta["sy"]
bad = dem < 1200
idx = ndimage.distance_transform_edt(bad, return_distances=False, return_indices=True)
dem = dem[tuple(idx)]
ny, nx = dem.shape


def horn(z, sx, sy):
    p = np.pad(z, 1, mode="edge")
    a, b, c = p[:-2, :-2], p[:-2, 1:-1], p[:-2, 2:]
    d, e, f = p[1:-1, :-2], p[1:-1, 1:-1], p[1:-1, 2:]
    g, h, i = p[2:, :-2], p[2:, 1:-1], p[2:, 2:]
    dzdx = ((c + 2 * f + i) - (a + 2 * d + g)) / (8 * sx)
    dzdy = ((g + 2 * h + i) - (a + 2 * b + c)) / (8 * sy)
    return dzdx, dzdy


dzdx, dzdy = horn(dem, SX, SY)
slope = np.degrees(np.arctan(np.hypot(dzdx, dzdy)))
aspect = (np.degrees(np.arctan2(-dzdx, dzdy)) + 360) % 360
relief = ndimage.maximum_filter(dem, size=11) - ndimage.minimum_filter(dem, size=11)
m1 = ndimage.uniform_filter(dem, 7)
m2 = ndimage.uniform_filter(dem * dem, 7)
rough = np.sqrt(np.maximum(m2 - m1 * m1, 0))
curv = ndimage.laplace(ndimage.gaussian_filter(dem, 1.2))
np.savez(os.path.join(G, "rasters.npz"), dem=dem.astype(np.float32), slope=slope.astype(np.float32),
         aspect=aspect.astype(np.float32), relief=relief.astype(np.float32), rough=rough.astype(np.float32),
         curv=curv.astype(np.float32))
print("形态量 ok", dem.shape)

# ---------- 40 m ----------
f = 5
ny2, nx2 = (ny // f) * f, (nx // f) * f
z = dem[:ny2, :nx2].reshape(ny2 // f, f, nx2 // f, f).mean(axis=(1, 3))
H, Wd = z.shape
cs = SX * f
print("40m", z.shape, round(cs, 1))

# 洼地填平：Planchon-Darboux
eps = 0.5
W = z.copy()
border = np.zeros_like(z, dtype=bool)
border[0, :] = border[-1, :] = border[:, 0] = border[:, -1] = True
W[~border] = z.max() + 5
for k in range(1200):
    Wp = np.pad(W, 1, mode="edge")
    mn = np.minimum.reduce([Wp[:-2, 1:-1], Wp[2:, 1:-1], Wp[1:-1, :-2], Wp[1:-1, 2:]])
    Wn = np.where(border, z, np.maximum(z, mn + eps))
    if np.allclose(Wn, W, atol=1e-2):
        W = Wn
        break
    W = Wn
fill = W - z
print("fill iters", k + 1, "max", round(float(fill.max()), 2), "p99", round(float(np.percentile(fill, 99)), 2))

# D8
dirs = [(-1, 0), (-1, 1), (0, 1), (1, 1), (1, 0), (1, -1), (0, -1), (-1, -1)]
best = np.full(z.shape, -1, dtype=np.int8)
bestd = np.zeros_like(z)
for di, (dy, dx) in enumerate(dirs):
    dist = np.hypot(dy, dx) * cs
    sh = np.full_like(z, 1e9)
    ys = slice(max(0, dy), H + min(0, dy)) if dy >= 0 else slice(0, H + dy)
    yt = slice(max(0, -dy), H - max(0, dy)) if dy >= 0 else slice(-dy, H)
    xs = slice(max(0, dx), Wd + min(0, dx)) if dx >= 0 else slice(0, Wd + dx)
    xt = slice(max(0, -dx), Wd - max(0, dx)) if dx >= 0 else slice(-dx, Wd)
    sh[ys, xs] = W[yt, xt]
    drop = (W - sh) / dist
    m = drop > bestd
    bestd[m] = drop[m]
    best[m] = di
acc = np.ones(z.shape)
order = np.argsort(-W.ravel())
flat = acc.ravel()
bi = best.ravel()
for p in order:
    d8 = bi[p]
    if d8 < 0:
        continue
    r, c = divmod(int(p), Wd)
    dy, dx = dirs[d8]
    rr, cc = r + dy, c + dx
    if 0 <= rr < H and 0 <= cc < Wd:
        flat[rr * Wd + cc] += flat[p]
print("acc max cells", float(acc.max()), "=", round(float(acc.max()) * cs * cs / 1e6, 2), "km2")

# 遮挡地平线
AZ = list(range(0, 360, 22))


def horizon(zz, az_deg, maxstep=110):
    az = np.radians(az_deg)
    dy, dx = -np.cos(az), np.sin(az)
    hor = np.full(zz.shape, -90.0)
    for k in range(1, maxstep + 1):
        sy_, sx_ = int(round(dy * k)), int(round(dx * k))
        if sy_ == 0 and sx_ == 0:
            continue
        sh = np.full(zz.shape, -1e6)
        ys = slice(max(0, sy_), H + min(0, sy_)) if sy_ >= 0 else slice(0, H + sy_)
        yt = slice(max(0, -sy_), H - max(0, sy_)) if sy_ >= 0 else slice(-sy_, H)
        xs = slice(max(0, sx_), Wd + min(0, sx_)) if sx_ >= 0 else slice(0, Wd + sx_)
        xt = slice(max(0, -sx_), Wd - max(0, sx_)) if sx_ >= 0 else slice(-sx_, Wd)
        sh[ys, xs] = zz[yt, xt]
        d = np.hypot(sy_ * cs, sx_ * cs)
        hor = np.maximum(hor, np.degrees(np.arctan((sh - zz) / d)))
    return hor


hors = np.stack([horizon(z, a) for a in AZ])
print("horizon mean by az", np.round(hors.mean(axis=(1, 2)), 1))

# 太阳辐射与可照时数
LAT = np.radians(25.69)
dzx, dzy = horn(z, cs, cs)
sl40 = np.arctan(np.hypot(dzx, dzy))
asp40 = np.arctan2(-dzx, dzy)
nxv, nyv = -np.sin(sl40) * np.sin(asp40), -np.sin(sl40) * np.cos(asp40)
nzv = np.cos(sl40)
solar = np.zeros_like(z)
day_hours = np.zeros_like(z)
ndays = 0
for day in range(1, 366, 5):
    ndays += 1
    dec = np.radians(23.44) * np.sin(2 * np.pi * (day - 81) / 365)
    for hod in np.arange(5.0, 19.01, 0.5):
        ha = np.radians((hod - 12) * 15)
        sinz = np.sin(LAT) * np.sin(dec) + np.cos(LAT) * np.cos(dec) * np.cos(ha)
        el = np.degrees(np.arcsin(np.clip(sinz, -1, 1)))
        if el <= 0:
            continue
        az = (np.degrees(np.arctan2(np.sin(ha), np.cos(ha) * np.sin(LAT) - np.tan(dec) * np.cos(LAT))) + 180) % 360
        ai = az / 22.0
        a0 = int(np.floor(ai)) % 16
        w = ai - np.floor(ai)
        hor = hors[a0] * (1 - w) + hors[(a0 + 1) % 16] * w
        vis = el > hor
        day_hours += vis * 0.5
        cx = np.cos(np.radians(el)) * np.sin(np.radians(az))
        cy = np.cos(np.radians(el)) * np.cos(np.radians(az))
        cz = np.sin(np.radians(el))
        cosi = nxv * cx + nyv * cy + nzv * cz
        am = 1.0 / max(cz + 0.15, 0.05)
        tr = 0.75 ** (am ** 0.678)
        solar += 1050 * np.clip(cosi, 0, None) * tr * vis * 0.5
scale = 365.0 / ndays
kwh = solar / 1000.0 * scale
hours = day_hours * scale
print("solar kWh mean/min/max", round(float(kwh.mean())), round(float(np.percentile(kwh, 1))), round(float(kwh.max())))
print("daylight h mean/min/max", round(float(hours.mean())), round(float(np.percentile(hours, 1))), round(float(hours.max())))

# 视域（全向光线，向量化）
def lonlat2px(lon, lat):
    return int((meta["lat1"] - lat) / (meta["lat1"] - meta["lat0"]) * ny) // f, \
           int((lon - meta["lon0"]) / (meta["lon1"] - meta["lon0"]) * nx) // f


R, C = lonlat2px(100.5208, 25.6908)
z0 = z[R, C]
vis_all = np.zeros_like(z, dtype=bool)
vis_all[R, C] = True
for a in range(0, 360, 10):
    az = np.radians(a)
    dy, dx = -np.cos(az), np.sin(az)
    maxang = np.full(z.shape, -90.0)
    for k in range(1, 200):
        sy_, sx_ = int(round(dy * k)), int(round(dx * k))
        if sy_ == 0 and sx_ == 0:
            continue
        sh = np.full(z.shape, np.nan)
        ys = slice(max(0, sy_), H + min(0, sy_)) if sy_ >= 0 else slice(0, H + sy_)
        yt = slice(max(0, -sy_), H - max(0, sy_)) if sy_ >= 0 else slice(-sy_, H)
        xs = slice(max(0, sx_), Wd + min(0, sx_)) if sx_ >= 0 else slice(0, Wd + sx_)
        xt = slice(max(0, -sx_), Wd - max(0, sx_)) if sx_ >= 0 else slice(-sx_, Wd)
        sh[ys, xs] = z[yt, xt]
        d = np.hypot(sy_ * cs, sx_ * cs)
        ang = np.degrees(np.arctan((sh - z0) / d))
        vis_all |= (ang >= maxang)
        maxang = np.fmax(maxang, ang)
print("viewshed %", round(100 * float(vis_all.mean()), 1))

# 步行等时圈
sp = 6 * np.exp(-3.5 * np.abs(np.tan(sl40) + 0.05))
sp = np.clip(sp, 0.4, 5.0)
cost = cs / (sp * 1000 / 60)
INF = 1e18
dm = np.full(z.shape, INF)
dm[R, C] = 0
pq = [(0.0, R, C)]
seen = np.zeros(z.shape, dtype=bool)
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
                nd = d0 + cost[rr, cc] * (1.414 if dy and dx else 1.0)
                if nd < dm[rr, cc]:
                    dm[rr, cc] = nd
                    heapq.heappush(pq, (nd, rr, cc))

streams = (acc > 1500) & (sl40 > np.radians(0.5))
np.savez(os.path.join(G, "r40.npz"), z=z.astype(np.float32), fill=fill.astype(np.float32),
         acc=np.log10(np.maximum(acc, 1)).astype(np.float32), streams=streams,
         solar=kwh.astype(np.float32), hours=hours.astype(np.float32), vis=vis_all,
         iso=np.where(seen, dm, np.nan).astype(np.float32), slope=sl40.astype(np.float32),
         tpi=(z - ndimage.uniform_filter(z, 9)).astype(np.float32))
json.dump({"town_px": [R, C], "town_z": float(z0), "cs40": cs, "shape": list(z.shape),
           "solar_mean": float(kwh.mean()), "solar_min": float(np.percentile(kwh, 1)), "solar_max": float(kwh.max()),
           "hours_mean": float(hours.mean()), "hours_min": float(np.percentile(hours, 1)), "hours_max": float(hours.max()),
           "vis_pct": float(100 * vis_all.mean()), "iso_max": float(np.nanmax(dm[seen])),
           "acc_km2": float(acc.max() * cs * cs / 1e6), "fill_max": float(fill.max()),
           "fill_p99": float(np.percentile(fill, 99))},
          open(os.path.join(G, "stats40.json"), "w"), ensure_ascii=False, indent=1)
print("done")
