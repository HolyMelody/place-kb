# -*- coding: utf-8 -*-
"""第五部《路与视野》：视域、盲区、等时圈、通行性、选址、出镇通道、陡坡与雨日。
全部数字由本脚本计算并打印；假设见 figcaption 与页面口径表。"""
import json, os, math, heapq
import numpy as np
from scipy import ndimage
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap, BoundaryNorm, Normalize
from matplotlib.patches import Patch
import mapkit as mk
from mapkit import DEM, SX, SY, EXT_X, EXT_Y, LAND, OUT, save, hillshade, ornament, canvas

G = mk.G
VOL5 = os.path.join(G, "vol5")
os.makedirs(VOL5, exist_ok=True)
INK = "#3a2e24"; MUT = "#8a7a68"

from matplotlib.colors import ListedColormap
def solid(col):
    return ListedColormap([col])

# ---------------- 基础栅格 ----------------
meta = json.load(open(os.path.join(G, "dem_meta.json"), encoding="utf-8"))
LON0, LON1, LAT0, LAT1 = meta["lon0"], meta["lon1"], meta["lat0"], meta["lat1"]
NX, NY = meta["nx"], meta["ny"]
z40 = np.load(os.path.join(G, "z40.npy")).astype(np.float64)
H, W = z40.shape
CS = 43.0627  # m, z40 格网边长
mon = json.load(open(os.path.join(G, "climate.json"), encoding="utf-8"))["monthly"]

# 坡度（Horn，40 m 格网）
def horn(z):
    p = np.pad(z, 1, mode="edge")
    dzdx = ((p[:-2, 2:] + 2*p[1:-1, 2:] + p[2:, 2:]) -
            (p[:-2, :-2] + 2*p[1:-1, :-2] + p[2:, :-2])) / (8*CS)
    dzdy = ((p[2:, :-2] + 2*p[2:, 1:-1] + p[2:, 2:]) -
            (p[:-2, :-2] + 2*p[:-2, 1:-1] + p[:-2, 2:])) / (8*CS)
    return np.degrees(np.arctan(np.hypot(dzdx, dzdy)))
slope40 = horn(z40)

def lonlat_rc(lon, lat):
    c = int((lon-LON0)/(LON1-LON0)*NX)//5
    r = int((LAT1-lat)/(LAT1-LAT0)*NY)//5
    return r, c

def rc_lonlat(r, c):
    lon = LON0 + (c*5+2.5)/NX*(LON1-LON0)
    lat = LAT1 - (r*5+2.5)/NY*(LAT1-LAT0)
    return lon, lat

def px(lon, lat):
    return (lon-LON0)/(LON1-LON0)*EXT_X, (lat-LAT0)/(LAT1-LAT0)*EXT_Y

TOWN_LON, TOWN_LAT = 100.5164, 25.6898
TR, TC = lonlat_rc(TOWN_LON, TOWN_LAT)
print("town px", TR, TC, "elev", round(float(z40[TR, TC]), 1),
      "slope", round(float(slope40[TR, TC]), 1))

# ---------------- OSM 路网 ----------------
roads = json.load(open(os.path.join(G, "osm", "roads_slim.json"), encoding="utf-8"))
places = json.load(open(os.path.join(G, "osm", "places_slim.json"), encoding="utf-8"))
water = json.load(open(os.path.join(G, "osm", "water_slim.json"), encoding="utf-8"))
SPEED = {
    "motorway": 60, "motorway_link": 60, "trunk": 60, "trunk_link": 60,
    "primary": 40, "primary_link": 40,
    "secondary": 30, "secondary_link": 30,
    "tertiary": 25,
    "unclassified": 20, "residential": 20, "service": 20, "road": 20, "pedestrian": 20,
    "track": 12, "path": 4.5, "footway": 4.5, "steps": 4.5,
}
ROAD_COLOR = {"motorway": "#2b2b2b", "trunk": "#4a4a4a", "primary": "#8a5a3b",
              "secondary": "#b47a55", "tertiary": "#d9a877", "unclassified": "#c9b79a",
              "residential": "#c9b79a", "track": "#9c927f", "path": "#7f9c8a",
              "service": "#c9b79a"}

road_speed = np.zeros((H, W))      # km/h，0 = 无路
road_kind = np.full((H, W), "", dtype=object)
for w in roads:
    hw = w["tags"].get("highway")
    if hw not in SPEED:
        continue
    sp = SPEED[hw]
    pts = w["pts"]
    for i in range(len(pts)-1):
        (x0, y0), (x1, y1) = pts[i], pts[i+1]
        seg = math.hypot(x1-x0, y1-y0)
        n = max(2, int(seg/0.00045))
        for t in np.linspace(0, 1, n):
            lon, lat = x0+(x1-x0)*t, y0+(y1-y0)*t
            r, c = lonlat_rc(lon, lat)
            if 0 <= r < H and 0 <= c < W:
                if sp >= road_speed[r, c]:
                    road_speed[r, c] = sp
                    road_kind[r, c] = hw
print("road cells", int((road_speed > 0).sum()),
      "km", round(float((road_speed > 0).sum())*CS*CS/1e6, 2))

# ---------------- 视域 ----------------
def viewshed(z, R, C, h0=1.6, az_step=1.0, max_step=220):
    Hh, Ww = z.shape
    vis = np.zeros((Hh, Ww), dtype=bool)
    blocker = np.full((Hh, Ww), -1, dtype=np.int32)
    vis[R, C] = True
    z0 = z[R, C] + h0
    for az in range(0, 360, int(az_step)):
        th = math.radians(az)
        dy, dx = -math.cos(th), math.sin(th)
        maxang = -90.0
        maxidx = -1
        for k in range(1, max_step+1):
            rr, cc = int(round(R+dy*k)), int(round(C+dx*k))
            if not (0 <= rr < Hh and 0 <= cc < Ww):
                break
            dist = k*CS
            ang = math.degrees(math.atan2(z[rr, cc]-z0, dist))
            if ang > maxang:
                vis[rr, cc] = True
                maxang, maxidx = ang, rr*Ww+cc
            else:
                blocker[rr, cc] = maxidx
    return vis, blocker

vis_town, blk_town = viewshed(z40, TR, TC, h0=1.6)
area_cell = CS*CS/1e6  # km²
vis_area = float(vis_town.sum())*area_cell
vis_pct = 100*float(vis_town.mean())
print("viewshed town: area", round(vis_area, 2), "km2 pct", round(vis_pct, 1))

# 盲区归因：按遮挡方位分 12 个 30° 扇区，每区取遮挡山脊统计
blind = ~vis_town
def bearing(lon0, lat0, lon1, lat1):
    return (math.degrees(math.atan2(lon1-lon0, lat1-lat0)) % 360)

blind_group = np.full((H, W), -1, dtype=np.int16)
group_stat = {}
for r in range(H):
    for c in range(W):
        if not blind[r, c]:
            continue
        b = blk_town[r, c]
        if b < 0:
            continue
        br, bc = b//W, b % W
        blon, blat = rc_lonlat(br, bc)
        az = bearing(TOWN_LON, TOWN_LAT, blon, blat)
        g = int(az // 30)
        blind_group[r, c] = g
        dist = math.hypot((blon-TOWN_LON)*111.32*math.cos(math.radians(blat)),
                          (blat-TOWN_LAT)*110.94)
        ang = math.degrees(math.atan2(z40[br, bc]-z40[TR, TC], dist*1000))
        s = group_stat.setdefault(g, {"n": 0, "az": [], "dist": [], "ang": [], "z": []})
        s["n"] += 1; s["az"].append(az); s["dist"].append(dist)
        s["ang"].append(ang); s["z"].append(z40[br, bc])
rows_g = []
for g, s in group_stat.items():
    rows_g.append({"group": g, "n": s["n"],
        "az": round(float(np.mean(s["az"])), 1),
        "dist": round(float(np.mean(s["dist"])), 1),
        "ang": round(float(np.mean(s["ang"])), 1),
        "z": round(float(np.mean(s["z"])), 0),
        "share": round(100*s["n"]/int(blind.sum()), 1)})
rows_g.sort(key=lambda x: -x["n"])
print("blind sectors", len(rows_g))
for x in rows_g:
    print("  ", x)

# ---------------- Tobler 与 Dijkstra ----------------
def tobler(z, slope_deg):
    v = 6*np.exp(-3.5*np.abs(np.tan(np.radians(slope_deg))+0.05))
    return np.clip(v, 0.4, 5.0)

def dijkstra(z, slope, road_sp, use_road):
    speed = tobler(z, slope)
    if use_road:
        speed = np.maximum(speed, road_sp)
    cost = CS/(speed*1000/60)  # 分钟/格
    INF = 1e18
    d = np.full(z.shape, INF)
    d[TR, TC] = 0
    pq = [(0.0, TR, TC)]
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
                rr, cc = r+dy, c+dx
                if 0 <= rr < H and 0 <= cc < W:
                    step = cost[rr, cc]*(math.sqrt(2) if dy and dx else 1.0)
                    nd = d0+step
                    if nd < d[rr, cc]:
                        d[rr, cc] = nd
                        heapq.heappush(pq, (nd, rr, cc))
    return np.where(seen, d, np.nan)

iso_off = dijkstra(z40, slope40, road_speed, False)
iso_road = dijkstra(z40, slope40, road_speed, True)
print("iso off max", round(float(np.nanmax(iso_off)), 1),
      "road max", round(float(np.nanmax(iso_road)), 1))

# 各地名可达时间
print("--- place reachability (offroad / road) ---")
place_rows = []
for p in places:
    r, c = lonlat_rc(p["lon"], p["lat"])
    if not (0 <= r < H and 0 <= c < W):
        continue
    t_o, t_r = iso_off[r, c], iso_road[r, c]
    place_rows.append({"name": p["name"], "kind": p["kind"], "lon": p["lon"], "lat": p["lat"],
                       "off": None if not np.isfinite(t_o) else round(float(t_o), 1),
                       "road": None if not np.isfinite(t_r) else round(float(t_r), 1)})
for x in sorted(place_rows, key=lambda q: (q["off"] if q["off"] is not None else 1e9)):
    print("  ", x["name"], x["kind"], x["off"], x["road"])

# ---------------- 选址（r8 用，先算） ----------------
valley = z40 < 1700
loc_mean = ndimage.uniform_filter(z40, size=15)
cand = [(r, c) for r in range(5, H-5, 10) for c in range(5, W-5, 10)
        if z40[r, c] > 1900 and z40[r, c] > loc_mean[r, c]+60]
siting = []
for (r, c) in cand:
    v, _ = viewshed(z40, r, c, h0=10.0, az_step=15, max_step=160)
    cov = float(v.mean())
    wcov = float(v[valley].mean()) if valley.any() else cov
    siting.append({"r": r, "c": c, "cov": cov, "wcov": wcov,
                   "z": float(z40[r, c])})
siting.sort(key=lambda q: (-q["cov"], -q["wcov"]))
for s in siting[:10]:
    lon, lat = rc_lonlat(s["r"], s["c"])
    print("  cand", round(lon, 4), round(lat, 4), "z", round(s["z"], 0),
          "cov", round(100*s["cov"], 1), "wcov", round(100*s["wcov"], 1))
top5 = siting[:5]
for s in top5:
    lon, lat = rc_lonlat(s["r"], s["c"])
    s["lon"], s["lat"] = lon, lat
    print("site", round(lon, 4), round(lat, 4), "z", round(s["z"], 0),
          "cov", round(100*s["cov"], 1), "wcov", round(100*s["wcov"], 1))

# r1 瞭望点：集镇 1.5–3 km 环带内最高山脊格点
yy, xx = np.mgrid[0:H, 0:W]
town_xy = np.array([TC, TR])
dist_grid = np.hypot((xx-TC)*CS, (yy-TR)*CS)/1000
ring = (dist_grid >= 1.5) & (dist_grid <= 3.0)
lk = np.unravel_index(np.where(ring, z40, -1).argmax(), z40.shape)
LR, LC = int(lk[0]), int(lk[1])
vis_look, _ = viewshed(z40, LR, LC, h0=10.0, az_step=1.0)
lk_lon, lk_lat = rc_lonlat(LR, LC)
lk_area = float(vis_look.sum())*area_cell
print("lookout", round(lk_lon, 4), round(lk_lat, 4), "z", round(float(z40[LR, LC]), 1),
      "vis km2", round(lk_area, 2), "pct", round(100*vis_look.mean(), 1))

# ================= 绘图 =================
hs = hillshade(DEM, az=315, alt=38, ve=2.2)
EXTENT = [0, EXT_X, 0, EXT_Y]

def base_map(ax):
    ax.imshow(hs, cmap="gray", alpha=0.55, extent=EXTENT, origin="upper")
    ax.set_xlim(0, EXT_X)
    ax.set_ylim(0, EXT_Y)
    ax.axis("off")
    ornament(ax)

def dot(ax, lon, lat, color, s=26, marker="o", zorder=6):
    x, y = px(lon, lat)
    ax.scatter([x], [y], s=s, color=color, marker=marker, zorder=zorder,
               edgecolor="white", linewidth=0.7)

# ---------- r1 视域 ----------
fig, axes = plt.subplots(1, 2, figsize=(11.2, 5.0), dpi=200)
for ax, v, title, mark in [
    (axes[0], vis_town, "集镇人眼（视高 1.6 m）", None),
    (axes[1], vis_look, "山脊瞭望点（塔高 10 m）", (lk_lon, lk_lat))]:
    base_map(ax)
    ax.imshow(np.where(v, 1, np.nan), cmap=solid("#3f7d5c"), alpha=0.5,
              extent=EXTENT, vmin=0, vmax=1)
    dot(ax, TOWN_LON, TOWN_LAT, "#b4573f", 46, "*")
    if mark:
        dot(ax, mark[0], mark[1], "#2b2b2b", 40, "^")
    ax.set_title(title, fontsize=9.5, color=INK, pad=8)
for ax, area, pct in [(axes[0], vis_area, vis_pct), (axes[1], lk_area, 100*vis_look.mean())]:
    ax.text(0.50, -0.025, f"可见 {area:.1f} km²（占图幅 {pct:.1f}%）",
            transform=ax.transAxes, ha="center", va="top", fontsize=8, color=INK)
fig.suptitle("图 1　集镇与山脊瞭望点视域对比（40 m 格网，1° 方位采样，逐格最大仰角判据）",
             fontsize=10, color=INK, y=0.99)
save(fig, "r1-shiyu", quality=78)

# ---------- r2 盲区归因 ----------
sec_colors = plt.cm.Set3(np.linspace(0, 1, 12))
fig, ax = canvas(7.4)
base_map(ax)
for g in range(12):
    m = blind_group == g
    if m.any():
        ax.imshow(np.where(m, g, np.nan), cmap=solid(sec_colors[g]), alpha=0.75,
                  extent=EXTENT, vmin=0, vmax=11)
dot(ax, TOWN_LON, TOWN_LAT, "#b4573f", 50, "*")
leg = [Patch(fc=sec_colors[x["group"]],
             label=f"{x['az']:.0f}° 方向｜距 {x['dist']:.1f} km｜仰角 {x['ang']:.1f}°｜占盲区 {x['share']:.1f}%")
       for x in rows_g if x["share"] >= 1.5]
ax.legend(handles=leg, fontsize=7.2, loc="lower right", framealpha=0.92, facecolor="#faf8f4")
ax.set_title("图 2　已识别遮挡点的盲区格（按遮挡方位分 12 扇区）",
             fontsize=9.5, color=INK, pad=8)
save(fig, "r2-mangqu", quality=34)

# ---------- r3 步行等时圈（无路网） ----------
levels = [15, 30, 60, 120]
band_cols = ["#dceef0", "#a9d2d8", "#6fb2bd", "#3f8796"]
fig, ax = canvas(7.4)
base_map(ax)
ax.contourf(iso_off, levels=[0]+levels, colors=band_cols, extent=EXTENT, alpha=0.75, origin="upper")
ax.contour(iso_off, levels=levels, colors="#2b5a66", linewidths=0.8, extent=EXTENT, origin="upper")
dot(ax, TOWN_LON, TOWN_LAT, "#b4573f", 50, "*")
for x in place_rows:
    if x["off"] is not None and x["off"] <= 120:
        dot(ax, x["lon"], x["lat"], "#2b2b2b", 16)
        x0, y0 = px(x["lon"], x["lat"])
        east = x0 > EXT_X*0.86
        ax.annotate(f"{x['name']} {x['off']:.0f}′", (x0, y0), xytext=(-4 if east else 4, 3),
                    textcoords="offset points", ha="right" if east else "left", fontsize=6.6, color=INK)
band_keys = [Patch(fc=c, label=f"{lo}–{hi} 分") for c, lo, hi in zip(band_cols, [0]+levels, levels)]
band_keys.append(Patch(fc="#d4d4d4", label=">120 分（底图）"))
ax.legend(handles=band_keys, loc="lower right", fontsize=6.8, framealpha=.9)
ax.set_title("图 3　从集镇出发的步行等时圈（无路模型，8 邻域 Dijkstra）",
             fontsize=9.5, color=INK, pad=8)
save(fig, "r3-dengshiquan", quality=73, maxw=1450)

# ---------- r4 有路网修正等时圈 ----------
fig = plt.figure(figsize=(11.2, 5.8), dpi=200)
axes = [fig.add_axes([x, .14, .475, .81]) for x in (.01, .515)]
for ax, iso, title in [(axes[0], iso_road, "有路网修正（OSM 分级速度）"),
                       (axes[1], None, "有路节省时间（无路 − 有路，分钟）")]:
    base_map(ax)
    if iso is not None:
        ax.contourf(iso, levels=[0]+levels, colors=band_cols,
                    extent=EXTENT, alpha=0.75, origin="upper")
        ax.contour(iso, levels=levels, colors="#2b5a66",
                   linewidths=0.8, extent=EXTENT, origin="upper")
    ax.set_title(title, fontsize=9.5, color=INK, pad=8)
dot(axes[0], TOWN_LON, TOWN_LAT, "#b4573f", 50, "*")
axes[0].legend(handles=band_keys, loc="lower right", fontsize=6.8, framealpha=.9)
diff = iso_off - iso_road
diff_show = np.clip(diff, 0, 60)
im = axes[1].imshow(diff_show, cmap="YlOrRd", extent=EXTENT, origin="upper",
                    alpha=0.8, vmin=0, vmax=60)
dot(axes[1], TOWN_LON, TOWN_LAT, "#b4573f", 50, "*")
cax = fig.add_axes([0.60, 0.095, 0.31, 0.019])
cb = fig.colorbar(im, cax=cax, orientation="horizontal", extend="max")
cb.set_label("节省分钟（= 无路步行 − 有路网）", fontsize=7, color=INK)
cb.ax.tick_params(labelsize=6.4, colors=INK, length=2)
m120 = np.isfinite(iso_off) & (iso_off <= 120)
save(fig, "r4-luwang")
save_off_mean = float(np.nanmean(diff[m120]))
save_ge10 = int((diff[m120] >= 10).sum())
print("r4 mean saving within 120 min:", round(save_off_mean, 1),
      "cells saved>=10min:", save_ge10)

# ---------- r5 从集镇出发的全图时间分档 ----------
buckets = [(0, 10, "#2e7d5b"), (10, 30, "#8fc49a"), (30, 60, "#e4cf8a"), (60, 1e9, "#c97a55")]
fig, ax = canvas(7.4)
base_map(ax)
for lo, hi, col in buckets:
    m = np.isfinite(iso_off) & (iso_off >= lo) & (iso_off < hi)
    ax.imshow(np.where(m, 1, np.nan), cmap=solid(col),
              alpha=0.78, extent=EXTENT, vmin=0, vmax=1)
far = np.unravel_index(np.nanargmax(iso_off), iso_off.shape)
far_lon, far_lat = rc_lonlat(far[0], far[1])
far_t = float(iso_off[far])
dot(ax, far_lon, far_lat, "#7a2e1d", 46, "X")
ax.text(*px(far_lon, far_lat), " 最远点", fontsize=7, color="#7a2e1d")
dot(ax, TOWN_LON, TOWN_LAT, "#b4573f", 50, "*")
leg = [Patch(fc=c, label=f"{lo}–{hi if hi<1e8 else '∞'} 分钟") for lo, hi, c in buckets]
ax.legend(handles=leg, fontsize=7.4, loc="lower right", frameon=False)
over60 = 100*float((np.isfinite(iso_off) & (iso_off > 60)).mean())
ax.set_title(f"图 5　从集镇出发的无路步行模型（>60 分钟占 {over60:.1f}%）", fontsize=9.5, color=INK, pad=8)
save(fig, "r5-fantongda")
print("r5 farthest", round(far_lon, 4), round(far_lat, 4), "min", round(far_t, 1),
      "over60 pct", round(over60, 1))

# ---------- r6 十二条剖面 ----------
def sample_profile(lon_a, lat_a, lon_b, lat_b, n=220):
    xs = np.linspace(lon_a, lon_b, n); ys = np.linspace(lat_a, lat_b, n)
    rf = (LAT1-ys)/(LAT1-LAT0)*NY; cf = (xs-LON0)/(LON1-LON0)*NX
    rf = np.clip(rf, 0, DEM.shape[0]-1).astype(int)
    cf = np.clip(cf, 0, DEM.shape[1]-1).astype(int)
    zs = DEM[rf, cf]
    km = np.hypot((xs-xs[0])*111.32*np.cos(np.radians(ys)), (ys-ys[0])*110.94)
    return km, zs

def profile_stats(km, zs):
    run = float(km[-1]-km[0])
    if run <= 0:
        return float(zs[0]), float(zs[-1]), 0.0, 0.0
    sm = ndimage.uniform_filter1d(zs, 7)
    grade = math.degrees(math.atan(abs(zs[-1]-zs[0])/(run*1000)))
    seg = np.arctan2(np.diff(sm), np.diff(km)*1000)
    return float(zs[0]), float(zs[-1]), grade, math.degrees(abs(seg).max())

# 跨谷 4 条（SE-NW，az 135°），基线沿 NE-SW 错开
cross = []
for off in (-3.0, -1.0, 1.0, 3.0):
    bx = TOWN_LON + off/111.32
    by = TOWN_LAT + off/110.94
    cross.append(((bx, by), (bx+0.028, by-0.022)))

# 沿沟 4 条：取 OSM 最长的 stream/river/drain 线
def poly_len(pts):
    return sum(math.hypot((pts[i+1][0]-pts[i][0])*111.32,
                          (pts[i+1][1]-pts[i][1])*110.94) for i in range(len(pts)-1))
gully_cand = []
for w in water:
    ww = w["tags"].get("waterway")
    if ww not in ("stream", "river", "drain"):
        continue
    pts = w["pts"]
    if len(pts) < 6:
        continue
    if not (LON0-0.01 <= pts[0][0] <= LON1+0.01 and LAT0-0.01 <= pts[0][1] <= LAT1+0.01):
        continue
    def _z(p):
        r = int((LAT1-p[1])/(LAT1-LAT0)*NY); c = int((p[0]-LON0)/(LON1-LON0)*NX)
        r = min(max(r, 0), DEM.shape[0]-1); c = min(max(c, 0), DEM.shape[1]-1)
        return DEM[r, c]
    if _z(pts[-1]) > _z(pts[0])+50:  # 剔除上坡段（渠/沟反向）
        continue
    gully_cand.append((poly_len(pts), pts))
gully_cand.sort(key=lambda x: -x[0])
gully_lines = [pts for _, pts in gully_cand[:4]]

# 山脊 4 条：局地高点
ridge = (z40 == ndimage.maximum_filter(z40, size=13)) & (z40 > 2000)
rys, rxs = np.where(ridge)
ridge_lines = []
taken = []
for i in np.argsort(-z40[rys, rxs]):
    r, c = int(rys[i]), int(rxs[i])
    if any(math.hypot(r-tr, c-tc) < 18 for tr, tc in taken):
        continue
    taken.append((r, c))
    lon, lat = rc_lonlat(r, c)
    ridge_lines.append(((lon-0.02, lat), (lon+0.02, lat)))
    if len(ridge_lines) == 4:
        break

def sample_polyline(pts):
    lon = np.array([p[0] for p in pts]); lat = np.array([p[1] for p in pts])
    rf = np.clip((LAT1-lat)/(LAT1-LAT0)*NY, 0, DEM.shape[0]-1).astype(int)
    cf = np.clip((lon-LON0)/(LON1-LON0)*NX, 0, DEM.shape[1]-1).astype(int)
    zs = DEM[rf, cf]
    d = np.hypot(np.diff(lon)*111.32*np.cos(np.radians(lat[1:])), np.diff(lat)*110.94)
    km = np.concatenate([[0], np.cumsum(d)])
    return km, zs

fig, axes = plt.subplots(3, 4, figsize=(11.6, 6.6), dpi=190)
prof_records = []
def plot_prof(ax, seg, title, kind):
    if kind == "沿沟":
        km, zs = sample_polyline(seg)
    else:
        (lon_a, lat_a), (lon_b, lat_b) = seg
        km, zs = sample_profile(lon_a, lat_a, lon_b, lat_b)
    e0, e1, g, mx = profile_stats(km, zs)
    ax.plot(km, zs, color="#8a5a3b", lw=1.3)
    ax.fill_between(km, zs, zs.min()-30, color="#e4d9c6", alpha=0.6)
    ax.set_title(title, fontsize=7.6, color=INK)
    ax.tick_params(labelsize=6.2, colors=INK)
    ax.text(0.03, 0.9, f"{e0:.0f}→{e1:.0f} m\n均坡 {g:.1f}°｜最陡 {mx:.1f}°",
            transform=ax.transAxes, fontsize=6.2, color=INK, va="top")
    prof_records.append({"kind": kind, "z0": round(e0, 1), "z1": round(e1, 1),
                         "grade": round(g, 1), "max": round(mx, 1), "len": round(float(km[-1]), 1)})
for i, seg in enumerate(cross):
    plot_prof(axes[0, i], seg, f"跨谷 {i+1}（SE–NW）", "跨谷")
for i, seg in enumerate(gully_lines[:4]):
    plot_prof(axes[1, i], seg, f"沿沟 {i+1}（沟道）", "沿沟")
for i, seg in enumerate(ridge_lines[:4]):
    plot_prof(axes[2, i], seg, f"山脊 {i+1}（脊线）", "山脊")
for ax in axes.ravel():
    ax.set_ylim(1400, 3200)
fig.suptitle("图 6　十二条地形剖面（跨谷 4 · 沿沟 4 · 山脊 4；统一高程轴 1400–3200 m）",
             fontsize=10, color=INK)
fig.tight_layout(rect=[0, 0, 1, 0.96])
save(fig, "r6-poumian")
for x in prof_records:
    print("profile", x)

# ---------- r7 通行性 ----------
cl = [("徒步", 30, "#2e7d5b"), ("摩托", 20, "#6ba57f"),
      ("农用三轮", 15, "#d9c07a"), ("小汽车", 12, "#d99a5b"), ("货车", 8, "#b4573f")]
fig, ax = canvas(7.4)
base_map(ax)
pass_class = np.full((H, W), len(cl), dtype=int)  # ＞30° 单列为灰色
for i, (name, thr, col) in enumerate(cl):
    m = slope40 <= thr
    pass_class[m] = i
over_color = "#77787c"
slope_colors = [color for _, _, color in cl] + [over_color]
ax.imshow(pass_class, cmap=ListedColormap(slope_colors),
          norm=BoundaryNorm(np.arange(-0.5, len(slope_colors) + 0.5), len(slope_colors)),
          alpha=0.76, extent=EXTENT, origin="upper", interpolation="nearest")
# 真实 track/path 叠加
for w in roads:
    hw = w["tags"].get("highway")
    if hw in ("track", "path", "footway"):
        xs = [px(p[0], p[1])[0] for p in w["pts"]]
        ys = [px(p[0], p[1])[1] for p in w["pts"]]
        ax.plot(xs, ys, color="#3a3a3a", lw=0.5, alpha=0.6, zorder=5)
shares = {name: round(100*float((slope40 <= thr).mean()), 1) for name, thr, _ in cl}
lower_thresholds = [thr for _, thr, _ in cl[1:]] + [0]
leg = [Patch(fc=col, label=f"{low}° < 坡度 ≤ {thr}°（≤ {thr}° 累计 {shares[name]}%）"
             if low else f"坡度 ≤ {thr}°（累计 {shares[name]}%）")
       for (name, thr, col), low in zip(cl, lower_thresholds)]
leg.insert(0, Patch(fc=over_color, label="坡度 > 30°"))
ax.legend(handles=leg, fontsize=7.0, loc="lower right", frameon=True, facecolor="#faf8f4")
ax.set_title("图 7　地表坡度分档（黑线：OSM 土路与部分步道）",
             fontsize=9.5, color=INK, pad=8)
save(fig, "r7-tongxing", quality=34)
print("r7 shares", shares)

# ---------- r8 瞭望/通信选址 ----------
fig, ax = canvas(7.4)
base_map(ax)
for i, s in enumerate(top5):
    dot(ax, s["lon"], s["lat"], "#2b2b2b", 70, "s")
    x, y = px(s["lon"], s["lat"])
    dx, dy = [(-4, 9), (5, 5), (-4, -9), (5, 5), (5, 5)][i]
    ax.annotate(f"#{i+1} {s['z']:.0f} m\n覆盖 {100*s['cov']:.1f}%／加权 {100*s['wcov']:.1f}%",
                (x, y), xytext=(dx, dy), textcoords="offset points",
                ha="right" if dx < 0 else "left", va="bottom" if dy > 0 else "top", fontsize=6.8, color=INK)
dot(ax, TOWN_LON, TOWN_LAT, "#b4573f", 50, "*")
ax.set_title("图 8　视域覆盖率前五选址（视高 10 m，坝区低海拔面积加权）", fontsize=9.5, color=INK, pad=8)
save(fig, "r8-xuanzhi", quality=60)

# ---------- r9 出镇通道 ----------
node = {}
edges = []
def nid(lon, lat):
    k = (round(lon, 5), round(lat, 5))
    if k not in node:
        node[k] = len(node)
    return node[k]
for w in roads:
    hw = w["tags"].get("highway")
    if hw not in SPEED:
        continue
    pts = w["pts"]; sp = SPEED[hw]
    for i in range(len(pts)-1):
        a, b = pts[i], pts[i+1]
        u, v = nid(*a), nid(*b)
        L = math.hypot((b[0]-a[0])*111.32, (b[1]-a[1])*110.94)
        edges.append((u, v, L/sp*60.0, L))  # 分钟, km
adj = [[] for _ in node]
for u, v, t, L in edges:
    adj[u].append((v, t, L)); adj[v].append((u, t, L))

def dijkstra_node(src):
    INF = 1e18; d = [INF]*len(node); dist = [0.0]*len(node)
    d[src] = 0
    pq = [(0, src)]; seen = [False]*len(node); prev = [-1]*len(node)
    while pq:
        d0, u = heapq.heappop(pq)
        if seen[u]: continue
        seen[u] = True
        for v, t, L in adj[u]:
            nd = d0+t
            if nd < d[v]:
                d[v] = nd; dist[v] = dist[u]+L; prev[v] = u
                heapq.heappush(pq, (nd, v))
    return d, dist, prev

def nearest_node(lon, lat):
    best, bd = None, 1e18
    for (lo, la), i in node.items():
        dd = math.hypot((lo-lon)*111.32, (la-lat)*110.94)
        if dd < bd: bd, best = dd, i
    return best, bd

src, _ = nearest_node(TOWN_LON, TOWN_LAT)
nd, dist, prev = dijkstra_node(src)
fig, ax = canvas(7.4)
base_map(ax)
for w in roads:
    hw = w["tags"].get("highway")
    if hw not in ROAD_COLOR: continue
    xs = [px(p[0], p[1])[0] for p in w["pts"]]
    ys = [px(p[0], p[1])[1] for p in w["pts"]]
    ax.plot(xs, ys, color=ROAD_COLOR[hw], lw=0.7, alpha=0.75, zorder=3)
dot(ax, TOWN_LON, TOWN_LAT, "#b4573f", 50, "*")
route_targets = ["州城镇", "大罗城", "周官村", "华侨社区", "大营镇", "乌龙坝村", "康家河", "三洞岗"]
route_rows = []
for name in route_targets:
    p = next((q for q in places if q["name"] == name), None)
    if not p: continue
    v, dd = nearest_node(p["lon"], p["lat"])
    if nd[v] > 1e17: continue
    # 回溯路径
    path = []; u = v
    while u != -1:
        path.append(u); u = prev[u]
    pxs = [list(node.keys())[i][0] for i in path]
    pys = [list(node.keys())[i][1] for i in path]
    ax.plot(*[ [px(a, b)[0] for a, b in zip(pxs, pys)], [px(a, b)[1] for a, b in zip(pxs, pys)] ],
            color="#b4573f", lw=1.4, zorder=6)
    x, y = px(p["lon"], p["lat"])
    if 0 <= x <= EXT_X and 0 <= y <= EXT_Y:
        dot(ax, p["lon"], p["lat"], "#2b2b2b", 20)
        east = x > EXT_X*0.86
        ax.annotate(name, (x, y), xytext=(-4 if east else 4, 3), textcoords="offset points",
                    ha="right" if east else "left", fontsize=6.8, color=INK)
    route_rows.append({"name": name, "road_km": round(dist[v], 1),
                       "min": round(nd[v], 1), "near_km": round(dd, 2)})
ax.set_title("图 9　出镇通道：OSM 公路网与集镇到聚落的模型线路（仅显示图幅内路段）",
             fontsize=9.5, color=INK, pad=8)
leg9 = [Patch(fc="#2b2b2b", label="过境高速（无集镇出入口）"),
        Patch(fc="#8a5a3b", label="primary / 连接线"),
        Patch(fc="#b47a55", label="secondary 县道"),
        Patch(fc="#d9a877", label="tertiary 乡道"),
        Patch(fc="#9c927f", label="track 土路")]
ax.legend(handles=leg9, fontsize=6.8, loc="lower right", frameon=False)
save(fig, "r9-chuzhen", quality=60)
for x in route_rows:
    print("route", x)

# ---------- r10 陡坡与月均雨日 ----------
risk = (slope40 > 15) & (road_speed == 0)
fig = plt.figure(figsize=(11.2, 4.8), dpi=200)
ax = fig.add_axes([0.06, 0.10, 0.55, 0.80])
base_map(ax)
ax.imshow(np.where(risk, 1, np.nan), cmap=solid("#b4573f"),
          alpha=0.7, extent=EXTENT, vmin=0, vmax=1)
for w in roads:
    if w["tags"].get("highway") in ("track", "path", "footway"):
        xs = [px(p[0], p[1])[0] for p in w["pts"]]
        ys = [px(p[0], p[1])[1] for p in w["pts"]]
        ax.plot(xs, ys, color="#3a3a3a", lw=0.5, alpha=0.6)
dot(ax, TOWN_LON, TOWN_LAT, "#b4573f", 50, "*")
ax.set_title("图 10　坡度 >15° 且未被模型路网覆盖的格子（红）", fontsize=9.5, color=INK, pad=8)
ax2 = fig.add_axes([0.68, 0.16, 0.27, 0.62])
mons = [str(m) for m in range(5, 11)]
rd = [mon[m]["rain_days"] for m in mons]
ax2.bar(mons, rd, color="#6b9db4", edgecolor="#3a5a66", lw=0.5)
ax2.set_title("月均雨日（5–10 月）", fontsize=8.5, color=INK)
ax2.tick_params(labelsize=7, colors=INK)
ax2.set_ylim(0, 26)
risk_pct = 100*float(risk.mean())
print("r10 risk pct", round(risk_pct, 1), "steep>15 pct", round(100*float((slope40>15).mean()), 1))
save(fig, "r10-yutian")

# ---------------- 缓存与 spots ----------------
np.savez(os.path.join(VOL5, "vol5_cache.npz"),
         z40=z40.astype(np.float32), slope40=slope40.astype(np.float32),
         vis=vis_town, blind_group=blind_group, iso_off=iso_off.astype(np.float32),
         iso_road=iso_road.astype(np.float32), road_speed=road_speed.astype(np.float32),
         risk=risk)
json.dump({"town": [TOWN_LON, TOWN_LAT], "town_px": [TR, TC],
           "vis_area": vis_area, "vis_pct": vis_pct,
           "lookout": [lk_lon, lk_lat, float(z40[LR, LC]), lk_area, 100*float(vis_look.mean())],
           "blind_n": int(blind.sum()), "groups": rows_g,
           "iso_off_max": float(np.nanmax(iso_off)), "iso_road_max": float(np.nanmax(iso_road)),
           "save_mean_120": save_off_mean, "save_ge10": save_ge10,
           "far": [far_lon, far_lat, far_t], "over60": over60,
           "profiles": prof_records, "shares": shares,
           "sites": [{k: (round(v, 3) if isinstance(v, float) else v) for k, v in s.items()} for s in top5],
           "routes": route_rows, "risk_pct": risk_pct},
          open(os.path.join(VOL5, "vol5_stats.json"), "w", encoding="utf-8"),
          ensure_ascii=False, indent=1)

# 第七部取数口子：网格等时圈与视域
iso_out = np.where(np.isfinite(iso_off), iso_off, -1).astype(np.float32)
iso_road_out = np.where(np.isfinite(iso_road), iso_road, -1).astype(np.float32)
np.save(os.path.join(VOL5, "iso40.npy"), iso_out)
np.save(os.path.join(VOL5, "iso_road40.npy"), iso_road_out)
np.save(os.path.join(VOL5, "vis40.npy"), vis_town.astype(np.uint8))

# 综合部取数口子：5 个固定点
SPOTS = [("P1", 100.5164, 25.6898), ("P2", 100.4926, 25.6764),
         ("P3", 100.4700, 25.6600), ("P4", 100.4401, 25.6450),
         ("P5", 100.4564, 25.6303)]
traffic = {0: "徒步", 1: "摩托", 2: "农用三轮", 3: "小汽车", 4: "货车", 5: "超过全部坡度阈值"}
spots_out = []
for sid, lon, lat in SPOTS:
    r, c = lonlat_rc(lon, lat)
    rec = {"id": sid, "lon": lon, "lat": lat,
           "elev_m": round(float(z40[r, c]), 1),
           "slope_deg": round(float(slope40[r, c]), 1),
           "iso_min_to_town_p1": round(float(iso_off[r, c]), 1),
           "iso_min_road": round(float(iso_road[r, c]), 1),
           "visible_from_town": bool(vis_town[r, c]),
           "traffic_class": traffic[int(pass_class[r, c])]}
    if not rec["visible_from_town"]:
        b = blk_town[r, c]
        if b >= 0:
            br, bc = b//W, b % W
            blon, blat = rc_lonlat(br, bc)
            d = math.hypot((blon-lon)*111.32*math.cos(math.radians(blat)), (blat-lat)*110.94)
            rec["blind_reason"] = (f"被 {bearing(TOWN_LON, TOWN_LAT, blon, blat):.0f}° 方向"
                                   f"距集镇 {d:.1f} km 处山脊遮挡（遮挡点高程 {z40[br, bc]:.0f} m）")
    if road_speed[r, c] > 0:
        rec["road_access"] = f"OSM {road_kind[r, c]}，假设 {road_speed[r, c]:.0f} km/h"
    else:
        nv, ndk = nearest_node(lon, lat)
        if ndk < 0.3:
            # 就近格网取道路等级
            rn, cn = lonlat_rc(*list(node.keys())[nv])
            rec["road_access"] = (f"距 OSM 路网约 {ndk*1000:.0f} m，就近道路等级 {road_kind[rn, cn]}，"
                                  f"格网内未压到路位")
        else:
            rec["road_access"] = f"距 OSM 路网约 {ndk:.1f} km，按无路地形处理"
    spots_out.append(rec)
json.dump({"vol": "5", "points": spots_out},
          open(os.path.join(VOL5, "spots.json"), "w", encoding="utf-8"),
          ensure_ascii=False, indent=1)
print("spots saved")
print("ALL DONE")
