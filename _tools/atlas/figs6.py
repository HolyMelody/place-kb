# -*- coding: utf-8 -*-
"""第六部《地质与震动》7 张图 + 站点指标落盘。
所有数字由本脚本真实运行产出；断裂线为文献描述示意（非实测矢量）。
输出：C:\\tmp\\geo\\figs\\g*.webp(+png)；C:\\tmp\\geo\\vol6\\spots.json；vol6\\stats6.json。
"""
import os, json, math, datetime as dt
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LightSource, LinearSegmentedColormap, BoundaryNorm, ListedColormap
from matplotlib.patches import Rectangle, Patch
from scipy import ndimage
import mapkit as mk
from mapkit import DEM, SLOPE, RELIEF, ROUGH, CURV, SX, SY, EXT_X, EXT_Y, LAND, OUT, save, hillshade, META

G = mk.G
V6 = os.path.join(G, "vol6")
os.makedirs(V6, exist_ok=True)
INK = "#3a2e24"; MUT = "#8a7a68"
TOWN = (100.5208, 25.6908)
plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False

# ---------------------------------------------------------------- 目录读取
def load_cat(tag):
    gj = json.load(open(os.path.join(V6, tag + ".geojson"), encoding="utf-8"))
    ev = []
    for f in gj["features"]:
        p = f["properties"]
        lon, lat = f["geometry"]["coordinates"][:2]
        if p["mag"] is None or p["time"] is None:
            continue
        ev.append(dict(t=p["time"], lon=lon, lat=lat, mag=float(p["mag"]),
                       place=p.get("place") or "", id=f["id"]))
    return ev

M4 = load_cat("m4_1900")
M3 = load_cat("m3_1970")
print("catalog m4 n=", len(M4), " m3 n=", len(M3))

# ---------------------------------------------------------------- 断裂（示意）
# 每条：名称、走向、性质、示意折线(lon,lat)、文献来源编号、活动性
FAULTS = [
    dict(key="F1", name="宾川断裂（程海—宾川断裂带主干南段）", trend="近南北向",
         kind="正断兼左旋走滑，强活动",
        poly=[(100.640, 25.96), (100.600, 25.82), (100.585, 25.70), (100.570, 25.56)],
        src="S2,S3"),
    dict(key="F2", name="上沧—鱼棚断裂", trend="北东向", kind="左旋走滑，中活动",
        poly=[(100.300, 25.52), (100.380, 25.60), (100.450, 25.68), (100.500, 25.77)],
        src="S2"),
    dict(key="F5", name="片角—宾居断裂（宾居—河曲一线）", trend="近南北向", kind="左旋兼正断，弱活动",
        poly=[(100.470, 25.86), (100.465, 25.72), (100.460, 25.58)],
        src="S4"),
    dict(key="F3", name="程海断裂北段（永胜—程海—期纳段）", trend="近南北向",
         kind="正断兼左旋，强活动段",
        poly=[(100.620, 26.72), (100.610, 26.55), (100.600, 26.30), (100.595, 26.12)],
        src="S1,S2"),
    dict(key="F4", name="洱海断裂带（点苍山山前）", trend="北西向", kind="正断，远场",
        poly=[(99.850, 25.98), (99.950, 25.85), (100.050, 25.72), (100.120, 25.60)],
        src="S5,S6"),
    dict(key="F6", name="红河断裂（弥渡以南段）", trend="北西向", kind="右旋走滑，远场",
        poly=[(100.260, 25.34), (100.420, 25.26), (100.600, 25.18), (100.760, 25.12)],
        src="S7"),
]

def hav(lon1, lat1, lon2, lat2):
    R = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1); dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * R * math.asin(math.sqrt(a))

def seg_dist(px, py, a, b):
    """点到线段距离 km（球面平面近似，短距内用经纬度平面）"""
    lat0 = (py + a[1] + b[1]) / 3
    kx = 111.32 * math.cos(math.radians(lat0)); ky = 110.94
    Ax, Ay = a[0] * kx, a[1] * ky
    Bx, By = b[0] * kx, b[1] * ky
    Px, Py = px * kx, py * ky
    dx, dy = Bx - Ax, By - Ay
    L2 = dx * dx + dy * dy
    t = 0 if L2 == 0 else ((Px - Ax) * dx + (Py - Ay) * dy) / L2
    t = max(0.0, min(1.0, t))
    qx, qy = Ax + t * dx, Ay + t * dy
    return math.hypot(Px - qx, Py - qy)

def fault_town_dist(f):
    return min(seg_dist(TOWN[0], TOWN[1], f["poly"][i], f["poly"][i + 1])
               for i in range(len(f["poly"]) - 1))

for f in FAULTS:
    f["d_town"] = fault_town_dist(f)
    f["tier"] = "近" if f["d_town"] <= 25 else ("中" if f["d_town"] <= 60 else "远")
    print(f["key"], f["name"], "d=%.1f km" % f["d_town"], f["tier"])

# ---------------------------------------------------------------- 本地栅格坐标
def lonlat2rc(lon, lat):
    r = (META["lat1"] - lat) / (META["lat1"] - META["lat0"]) * (META["ny"] - 1)
    c = (lon - META["lon0"]) / (META["lon1"] - META["lon0"]) * (META["nx"] - 1)
    return r, c

# 断层栅格掩膜（本地框内）
fault_mask = np.zeros(DEM.shape, dtype=bool)
for f in FAULTS:
    for a, b in zip(f["poly"][:-1], f["poly"][1:]):
        n = max(2, int(math.hypot((b[0] - a[0]) * 111, (b[1] - a[1]) * 111) * 2))
        for k in range(n + 1):
            lon = a[0] + (b[0] - a[0]) * k / n
            lat = a[1] + (b[1] - a[1]) * k / n
            r, c = lonlat2rc(lon, lat)
            if 0 <= r < DEM.shape[0] and 0 <= c < DEM.shape[1]:
                fault_mask[int(r), int(c)] = True

# 到最近断层距离（m）
dist_fault_m = ndimage.distance_transform_edt(~fault_mask, sampling=(SY, SX))
dist_fault_km = dist_fault_m / 1000.0

# 分区掩膜
basin = (DEM < 1700) & (SLOPE < 8)
gentle = (SLOPE >= 8) & (SLOPE < 20) & ~basin
mountain = ~basin & ~gentle
print("zones: basin %.1f%% gentle %.1f%% mountain %.1f%%" % (
    100 * basin.mean(), 100 * gentle.mean(), 100 * mountain.mean()))

# ---------------------------------------------------------------- g1 区域构造
LON0, LON1, LAT0, LAT1 = 99.85, 100.95, 25.05, 26.85
fig, ax = plt.subplots(figsize=(7.6, 7.4), dpi=210)
ax.set_xlim(LON0, LON1); ax.set_ylim(LAT0, LAT1)
ax.set_aspect(1 / math.cos(math.radians(25.7)))
ax.set_facecolor(LAND)
# 本地 DEM 晕渲嵌底
hs = hillshade(DEM, az=315, alt=42, ve=2.0)
ax.imshow(hs, cmap="gray", alpha=0.85, extent=[META["lon0"], META["lon1"], META["lat0"], META["lat1"]],
          origin="upper", zorder=1)
ax.add_patch(Rectangle((META["lon0"], META["lat0"]), META["lon1"] - META["lon0"],
                       META["lat1"] - META["lat0"], fc="none", ec=MUT, lw=.8, ls="--", zorder=2))
TIER_C = {"近": "#b4573f", "中": "#d08a5a", "远": "#8a7a68"}
for f in FAULTS:
    xs = [p[0] for p in f["poly"]]; ys = [p[1] for p in f["poly"]]
    ax.plot(xs, ys, color=TIER_C[f["tier"]], lw=2.0 if f["tier"] == "近" else 1.4,
            alpha=.92, zorder=4, solid_capstyle="round")
    ax.text(xs[-1], ys[-1], f["key"], color=TIER_C[f["tier"]], fontsize=7.6,
            fontweight="bold", zorder=5)
# 集镇
ax.scatter([TOWN[0]], [TOWN[1]], s=46, marker="*", color="#2b231d", zorder=6)
ax.annotate("宾居集镇", (TOWN[0], TOWN[1]), textcoords="offset points", xytext=(8, 4),
            fontsize=8.6, color=INK, zorder=6)
ax.text(LON0 + .02, LAT0 + .05, "断裂线据公开文献描述示意，非实测矢量；本地框为 8.6 m DEM 范围",
        fontsize=6.8, color=MUT)
# 指北针与比例尺
ax.annotate("", xy=(LON1 - .06, LAT1 - .12), xytext=(LON1 - .06, LAT1 - .22),
            arrowprops=dict(arrowstyle="-|>", color=INK, lw=1.0))
ax.text(LON1 - .06, LAT1 - .08, "N", fontsize=8.6, ha="center", color=INK, fontweight="bold")
sx0, sy0 = LON0 + .08, LAT0 + .12
ax.plot([sx0, sx0 + .18], [sy0, sy0], color=INK, lw=2.2)
ax.text(sx0, sy0 + .03, "0        20 km", fontsize=6.6, color=INK)
ax.set_xticks([]); ax.set_yticks([])
for s in ax.spines.values(): s.set_color("#d8d0c5")
leg = [Patch(fc=TIER_C["近"], label="近场（≤25 km）"), Patch(fc=TIER_C["中"], label="中场（25–60 km）"),
       Patch(fc=TIER_C["远"], label="远场（>60 km）")]
ax.legend(handles=leg, loc="upper right", fontsize=7, frameon=True, facecolor="white",
          framealpha=.85, edgecolor="#e0d9cf")
save(fig, "g1-gouzao", maxw=1500)

# ---------------------------------------------------------------- g2 历史地震分布
# 年代五分档
def year_of(e):
    return (dt.datetime(1970, 1, 1, tzinfo=dt.UTC) + dt.timedelta(milliseconds=e["t"])).year
bins = [1925, 1960, 1980, 2000, 2015, 2027]
bin_col = ["#c9d9e8", "#8fb8c9", "#5d93ad", "#3f6f8c", "#1d4a63"]
fig, ax = plt.subplots(figsize=(7.6, 7.4), dpi=210)
ax.set_xlim(LON0, LON1); ax.set_ylim(LAT0, LAT1); ax.set_aspect(1 / math.cos(math.radians(25.7)))
ax.set_facecolor(LAND)
ax.imshow(hs, cmap="gray", alpha=.8, extent=[META["lon0"], META["lon1"], META["lat0"], META["lat1"]],
          origin="upper", zorder=1)
ax.add_patch(Rectangle((META["lon0"], META["lat0"]), META["lon1"] - META["lon0"],
                       META["lat1"] - META["lat0"], fc="none", ec=MUT, lw=.8, ls="--", zorder=2))
# 坝区代理轮廓
b = basin.astype(float)
ax.contour(b, levels=[.5], extent=[META["lon0"], META["lon1"], META["lat0"], META["lat1"]],
           colors=["#3f7d5c"], lw=.9, zorder=3)
for i in range(len(bins) - 1):
    ev = [e for e in M4 if bins[i] <= year_of(e) < bins[i + 1]]
    for e in ev:
        ax.scatter(e["lon"], e["lat"], s=14 + (e["mag"] - 4) * 22, color=bin_col[i],
                   edgecolor="white", lw=.5, alpha=.9, zorder=4)
# 最近震中
near = min(M4, key=lambda e: hav(TOWN[0], TOWN[1], e["lon"], e["lat"]))
d_near = hav(TOWN[0], TOWN[1], near["lon"], near["lat"])
ax.scatter([near["lon"]], [near["lat"]], s=70, marker="D", fc="none", ec="#b4573f", lw=1.2, zorder=5)
ax.annotate("最近震中 %.1f km（M%.1f）" % (d_near, near["mag"]),
            (near["lon"], near["lat"]), textcoords="offset points", xytext=(-12, 12),
            ha="right", fontsize=7, color="#b4573f", zorder=6)
ax.scatter([TOWN[0]], [TOWN[1]], s=46, marker="*", color="#2b231d", zorder=6)
ax.annotate("宾居集镇", (TOWN[0], TOWN[1]), textcoords="offset points", xytext=(10, -12),
            fontsize=8.6, color=INK, zorder=6)
# 文献历史强震（仪器目录之外）
lit = [("1515 永胜 7¾ 级", 100.70, 26.70, (10, -10)),
       ("1652 弥渡 M7.0", 100.60, 25.20, (10, 6)),
       ("1803 宾川南 6¼ 级", 100.50, 25.70, (-12, -16))]
for nm, lo, la, off in lit:
    ax.scatter([lo], [la], s=60, marker="^", color="#8a5a3b", edgecolor="white", zorder=5)
    ax.annotate(nm, (lo, la), fontsize=6.6, color="#8a5a3b", zorder=6,
                textcoords="offset points", xytext=off, ha="left" if off[0] > 0 else "right")
n20 = sum(1 for e in M4 if hav(TOWN[0], TOWN[1], e["lon"], e["lat"]) <= 20)
n50 = sum(1 for e in M4 if hav(TOWN[0], TOWN[1], e["lon"], e["lat"]) <= 50)
n100 = sum(1 for e in M4 if hav(TOWN[0], TOWN[1], e["lon"], e["lat"]) <= 100)
ax.text(LON0 + .02, LAT0 + .05,
        "M≥4 目录 %d 条（USGS，1925—2026）；≤20 km %d 条，≤50 km %d 条，≤100 km %d 条" % (len(M4), n20, n50, n100),
        fontsize=6.8, color=MUT)
leg = [plt.Line2D([0], [0], marker="o", ls="none", mfc=bin_col[i], mec="white", ms=8,
                  label="%d—%d" % (bins[i], bins[i + 1] - 1)) for i in range(5)]
leg.append(plt.Line2D([0], [0], marker="^", ls="none", mfc="#8a5a3b", mec="white", ms=8, label="文献历史强震"))
ax.legend(handles=leg, loc="upper right", fontsize=6.8, frameon=True, facecolor="white",
          framealpha=.85, edgecolor="#e0d9cf", ncol=2)
ax.set_xticks([]); ax.set_yticks([])
for s in ax.spines.values(): s.set_color("#d8d0c5")
save(fig, "g2-zhenzhong", maxw=1500)

# ---------------------------------------------------------------- g3 距断裂距离场
fig, ax = mk.canvas(7.2)
dkm = np.clip(dist_fault_km, 0, 25)
cmap3 = ListedColormap(["#7a3b2e", "#c47a4f", "#e8c98a", "#b9cfb0", "#dfe7e2"])
bound = [0, 2, 5, 10, 20, 25]
norm = BoundaryNorm(bound, cmap3.N)
ax.imshow(dkm, cmap=cmap3, norm=norm, extent=[0, EXT_X, 0, EXT_Y], origin="upper")
ax.imshow(hs, cmap="gray", alpha=.22, extent=[0, EXT_X, 0, EXT_Y], origin="upper")
mk.ornament(ax)
cax = fig.add_axes([0.40, 0.108, 0.46, 0.014])
cb = fig.colorbar(plt.cm.ScalarMappable(norm=norm, cmap=cmap3), cax=cax, orientation="horizontal",
                  ticks=[1, 3.5, 7.5, 15, 22.5])
cb.set_ticklabels(["0–2", "2–5", "5–10", "10–20", ">20 km"])
cb.set_label("到最近断裂的水平距离（示意代理，km）", fontsize=6.8, color=INK)
cb.ax.tick_params(labelsize=6.2, colors=INK, length=2)
save(fig, "g3-duanlie-ju", maxw=1400)

# 分组距离统计
zone_stat = {}
for name, m in [("坝区", basin), ("缓坡", gentle), ("山地", mountain)]:
    v = dist_fault_km[m]
    zone_stat[name] = dict(p10=round(float(np.percentile(v, 10)), 2),
                           median=round(float(np.median(v)), 2),
                           p90=round(float(np.percentile(v, 90)), 2),
                           area_pct=round(float(100 * m.mean()), 1))
    print("g3", name, zone_stat[name])

fig, ax = plt.subplots(figsize=(7.0, 3.9), dpi=210)
groups = ["坝区", "缓坡", "山地"]
data = [dist_fault_km[m] for m in [basin, gentle, mountain]]
bp = ax.boxplot(data, vert=False, patch_artist=True, widths=.55, showfliers=False)
for patch, c in zip(bp["boxes"], ["#8fb8c9", "#d8c25c", "#b96f4a"]):
    patch.set_facecolor(c); patch.set_alpha=.8
ax.set_yticks([1, 2, 3]); ax.set_yticklabels(groups, fontsize=8.4, color=INK)
ax.set_xlabel("到最近断裂的水平距离 km", fontsize=8, color=INK)
ax.tick_params(colors=INK, labelsize=7)
ax.grid(axis="x", color="#eee8de", lw=.6)
for s in ["top", "right"]: ax.spines[s].set_visible(False)
ax.set_title("示意代理：三类地形距文献断裂线的距离分布（非实测断裂矢量）", fontsize=8.6, color=INK)
save(fig, "g3-duanlie-jv", maxw=1400)

# ---------------------------------------------------------------- g4 Gutenberg-Richter
def gr_fit(ev, label):
    mags = np.array([e["mag"] for e in ev])
    Mmax = mags.max()
    Mc = 3.4 if label == "m3" else 4.0
    ms = np.arange(Mc, Mmax + 0.01, 0.1)
    N = np.array([(mags >= m).sum() for m in ms])
    ok = N >= 3
    ms, N = ms[ok], N[ok]
    logN = np.log10(N)
    A = np.vstack([ms, np.ones_like(ms)]).T
    b, a = np.linalg.lstsq(A, logN, rcond=None)[0]
    span = (max(e["t"] for e in ev) - min(e["t"] for e in ev)) / 1000 / 86400 / 365.25
    print("g4", label, "n=", len(ev), "Mc=", Mc, "span=%.1f yr" % span,
          "b=%.3f a=%.3f" % (-b, a))
    return dict(mags=mags, ms=ms, N=N, logN=logN, b=-b, a=a, span=span, Mc=Mc, Mmax=Mmax)

G3 = gr_fit(M3, "m3")
G4 = gr_fit(M4, "m4")

fig, ax = plt.subplots(figsize=(7.0, 4.4), dpi=210)
for G, c, lab in [(G3, "#3f6f8c", "M≥3 目录 1971—2026"), (G4, "#b4573f", "M≥4 目录 1925—2026")]:
    ax.scatter(G["ms"], G["N"], color=c, s=26, zorder=3)
    xx = np.array([G["Mc"], G["Mmax"]])
    ax.plot(xx, 10 ** (G["a"] - G["b"] * xx), color=c, lw=1.6,
            label="%s：b=%.3f，a=%.3f" % (lab, G["b"], G["a"]))
ax.set_yscale("log"); ax.set_xlabel("震级 M", fontsize=8, color=INK)
ax.set_ylabel("累积次数 N(M≥m)", fontsize=8, color=INK)
ax.tick_params(colors=INK, labelsize=7)
ax.grid(color="#eee8de", lw=.6, which="both")
for s in ["top", "right"]: ax.spines[s].set_visible(False)
ax.legend(fontsize=7, frameon=False, loc="lower left")
ax.set_title("Gutenberg–Richter 频次—震级关系（区域目录，非本地危险性评估）", fontsize=8.8, color=INK)
save(fig, "g4-gr", maxw=1400)

# 50 年超越概率（区域目录年发生率）
prob = {}
for m in [5.0, 6.0, 6.5]:
    lam = 10 ** (G3["a"] - G3["b"] * m) / G3["span"]
    p50 = 1 - math.exp(-lam * 50)
    prob[m] = dict(annual_rate=round(lam, 4), p50=round(p50, 3))
    print("g4 P50 M%.1f" % m, prob[m])

# ---------------------------------------------------------------- g5 衰减关系
def pga_gb18306(M, R):
    """GB18306-2015 青藏区长轴 α_E（gal），M≤6.5 / >6.5 分段"""
    if M <= 6.5:
        A, B = 2.387, 0.645
    else:
        A, B = 3.807, 0.411
    C, D, E = -2.416, 2.647, 0.366
    return 10 ** (A + B * M + C * math.log10(R + D * math.exp(E * M)))

def pga_cui2006(M, R):
    """崔建文等(2006) 川滇昭通分区水平向 PGA（gal）"""
    return 10 ** (2.5263 + 0.2021 * M - (1.7466 - 0.0524 * M) * math.log10(R + 7))

def intensity_gb18306(M, R):
    """GB18306-2015 青藏区地震烈度长轴 I"""
    return 6.458 + 1.2746 * M - 4.4709 * math.log10(R + 25)

events = [
    ("1925 大理 M7.0（USGS 6.8）", 7.0, 100.373, 25.756, "文献/USGS"),
    ("1652 弥渡 M7.0", 7.0, 100.60, 25.20, "文献"),
    ("1623 弥渡宾川间 M6.3", 6.3, 100.40, 25.50, "文献"),
    ("1803 宾川南（史载 6¼，模型 M6.3）", 6.3, 100.50, 25.70, "文献"),
    ("2001 期纳南 M6.0", 6.0, 100.60, 26.20, "文献"),
    ("1515 永胜（史载 7¾，模型 M7.4）", 7.4, 100.70, 26.70, "文献"),
]
est_rows = []
for nm, M, lo, la, src in events:
    R = hav(TOWN[0], TOWN[1], lo, la)
    g1v = pga_gb18306(M, R) / 981.0
    g2v = pga_cui2006(M, R) / 981.0
    I = intensity_gb18306(M, R)
    est_rows.append(dict(name=nm, M=M, R_km=round(R, 1), pga_gb18306_g=round(g1v, 3),
                         pga_cui2006_g=round(g2v, 3), intensity=round(I, 1), src=src))
    print("g5", nm, "R=%.1f km" % R, "PGA1=%.3g g PGA2=%.3g g 烈度=%.1f" % (g1v, g2v, I))

fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(9.4, 4.0), dpi=200)
Rr = np.linspace(1, 150, 120)
for M, c in [(5, "#c9d9e8"), (6, "#5d93ad"), (7, "#1d4a63")]:
    ax1.plot(Rr, [pga_gb18306(M, r) / 981 for r in Rr], color=c, lw=1.6, label="M%.0f GB18306 青藏长轴" % M)
    ax1.plot(Rr, [pga_cui2006(M, r) / 981 for r in Rr], color=c, lw=1.1, ls="--")
for row in est_rows:
    ax1.scatter([row["R_km"]], [row["pga_gb18306_g"]], s=30, color="#b4573f", zorder=5)
ax1.set_yscale("log"); ax1.set_xlabel("震中距 km", fontsize=8, color=INK)
ax1.set_ylabel("估计峰值加速度 g（基岩代理）", fontsize=8, color=INK)
ax1.set_title("PGA 衰减（实线 GB18306，虚线 崔建文2006）", fontsize=8.2, color=INK)
ax1.tick_params(colors=INK, labelsize=6.8); ax1.grid(color="#eee8de", lw=.6)
for s in ["top", "right"]: ax1.spines[s].set_visible(False)
ax1.legend(fontsize=6.2, frameon=False, loc="upper right")
for M, c in [(5, "#c9d9e8"), (6, "#5d93ad"), (7, "#1d4a63")]:
    ax2.plot(Rr, [intensity_gb18306(M, r) for r in Rr], color=c, lw=1.6, label="M%.0f" % M)
for row in est_rows:
    ax2.scatter([row["R_km"]], [row["intensity"]], s=30, color="#b4573f", zorder=5)
ax2.set_xlabel("震中距 km", fontsize=8, color=INK); ax2.set_ylabel("估计烈度（度）", fontsize=8, color=INK)
ax2.set_title("烈度衰减（GB18306 青藏区长轴）", fontsize=8.2, color=INK)
ax2.tick_params(colors=INK, labelsize=6.8); ax2.grid(color="#eee8de", lw=.6)
for s in ["top", "right"]: ax2.spines[s].set_visible(False)
ax2.legend(fontsize=6.8, frameon=False, loc="upper right")
save(fig, "g5-shuaijian", maxw=1600)

# ---------------------------------------------------------------- g6 场地放大代理
slope_n = np.clip(SLOPE / 77.12, 0, 1)
rel_n = np.clip(RELIEF / 170.34, 0, 1)
curv_n = np.clip((CURV - CURV.min()) / (CURV.max() - CURV.min()), 0, 1)
chan = CURV < np.percentile(CURV, 15)
dchan = ndimage.distance_transform_edt(~chan, sampling=(SY, SX))
dchan_n = np.clip(dchan / dchan.max(), 0, 1)
AMP = 0.35 * (1 - slope_n) + 0.25 * (1 - rel_n) + 0.20 * (1 - curv_n) + 0.20 * (1 - dchan_n)

amp_stat = {}
for name, m in [("坝区", basin), ("缓坡", gentle), ("山地", mountain)]:
    v = AMP[m]
    amp_stat[name] = dict(median=round(float(np.median(v)), 3),
                          p10=round(float(np.percentile(v, 10)), 3),
                          p90=round(float(np.percentile(v, 90)), 3))
    print("g6", name, amp_stat[name])

fig, ax = mk.canvas(7.2)
ax.set_position([0, .11, 1, .89])
cmap6 = LinearSegmentedColormap.from_list("amp", ["#3f6f8c", "#8fb8c9", "#e8e0c2", "#d99a4e", "#b4573f"])
amp_image = ax.imshow(AMP, cmap=cmap6, vmin=float(np.percentile(AMP, 5)), vmax=float(np.percentile(AMP, 95)),
                      extent=[0, EXT_X, 0, EXT_Y], origin="upper")
ax.imshow(hs, cmap="gray", alpha=.2, extent=[0, EXT_X, 0, EXT_Y], origin="upper")
mk.ornament(ax)
cax = fig.add_axes([0.20, 0.082, 0.60, 0.018])
cb = fig.colorbar(amp_image, cax=cax, orientation="horizontal", extend="both")
cb.set_label("场地放大代理指数（色阶按 5—95 分位拉伸）", fontsize=6.8, color=INK)
cb.ax.tick_params(labelsize=6.2, colors=INK, length=2)
save(fig, "g6-changdi", maxw=1100, quality=60)

# ---------------------------------------------------------------- g7 崩滑易发
rough_n = np.clip(ROUGH / 47.04, 0, 1)
SCORE = 0.45 * slope_n + 0.25 * rel_n + 0.20 * curv_n + 0.10 * rough_n
q = np.quantile(SCORE, [0.2, 0.4, 0.6, 0.8])
# 编码 0—4 用于原生图面，block_mode 写入第七册的 1—5 档缓存。
cls = np.digitize(SCORE, q)
cls_name = ["低易发", "较低易发", "中易发", "较高易发", "高易发"]
cls_col = ["#7fa88a", "#b9cf9a", "#e8d98a", "#e8a86a", "#b4573f"]
slide_pct = [round(float(100 * (cls == i).mean()), 1) for i in range(5)]
print("g7", list(zip(cls_name, slide_pct)))

fig, ax = mk.canvas(7.2)
ax.imshow(ListedColormap(cls_col)(cls), extent=[0, EXT_X, 0, EXT_Y], origin="upper")
ax.imshow(hs, cmap="gray", alpha=.18, extent=[0, EXT_X, 0, EXT_Y], origin="upper")
mk.ornament(ax)
leg = [Patch(fc=cls_col[i], label="%s %.1f%%" % (cls_name[i], slide_pct[i])) for i in range(5)]
ax.legend(handles=leg, loc="lower right", fontsize=6.6, frameon=True, facecolor="white",
          framealpha=.85, edgecolor="#e0d9cf")
save(fig, "g7-benghua", maxw=1100, quality=66)

# 高易发位置：较高/高 且近沟
high = cls >= 3
high_near = high & (dchan < 1500)
ys, xs = np.where(high_near)
if len(xs):
    hi_lon = META["lon0"] + xs.mean() / (META["nx"] - 1) * (META["lon1"] - META["lon0"])
    hi_lat = META["lat1"] - ys.mean() / (META["ny"] - 1) * (META["lat1"] - META["lat0"])
    print("g7 high-risk centroid", round(float(hi_lon), 4), round(float(hi_lat), 4),
          "n px", int(high_near.sum()))

# ---------------------------------------------------------------- 40 m 网格落盘（供第七部）
# 原生 8.6 m，按 5×5 块平均降采样到 40 m（与 z40 同口径，行 0 在北）
f40 = 5
ny2 = DEM.shape[0] // f40 * f40
nx2 = DEM.shape[1] // f40 * f40

def block_mean(a):
    return a[:ny2, :nx2].reshape(ny2 // f40, f40, nx2 // f40, f40).mean(axis=(1, 3)).astype(np.float32)

def block_mode(a):
    out = np.zeros((ny2 // f40, nx2 // f40), dtype=np.uint8)
    sub = a[:ny2, :nx2].reshape(ny2 // f40, f40, nx2 // f40, f40)
    for i in range(sub.shape[0]):
        for j in range(sub.shape[2]):
            vals, counts = np.unique(sub[i, :, j, :], return_counts=True)
            out[i, j] = vals[counts.argmax()] + 1
    return out

np.save(os.path.join(V6, "amp40.npy"), block_mean(AMP))
np.save(os.path.join(V6, "dist_fault40.npy"), block_mean(dist_fault_km).astype(np.float32))
np.save(os.path.join(V6, "slide40.npy"), block_mode(cls))
print("40m grids saved:", AMP.shape, "->", (ny2 // f40, nx2 // f40))

# ---------------------------------------------------------------- spots.json
SPOTS = [
    ("P1", "集镇中心", 100.5164, 25.6898),
    ("P2", "坝区低洼田（干海子）", 100.4926, 25.6764),
    ("P3", "缓坡台地", 100.4700, 25.6600),
    ("P4", "半山（乌龙坝村）", 100.4401, 25.6450),
    ("P5", "沟底（大箐）", 100.4564, 25.6303),
]
# 1925 事件震中
E1925 = (6.85, 100.373, 25.756)
spots = []
for sid, nm, lon, lat in SPOTS:
    r, c = lonlat2rc(lon, lat)
    r, c = int(round(r)), int(round(c))
    r = min(max(r, 0), DEM.shape[0] - 1); c = min(max(c, 0), DEM.shape[1] - 1)
    # 最近断裂
    dk = dist_fault_km[r, c]
    nf = min(FAULTS, key=lambda f: min(seg_dist(lon, lat, f["poly"][i], f["poly"][i + 1])
                                       for i in range(len(f["poly"]) - 1)))
    R1925 = hav(lon, lat, E1925[1], E1925[2])
    spots.append(dict(
        id=sid, name=nm, lon=lon, lat=lat,
        elev_m=round(float(DEM[r, c]), 1),
        slope_deg=round(float(SLOPE[r, c]), 1),
        dist_fault_km=round(float(dk), 2),
        nearest_fault=nf["name"],
        amp_factor=round(float(AMP[r, c]), 3),
        slide_class=cls_name[cls[r, c]],
        mmi_est_1925=round(intensity_gb18306(E1925[0], R1925), 1),
    ))
    print("spot", sid, spots[-1])

out = dict(vol="6", spots=spots,
           note="amp_factor 为场地放大代理指数（权重见口径表）；mmi_est_1925 为 GB18306 青藏区烈度式估算值，非实测")
json.dump(out, open(os.path.join(V6, "spots.json"), "w", encoding="utf-8"),
          ensure_ascii=False, indent=2)

# M≥6 半径目录条数（备查）
m6 = json.load(open(os.path.join(V6, "m6_radius25.geojson"), encoding="utf-8"))
n_m6_radius = len(m6["features"])

# ---------------------------------------------------------------- 汇总 stats
stats = dict(
    town=dict(lon=TOWN[0], lat=TOWN[1], elev=1535),
    catalog=dict(m4_n=len(M4), m3_n=len(M3), n_m6_radius25=n_m6_radius,
                 m4_span="1925-03-16 → 2026-11-02", m3_span="1971-02-05 → 2026-11-02",
                 m4_max=round(max(e["mag"] for e in M4), 2),
                 nearest_km=round(d_near, 1), nearest_event=near["place"],
                 n20=n20, n50=n50, n100=n100),
    official=dict(seismic_intensity="8 度", pga="0.20g", group="第三组",
                  basin_km2=577, quaternary_max_thick_m=1000,
                  basin_note="宾川断陷盆地约 577 km²，沉积中心在州城一带，第四系最厚约 1000 m"),
    faults=[dict(key=f["key"], name=f["name"], trend=f["trend"], kind=f["kind"],
                 d_town_km=round(f["d_town"], 1), tier=f["tier"], src=f["src"]) for f in FAULTS],
    g3=zone_stat, g4=dict(b=round(G3["b"], 3), a=round(G3["a"], 3),
                          b_m4=round(G4["b"], 3), a_m4=round(G4["a"], 3),
                          span_yr=round(G3["span"], 1), prob50=prob),
    g5=est_rows, g6=amp_stat, g7=dict(classes=cls_name, pct=slide_pct),
)
json.dump(stats, open(os.path.join(V6, "stats6.json"), "w", encoding="utf-8"),
          ensure_ascii=False, indent=2)
print("done stats6 + spots.json")
