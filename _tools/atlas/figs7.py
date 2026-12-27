# -*- coding: utf-8 -*-
"""第七部《把图连起来读》图面：z1 六种读法矩阵、z2 坡度×高程、z3 三险叠加、z4 近且晒、z5 判断树"""
import json, os
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap, LogNorm, ListedColormap, BoundaryNorm
from matplotlib.patches import Rectangle
from scipy import ndimage
import mapkit as mk
from mapkit import DEM, SLOPE, ASPECT, EXT_X, EXT_Y, LAND

G = mk.G
INK = "#3a2e24"; MUT = "#8a7a68"; ACC = "#8a5a3b"
LON0, LON1, LAT0, LAT1 = 100.386, 100.572, 25.572, 25.75
ny, nx = DEM.shape
dlon = LON1 - LON0; dlat = LAT1 - LAT0


def px(lon, lat):
    c = int(round((lon - LON0) / dlon * (nx - 1)))
    r = int(round((LAT1 - lat) / dlat * (ny - 1)))
    return int(np.clip(r, 0, ny - 1)), int(np.clip(c, 0, nx - 1))


Z40 = np.load(os.path.join(G, "z40.npy")).astype(float)
st40 = json.load(open(os.path.join(G, "stats40.json"), encoding="utf-8"))
CS40 = st40["cs40"]; H40, W40 = Z40.shape
SLOPE40 = ndimage.zoom(SLOPE, (H40 / SLOPE.shape[0], W40 / SLOPE.shape[1]), order=1)
DEM40 = ndimage.zoom(DEM, (H40 / DEM.shape[0], W40 / DEM.shape[1]), order=1)


def px40(lon, lat):
    c = int(round((lon - LON0) / dlon * (W40 - 1)))
    r = int(round((LAT1 - lat) / dlat * (H40 - 1)))
    return int(np.clip(r, 0, H40 - 1)), int(np.clip(c, 0, W40 - 1))


V4 = os.path.join(G, "vol4"); V5 = os.path.join(G, "vol5"); V6 = os.path.join(G, "vol6"); V3 = os.path.join(G, "vol3")
RAD_CAL = np.load(os.path.join(V4, "rad_cal.npy"))
RAD_SKY = np.load(os.path.join(V4, "rad_sky.npy"))
BLOCK = np.load(os.path.join(V4, "sunrise_block.npy"))
ISO = np.load(os.path.join(V5, "iso40.npy"))
ISO_R = np.load(os.path.join(V5, "iso_road40.npy")) if os.path.exists(os.path.join(V5, "iso_road40.npy")) else None
VIS = np.load(os.path.join(V5, "vis40.npy"))
with open(os.path.join(V5, "vol5_stats.json"), encoding="utf-8") as file:
    save_mean_120 = json.load(file)["save_mean_120"]
SLIDE = np.load(os.path.join(V6, "slide40.npy")).astype(int)
DFAULT = np.load(os.path.join(V6, "dist_fault40.npy"))
AMP = np.load(os.path.join(V6, "amp40.npy"))
WRISK30 = np.load(os.path.join(V3, "water_risk30.npy"))
ACC30 = np.load(os.path.join(V3, "acc30.npy"))
M30 = json.load(open(os.path.join(V3, "risk30_meta.json"), encoding="utf-8"))
H30, W30 = WRISK30.shape


def px30(lon, lat):
    c = int(round((lon - M30["lon0"]) / (M30["lon1"] - M30["lon0"]) * (W30 - 1)))
    r = int(round((M30["lat1"] - lat) / (M30["lat1"] - M30["lat0"]) * (H30 - 1)))
    return int(np.clip(r, 0, H30 - 1)), int(np.clip(c, 0, W30 - 1))


def resample30(a, k=2):
    """30 m → 40 m 图幅：取邻域最大值（保守）"""
    out = np.zeros((H40, W40), dtype=float)
    for r in range(H40):
        lat = LAT1 - (r + .5) / H40 * dlat
        for c in range(W40):
            lon = LON0 + (c + .5) / W40 * dlon
            r3, c3 = px30(lon, lat)
            blk = a[max(0, r3 - k):r3 + k + 1, max(0, c3 - k):c3 + k + 1]
            if blk.size:
                out[r, c] = blk.max()
    return out


C = json.load(open(os.path.join(G, "climate.json"), encoding="utf-8"))
Dc = json.load(open(os.path.join(G, "climate_daily.json"), encoding="utf-8"))["daily"]
TMIN = np.array(Dc["temperature_2m_min"], float) + C["lapse_correction"]
TVAL = C["valley_elev"]

PLACES = json.load(open(os.path.join(G, "osm", "places_slim.json"), encoding="utf-8"))


def nearest_place(lon, lat):
    best = None
    for p in PLACES:
        if p.get("kind") not in ("town", "village", "hamlet") or p.get("lon") is None:
            continue
        d = np.hypot((p["lon"] - lon) * 100.6, (p["lat"] - lat) * 110.9)
        if best is None or d < best[0]:
            best = (d, p)
    return (best[1]["name"], round(best[0], 2)) if best else ("", 0)


def find_site(zmin, zmax, smin, smax, near=(100.515, 25.688), maxd_km=9.5):
    m = (DEM >= zmin) & (DEM <= zmax) & (SLOPE >= smin) & (SLOPE <= smax)
    rr, cc = np.nonzero(m)
    if rr.size == 0:
        return None
    lon = LON0 + cc / (nx - 1) * dlon
    lat = LAT1 - rr / (ny - 1) * dlat
    d = np.hypot((lon - near[0]) * 100.6, (lat - near[1]) * 110.9)
    ok = d <= maxd_km
    if not ok.any():
        return None
    i = int(np.argsort(d[ok])[0])
    return (float(lon[ok][i]), float(lat[ok][i]))


def xy(lon, lat):
    """经纬度 → 图面坐标（extent 0..EXT_X / 0..EXT_Y，北在上）"""
    return (lon - LON0) / dlon * EXT_X, (lat - LAT0) / dlat * EXT_Y


TOWN = (100.5164, 25.6898)
SITES = [("S1 集镇中心", TOWN)]
for lab, args in [("S2 坝心低洼", (1490, 1528, 0, 2.0)),
                  ("S3 坝缘坡脚", (1660, 1720, 8, 12)),
                  ("S4 半山台地", (2020, 2080, 12, 18)),
                  ("S5 山沟底", (2380, 2430, 0, 6)),
                  ("S6 山脊", (2820, 2900, 0, 60))]:
    s = find_site(*args)
    if s:
        SITES.append((lab, s))
if len(SITES) < 6:
    _lo = LON0 + np.arange(nx)[None, :] / (nx - 1) * dlon
    _la = LAT1 - np.arange(ny)[:, None] / (ny - 1) * dlat
    _d = np.hypot((_lo - TOWN[0]) * 100.6, (_la - TOWN[1]) * 110.9)
    _zz = np.where((_d <= 15) & (DEM > 2700), DEM, -1)
    _r, _c = np.unravel_index(int(np.argmax(_zz)), _zz.shape)
    SITES.append(("S6 山脊", (float(LON0 + _c / (nx - 1) * dlon), float(LAT1 - _r / (ny - 1) * dlat))))
    print("S6 以最高点兜底", SITES[-1])
print("选点：", [(a, round(b[0], 4), round(b[1], 4)) for a, b in SITES])

rows = []
for name, (lon, lat) in SITES:
    r, c = px(lon, lat)
    r4, c4 = px40(lon, lat)
    r3, c3 = px30(lon, lat)
    z = float(DEM[r, c])
    t = 18.6 - 0.0065 * (z - TVAL)
    frost2 = int(((TMIN - 0.0065 * (z - TVAL)) <= 2).sum() / 30)
    nm, nd = nearest_place(lon, lat)
    rows.append({"id": name.split()[0], "name": name, "lon": round(lon, 4), "lat": round(lat, 4), "near": nm,
                 "elev": round(z), "slope": round(float(SLOPE[r, c]), 1),
                 "aspect": round(float(ASPECT[r, c])), "tmean": round(t, 1), "frost2": frost2,
                 "rad": round(float(RAD_CAL[r4, c4])), "rad_sky": round(float(RAD_SKY[r4, c4])),
                 "block": round(float(BLOCK[r4, c4]), 1), "iso": round(float(ISO[r4, c4])),
                 "iso_road": round(float(ISO_R[r4, c4])) if ISO_R is not None else None,
                 "vis": bool(VIS[r4, c4]), "fault": round(float(DFAULT[r4, c4]), 2),
                 "amp": round(float(AMP[r4, c4]), 3), "slide": int(SLIDE[r4, c4]),
                 "wrisk": int(WRISK30[r3, c3]), "acc": round(float(ACC30[r3, c3]), 2)})
for d in rows:
    print(json.dumps(d, ensure_ascii=False))
json.dump(rows, open(os.path.join(G, "vol7_matrix.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)

# ---------- z1 ----------
COLS = [("高程 m", "elev", "{:.0f}"), ("坡度 °", "slope", "{:.1f}"), ("年均温 ℃", "tmean", "{:.1f}"),
        ("≤2℃\n日/年", "frost2", "{:.0f}"), ("年辐射\nkWh/m²", "rad", "{:.0f}"),
        ("集镇出发\n无路 min", "iso", "{:.0f}"),
        ("距示意\n断裂 km", "fault", "{:.2f}"), ("崩滑级\n1—5", "slide", "{:.0f}"),
        ("汇水筛查\n0—3 级", "wrisk", "{:.0f}")]
fig = plt.figure(figsize=(12.2, 6.0), dpi=200)
axm = fig.add_axes([0.004, 0.05, 0.355, 0.86]); axm.axis("off")
axm.imshow(mk.hillshade(DEM, 315, 42, 2.2), cmap="gray", vmin=0, vmax=1,
           extent=[0, EXT_X, 0, EXT_Y], origin="upper", aspect="equal")
axm.set_xlim(0, EXT_X); axm.set_ylim(0, EXT_Y)
axm.contour(np.linspace(0, EXT_X, nx), np.linspace(EXT_Y, 0, ny), DEM, levels=np.arange(1600, 3200, 400),
            colors="#5a4a38", linewidths=.7, alpha=.5, zorder=5)
OFF = {"S1": (10, 5), "S2": (10, 5), "S3": (10, -9), "S4": (-12, 6), "S5": (8, -12), "S6": (10, 3)}
for i, d in enumerate(rows, 1):
    x, y = xy(d["lon"], d["lat"])
    axm.plot(x, y, "o", ms=12, mfc="white", mec="#1d1a17", mew=1.1, zorder=8)
    axm.text(x, y, str(i), fontsize=7.2, color=INK, ha="center", va="center", zorder=9)
    axm.annotate(d["name"].split(" ", 1)[1], (x, y), textcoords="offset points", xytext=OFF.get(d["id"], (9, 2)),
                 fontsize=6.4, color=INK, zorder=9, ha="right" if OFF.get(d["id"], (9, 0))[0] < 0 else "left",
                 bbox=dict(fc="white", ec="none", alpha=.68, pad=.8))
mk.ornament(axm)
axm.set_title("六个点：从坝心到山脊", fontsize=9.2, color=INK, pad=6)

ax = fig.add_axes([0.435, 0.10, 0.555, 0.76])
M = np.array([[float(d[k]) for _, k, _ in COLS] for d in rows])
Mn = np.zeros_like(M)
for j in range(M.shape[1]):
    v = M[:, j]
    lo, hi = v.min(), v.max()
    Mn[:, j] = 0.5 if hi == lo else (v - lo) / (hi - lo)
cm = LinearSegmentedColormap.from_list("m", ["#eef2ea", "#cfe0d4", "#9fc4ab", "#6ba57f", "#c9a37a", "#b4573f"])
ax.imshow(Mn, cmap=cm, vmin=0, vmax=1, aspect="auto", alpha=.9)
for i in range(M.shape[0]):
    for j in range(M.shape[1]):
        s = COLS[j][2].format(M[i, j])
        ax.text(j, i, s, ha="center", va="center", fontsize=8.2 if len(s) < 5 else 7.4,
                color="#1d1a17", fontweight="bold" if j in (5, 6) else "normal")
ax.set_xticks(range(len(COLS)))
ax.set_xticklabels([c[0] for c in COLS], fontsize=7.4, color=INK)
ax.set_yticks(range(len(rows)))
ax.set_yticklabels([f"S{i+1} {rows[i]['name'].split(' ', 1)[1]}" for i in range(len(rows))],
                   fontsize=8.0, color=INK)
ax.tick_params(axis="y", pad=2)
ax.xaxis.tick_top()
ax.tick_params(length=0)
for sp in ax.spines.values():
    sp.set_visible(False)
ax.set_title("同一块地的十种读法（颜色只表示在本列里的相对高低）", fontsize=9.2, color=INK, pad=26)
mk.save(fig, "z1-liudu-juzhen", maxw=1600)

# ---------- z2 ----------
z_ = DEM.ravel(); s_ = SLOPE.ravel()
ok = (z_ > 1200) & np.isfinite(s_)
z_, s_ = z_[ok], s_[ok]
N = z_.size
ZONE = [("封育", lambda z, s: (s >= 35) | (z >= 2800)),
        ("林牧", lambda z, s: (s >= 25) | (z >= 2400)),
        ("果园与台地", lambda z, s: s >= 15),
        ("粮食与经济作物", lambda z, s: s >= 5),
        ("建设与菜地", lambda z, s: s < 5)]
cover = np.zeros(N, bool); res = []
for name, f in ZONE:
    m = f(z_, s_) & ~cover
    cover |= m
    res.append((name, int(m.sum()), round(100 * m.mean(), 1)))
    print("zone", name, int(m.sum()), round(100 * m.mean(), 1), "%")
zb = np.arange(1450, 3175, 15); sb = np.arange(0, 76, 1)
H2, xe, ye = np.histogram2d(s_, z_, bins=[sb, zb])
Hp = 100 * ndimage.gaussian_filter(H2, 1.1) / N
V0 = float(Hp.max()) * 0.004
fig = plt.figure(figsize=(8.8, 5.4), dpi=210)
ax = fig.add_axes([0.075, 0.115, 0.50, 0.77])
cm2 = LinearSegmentedColormap.from_list("d", ["#faf8f4", "#e6eede", "#bfd2b6", "#8fb193", "#5a8570", "#2f5a4d"])
im = ax.pcolormesh(xe, ye, np.ma.masked_where(Hp.T <= V0, Hp.T), cmap=cm2,
                   norm=LogNorm(vmin=V0, vmax=Hp.max()), shading="auto", zorder=2)
for xv in (5, 15, 25, 35):
    ax.plot([xv, xv], [1450, 3150], color="#5c4a38", lw=.9, ls="--", alpha=.8, zorder=3)
    ax.text(xv + 0.5, 3106, f"{xv}°", fontsize=6.6, color="#5c4a38", zorder=5,
            bbox=dict(fc="white", ec="none", alpha=.62, pad=.8))
for zv, t in ((2400, "2400 m 林牧线"), (2800, "2800 m 封育线")):
    ax.plot([0, 62], [zv, zv], color="#5c4a38", lw=.9, ls="--", alpha=.8, zorder=3)
    ax.text(61.6, zv + 24, t, fontsize=6.6, color="#5c4a38", ha="right", zorder=5,
            bbox=dict(fc="white", ec="none", alpha=.62, pad=.8))
for i, d in enumerate(rows, 1):
    ax.plot(d["slope"], d["elev"], "o", ms=5.0, mfc="white", mec="#1d1a17", mew=1.0, zorder=6)
    ax.annotate(f"S{i}", (d["slope"], d["elev"]), textcoords="offset points",
                xytext=(-14, 2) if d["id"] == "S1" else ((7, -11) if d["id"] == "S2" else (6, 3)),
                fontsize=6.8, color=INK, zorder=7)
ax.set_xlabel("坡度 °（Horn 3×3，8.6 m 格网）", fontsize=8, color=INK)
ax.set_ylabel("高程 m", fontsize=8, color=INK)
ax.set_xlim(0, 62); ax.set_ylim(1450, 3150)
ax.tick_params(colors=INK, labelsize=7)
for sp in ["top", "right"]:
    ax.spines[sp].set_visible(False)
cax = fig.add_axes([0.585, 0.115, 0.015, 0.77])
cb = fig.colorbar(im, cax=cax)
cb.set_label("占图幅面积 %（对数）", fontsize=6.6, color=INK, labelpad=2)
cb.ax.tick_params(labelsize=6.2, colors=INK, length=2); cb.outline.set_linewidth(.4)
ax2 = fig.add_axes([0.715, 0.115, 0.27, 0.77])
cols_b = ["#4f6b62", "#7f9e74", "#c9b46a", "#d9a05f", "#c9734f"]
yy = np.arange(len(res))[::-1]
ax2.barh(yy, [r[2] for r in res], color=cols_b, edgecolor="white", lw=.6, height=.60)
for y0, (nm, n, pc) in zip(yy, res):
    ax2.text(pc + 1.5, y0, f"{pc}%", va="center", fontsize=7, color=INK)
ax2.set_yticks(yy); ax2.set_yticklabels(["封育", "林牧", "果园·台地", "粮作", "建设/菜地"], fontsize=7.4, color=INK)
ax2.set_xlim(0, max(r[2] for r in res) * 1.45)
ax2.set_xlabel("假设分类占图幅面积 %", fontsize=7.4, color=INK)
ax2.tick_params(colors=INK, labelsize=6.6); ax2.grid(axis="x", color="#eee8de", lw=.5)
for sp in ["top", "right"]:
    ax2.spines[sp].set_visible(False)
ax.set_title("坡度 × 高程：两条判据一起用", fontsize=9.6, color=INK, pad=10)
mk.save(fig, "z2-shidu-gaocheng", maxw=1500)
json.dump({"zones": [{"name": r[0], "cells": r[1], "pct": r[2]} for r in res], "n_cells": int(N)},
          open(os.path.join(G, "vol7_zones.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)

# ---------- z3 ----------
wr40 = resample30(WRISK30.astype(float))
h_w = wr40 >= 2
h_s = (DFAULT <= 2.0) & (AMP >= 0.80)
h_q = SLIDE == 5  # vol6 的粗网格以 1—5 编码，5 为最高档。
score = h_w.astype(int) + h_s.astype(int) + h_q.astype(int)
cell_km2 = (CS40 / 1000.0) ** 2
n_r = {k: int(np.count_nonzero(score == k)) for k in range(4)}
pct_r = {k: round(100 * float((score == k).mean()), 1) for k in range(4)}
km2_r = {k: round(n * cell_km2, 2) for k, n in n_r.items()}
h_q_pct = 100 * float(h_q.mean())
pair_masks = {"water_shaking": h_w & h_s & (score == 2),
              "water_slide": h_w & h_q & (score == 2),
              "shaking_slide": h_s & h_q & (score == 2)}
pair_cells = {name: int(mask.sum()) for name, mask in pair_masks.items()}
print("叠加占比", pct_r, "面积", km2_r,
      "| 水", round(100 * float(h_w.mean()), 1), "震", round(100 * float(h_s.mean()), 1),
      "滑", round(h_q_pct, 1), "| 两项组合", pair_cells)

lab2, n2 = ndimage.label(score >= 2)
sizes = ndimage.sum(np.ones_like(score, dtype=float), lab2, range(1, n2 + 1)) if n2 else np.array([])
clusters = []
if n2:
    for i in np.argsort(-sizes)[:12]:
        if sizes[i] * cell_km2 < 0.08:
            continue
        rr, cc = np.nonzero(lab2 == i + 1)
        r0, c0 = int(rr.mean()), int(cc.mean())
        lon = LON0 + c0 / (W40 - 1) * dlon; lat = LAT1 - r0 / (H40 - 1) * dlat
        nm, dd = nearest_place(lon, lat)
        clusters.append({"lon": round(lon, 4), "lat": round(lat, 4), "km2": round(float(sizes[i]) * cell_km2, 2),
                         "max_score": int(score[rr, cc].max()), "near": nm, "near_km": dd,
                         "paired_cells": {name: int(mask[rr, cc].sum()) for name, mask in pair_masks.items()},
                         "three_cells": int((score[rr, cc] == 3).sum())})
print("簇数", len(clusters))
for c_ in clusters[:8]:
    print("  ", c_)
json.dump({"cells": n_r, "pct": pct_r, "km2": km2_r, "paired_cells": pair_cells,
           "h_w_pct": round(100 * float(h_w.mean()), 1), "h_s_pct": round(100 * float(h_s.mean()), 1),
           "h_q_pct": round(h_q_pct, 1), "cell_km2": round(cell_km2, 5),
           "clusters": clusters}, open(os.path.join(G, "vol7_risk.json"), "w", encoding="utf-8"),
          ensure_ascii=False, indent=1)

fig = plt.figure(figsize=(7.6, 6.4), dpi=200)
ax = fig.add_axes([0.0, 0.10, 1.0, 0.88]); ax.axis("off")
ax.imshow(mk.hillshade(DEM, 315, 42, 2.4), cmap="gray", vmin=0, vmax=1,
          extent=[0, EXT_X, 0, EXT_Y], origin="upper", aspect="equal", alpha=.5)
cm3 = ListedColormap(["#f2dfae", "#d9883f", "#9c3b2a"])
norm3 = BoundaryNorm([0.5, 1.5, 2.5, 3.5], 3)
ext = [0, EXT_X, 0, EXT_Y]
ax.imshow(np.ma.masked_where(score < 2, score), cmap=cm3, norm=norm3, alpha=.92,
          extent=ext, origin="upper", aspect="equal", interpolation="nearest")
ax.set_xlim(0, EXT_X); ax.set_ylim(0, EXT_Y)
COFF = [(9, 4), (9, -12), (-16, 4), (-4, 11), (9, -12)]
for k, cl in enumerate(clusters[:5], 1):
    x, y = xy(cl["lon"], cl["lat"])
    ax.plot(x, y, "s", ms=9, mfc="none", mec="#1d1a17", mew=1.2, zorder=8)
    ax.annotate(f"C{k}", (x, y), textcoords="offset points", xytext=COFF[(k - 1) % len(COFF)],
                fontsize=7.2, color="#1d1a17", ha="center", va="center", zorder=9,
                bbox=dict(fc="white", ec="none", alpha=.8, pad=1.0))
x, y = xy(*TOWN)
ax.plot(x, y, "*", ms=13, mfc="#c0392b", mec="white", mew=.8, zorder=9)
ax.text(x + .35, y + .35, "集镇", fontsize=7, color="#7b241c", zorder=9,
        bbox=dict(fc="white", ec="none", alpha=.6, pad=.8))
mk.ornament(ax)
hs_ = [Rectangle((0, 0), 1, 1, fc="#d9883f", alpha=.95), Rectangle((0, 0), 1, 1, fc="#9c3b2a", alpha=.95)]
ax.legend(hs_, [f"两项同时成立（{pct_r[2]:.1f}%，{km2_r[2]:.2f} km²）",
                f"三项同时成立（{n_r[3]} 格）"], loc="lower right", fontsize=7,
          frameon=True, facecolor="white", framealpha=.85, edgecolor="#e0d9cf",
          title="水 · 震 · 滑 叠加", title_fontsize=7)
mk.save(fig, "z3-sanxian-diejia", maxw=1150, quality=72)

# ---------- z4 ----------
# 时间 × 日照：坝区平地辐射几乎一样，要更晒得上坡
iso = np.where(ISO < 0, np.nan, ISO)
ok4 = np.isfinite(iso) & (RAD_CAL > 0)
flat = ok4 & (SLOPE40 < 10)
print("坡度<10° 格点", int(flat.sum()), "km²", round(float(flat.sum()) * cell_km2, 1),
      "| 平地辐射 p10/p50/p90",
      [round(float(np.percentile(RAD_CAL[flat], q))) for q in (10, 50, 90)])


def patch_stat(m):
    lab_, n_ = ndimage.label(m)
    if not n_:
        return 0.0, None
    sz = ndimage.sum(np.ones_like(m, dtype=float), lab_, range(1, n_ + 1))
    b = int(np.argmax(sz)) + 1
    rr, cc = np.nonzero(lab_ == b)
    return float(sz.max()) * cell_km2, (int(rr.mean()), int(cc.mean()))


BINS = [(0, 15), (15, 30), (30, 45), (45, 60), (60, 90), (90, 120), (120, 180)]
tbl = []
for lo, hi in BINS:
    m = flat & (ISO >= lo) & (ISO < hi)
    if not m.any():
        continue
    a = RAD_CAL[m]
    tbl.append({"lo": lo, "hi": hi, "cells": int(m.sum()), "km2": round(float(m.sum()) * cell_km2, 2),
                "p10": round(float(np.percentile(a, 10))), "med": round(float(np.percentile(a, 50))),
                "p90": round(float(np.percentile(a, 90)))})
    print(f"{lo:>3}–{hi:<3} min  平地 {tbl[-1]['km2']:>6} km²  辐射 p10/中位/p90 = "
          f"{tbl[-1]['p10']}/{tbl[-1]['med']}/{tbl[-1]['p90']}")

# 辐射门槛逐级扫过「平地 × 时间」
tab2 = []
for rm in (1780, 1820, 1880):
    row = []
    for tm in (15, 30, 60, 120):
        m = flat & (ISO <= tm) & (RAD_CAL >= rm)
        big, _ = patch_stat(m)
        row.append({"rad_min": rm, "iso_max": tm, "cells": int(m.sum()),
                    "km2": round(float(m.sum()) * cell_km2, 2), "max_patch_km2": round(big, 2)})
    tab2 += row
    print(f"平地 rad≥{rm}: " + " | ".join(f"{d['iso_max']}min {d['km2']}km²(连片{d['max_patch_km2']})" for d in row))

hi_rad = (RAD_CAL >= 1850) & ok4
print("辐射≥1850 全坡面", round(float(hi_rad.sum()) * cell_km2, 1), "km²",
      "中位坡度", round(float(np.median(SLOPE40[hi_rad])), 1), "°",
      "中位步行", round(float(np.median(ISO[hi_rad]))), "min",
      "其中坡度<10°", round(float((hi_rad & (SLOPE40 < 10)).sum()) * cell_km2, 2), "km²")
sel = flat & (ISO <= 30) & (RAD_CAL >= 1820)
big, best_rc = patch_stat(sel)
best_info = {}
if best_rc:
    r_b, c_b = best_rc
    lon_b = LON0 + c_b / (W40 - 1) * dlon; lat_b = LAT1 - r_b / (H40 - 1) * dlat
    nm, dd = nearest_place(lon_b, lat_b)
    best_info = {"lon": round(lon_b, 4), "lat": round(lat_b, 4), "km2": round(big, 2),
                 "rad": round(float(RAD_CAL[r_b, c_b])), "iso": round(float(ISO[r_b, c_b])),
                 "slope": round(float(SLOPE40[r_b, c_b]), 1), "near": nm, "near_km": dd,
                 "kwh_per_kwp": round(float(RAD_CAL[r_b, c_b]) * 0.80)}
print("最大连片（30 min·平地·rad≥1820）", best_info)
json.dump({"flat_km2": round(float(flat.sum()) * cell_km2, 1), "bins": tbl, "table": tab2,
           "hi_rad_km2": round(float(hi_rad.sum()) * cell_km2, 1),
           "hi_rad_med_slope": round(float(np.median(SLOPE40[hi_rad])), 1),
           "hi_rad_med_iso": round(float(np.median(ISO[hi_rad]))),
           "hi_rad_flat_km2": round(float((hi_rad & (SLOPE40 < 10)).sum()) * cell_km2, 2),
           "best": best_info},
          open(os.path.join(G, "vol7_site.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)

fig = plt.figure(figsize=(11.0, 5.0), dpi=200)
ax = fig.add_axes([0.075, 0.125, 0.30, 0.72])
xb = [(d["lo"] + d["hi"]) / 2 for d in tbl]
ax.fill_between(xb, [d["p10"] for d in tbl], [d["p90"] for d in tbl], color="#cfdcc9", alpha=.85,
                label="平地：p10—p90")
ax.plot(xb, [d["med"] for d in tbl], "-o", color="#3f7d5c", ms=4.4, lw=1.4, label="平地：中位")
allmed = []
for d in tbl:
    m = ok4 & (ISO >= d["lo"]) & (ISO < d["hi"])
    allmed.append(float(np.percentile(RAD_CAL[m], 50)))
ax.plot(xb, allmed, "--s", color="#b4573f", ms=3.6, lw=1.1, label="全域（含坡地）：中位")
ax.axhline(1850, color="#8a5a3b", lw=.8, ls=":")
ax.text(172, 1858, "1850", fontsize=6.6, color="#8a5a3b", ha="right")
ax.set_xlabel("从集镇出发的无路模型时间（分钟）", fontsize=7.6, color=INK)
ax.set_ylabel("校准后年辐射 kWh/m²", fontsize=7.6, color=INK)
ax.set_xlim(0, 180); ax.set_ylim(1600, 1980)
ax.tick_params(colors=INK, labelsize=6.6)
ax.legend(fontsize=6.4, frameon=False, loc="lower right")
for sp in ["top", "right"]:
    ax.spines[sp].set_visible(False)
ax.set_title("不同时间分档的年辐射", fontsize=8.4, color=INK, pad=8)

ax4 = fig.add_axes([0.40, 0.02, 0.59, 0.90]); ax4.axis("off")
ax4.imshow(mk.hillshade(DEM, 315, 42, 2.4), cmap="gray", vmin=0, vmax=1,
           extent=[0, EXT_X, 0, EXT_Y], origin="upper", aspect="equal", alpha=.5)
ax4.imshow(np.ma.masked_where(~hi_rad, np.ones_like(RAD_CAL)), cmap=ListedColormap(["#c9862f"]), alpha=.82,
           extent=[0, EXT_X, 0, EXT_Y], origin="upper", aspect="equal", interpolation="nearest")
ax4.imshow(np.ma.masked_where(~sel, np.ones_like(RAD_CAL)), cmap=ListedColormap(["#2f6b52"]), alpha=.95,
           extent=[0, EXT_X, 0, EXT_Y], origin="upper", aspect="equal", interpolation="nearest")
ax4.contour(np.linspace(0, EXT_X, W40), np.linspace(EXT_Y, 0, H40), np.nan_to_num(iso, nan=1e4),
            levels=[15, 30, 60], colors=["#8f3a26"], linewidths=[.9])
ax4.text(EXT_X * 0.985, EXT_Y * 0.975, "红线：15 / 30 / 60 分钟步行等时线", fontsize=6.8, color="#8f3a26",
         ha="right", va="top", bbox=dict(fc="white", ec="none", alpha=.72, pad=1.2), zorder=9)
ax4.set_xlim(0, EXT_X); ax4.set_ylim(0, EXT_Y)
x, y = xy(*TOWN)
ax4.plot(x, y, "*", ms=13, mfc="#1d1a17", mec="white", mew=.8, zorder=9)
ax4.text(x + .3, y + .3, "集镇", fontsize=6.8, color="#1d1a17", zorder=9,
         bbox=dict(fc="white", ec="none", alpha=.68, pad=1))
if best_info:
    x, y = xy(best_info["lon"], best_info["lat"])
    ax4.plot(x, y, "o", ms=6, mfc="none", mec="#2f6b52", mew=1.6, zorder=10)
mk.ornament(ax4)
ax4.set_title("橙：辐射 ≥1850 的地块（几乎都在坡上）　绿：30 min 内且平地且 ≥1820", fontsize=8.0, color=INK, pad=6)
mk.save(fig, "z4-jin-qie-shai", maxw=1500)

# ---------- z5 判断树 ----------
fig = plt.figure(figsize=(8.8, 5.0), dpi=200)
ax = fig.add_axes([0, 0, 1, 1]); ax.axis("off"); ax.set_xlim(0, 100); ax.set_ylim(0, 100)


def box(x, y, w, h, t, fc, ec, fs=7.6, bold=False):
    ax.add_patch(Rectangle((x, y), w, h, fc=fc, ec=ec, lw=.8, zorder=3))
    ax.text(x + w / 2, y + h / 2, t, ha="center", va="center", fontsize=fs, color=INK,
            zorder=4, fontweight="bold" if bold else "normal", linespacing=1.6)


def arr(x0, y0, x1, y1):
    ax.annotate("", xy=(x1, y1), xytext=(x0, y0),
                arrowprops=dict(arrowstyle="-|>,head_width=.16,head_length=.32", color="#6d5c4a", lw=.85), zorder=2)


box(2, 84, 27, 11, "第一问\n水能不能到这块地", "#eef2ea", "#3f7d5c", 8.0, True)
box(36.5, 84, 27, 11, "第二问\n坡多陡、朝哪边", "#eef2ea", "#3f7d5c", 8.0, True)
box(71, 84, 27, 11, "第三问\n离路与集镇多远", "#eef2ea", "#3f7d5c", 8.0, True)
arr(29, 89.5, 36.5, 89.5); arr(63.5, 89.5, 71, 89.5)
box(2, 63, 27, 15, "灌溉/引洱入宾可达 → 菜地、粮作\n雨养 → 果树、牧草、旱作\n两库（人池湖 158.7 万 m³、\n乌龙坝 327.8 万 m³）各有用途", "#fffdf9", "#c9b46a", 7.2)
box(36.5, 63, 27, 15, "按地表坡度、高程初筛\n缓坡看地块边界与机械条件\n坡地查水土保持与作业安全\n再核对用途、土壤及用水", "#fffdf9", "#c9b46a", 7.2)
box(71, 63, 27, 15, "先查路接到哪里、谁能使用\n在无路模型 120 min 圈内\n"
    f"有路模型平均省 {save_mean_120:.1f} min\n到现场核实路线与季节差异", "#fffdf9", "#c9b46a", 7.2)
arr(15.5, 84, 15.5, 78); arr(50, 84, 50, 78); arr(84.5, 84, 84.5, 78)
box(2, 33, 27, 23, "第四问　风险筛查\n· 距示意断裂 ≤2 km 且代理 ≥0.80\n"
    f"· 崩滑最高档（5 级，占 {h_q_pct:.1f}%）\n· 汇水邻域筛查 ≥2 级\n"
    f"两项重叠 {km2_r[2]:.2f} km²，\n三项重叠 {n_r[3]} 格", "#fdf4ee", "#b4573f", 7.0)
box(36.5, 33, 27, 23, "第五问　日照定用途\n· 平地辐射第 90 百分位约 1811\n· ≥1850 的 38.8 km² 中位坡度 21°、\n  无路模型中位 204 min\n· 最佳倾角 23°、朝南\n· 坝区每 kWp 首年约 1516 kWh", "#fffdf9", "#c08a4a", 7.0)
box(71, 33, 27, 23, "第六问　值不值得修路\n· 沿拟修路线看路宽、纵坡\n· 查弯道、排水和雨后能否走\n· 估算运输、施工和养护费用\n· 实地核实后再比方案", "#fffdf9", "#8a7a5c", 7.2)
arr(15.5, 63, 15.5, 56); arr(50, 63, 50, 56); arr(84.5, 63, 84.5, 56)
box(7, 6, 86, 20, "落笔一页：先定水，再定坡，再定路；风险只做减法，不做加分；日照决定「这块地适合什么」，\n不是「能不能用」。每条判断都要能回到某一张图、某一行数字——回不去，就不写。", "#eef2ea", "#3f7d5c", 8.6, True)
arr(15.5, 33, 40, 26); arr(50, 33, 52, 26); arr(84.5, 33, 62, 26)
fig.suptitle("六问六答：把六部图压成一次判断", fontsize=10.6, color=INK, y=0.985)
mk.save(fig, "z5-panduan-shu", maxw=1400)
print("done z1-z5")
