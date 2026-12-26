# -*- coding: utf-8 -*-
"""第二部《天气与气候》图面：9 张"""
import json, os
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LightSource, LinearSegmentedColormap, BoundaryNorm
from matplotlib.patches import Rectangle, Patch
import mapkit as mk
from mapkit import DEM, SX, SY, EXT_X, EXT_Y, LAND, OUT, save, hillshade, ornament, canvas

G = mk.G
C = json.load(open(os.path.join(G, "climate.json"), encoding="utf-8"))
PL = json.load(open(os.path.join(G, "precip_lapse.json"), encoding="utf-8"))
D = json.load(open(os.path.join(G, "climate_daily.json"), encoding="utf-8"))["daily"]
date = np.array([np.datetime64(s) for s in D["time"]])
yr = np.array([int(s[:4]) for s in D["time"]]); mo = np.array([int(s[5:7]) for s in D["time"]])
tmax = np.array(D["temperature_2m_max"], float) + C["lapse_correction"]
tmin = np.array(D["temperature_2m_min"], float) + C["lapse_correction"]
tmean = np.array(D["temperature_2m_mean"], float) + C["lapse_correction"]
pr = np.array(D["precipitation_sum"], float); et0 = np.array(D["et0_fao_evapotranspiration"], float)
INK = "#3a2e24"; MUT = "#8a7a68"

# ---------- 2-1 年均温空间分布 ----------
T0, Z0 = C["tmean_all"], C["valley_elev"]
T = T0 - 0.0065 * (DEM - Z0)
T = np.clip(T, -5, 25)
fig, ax = canvas(7.2)
cmap = LinearSegmentedColormap.from_list("t", ["#4a7f96", "#7fa8b4", "#b9cfb0", "#e4dda4", "#e3b579", "#c47a4f", "#9d4f33"])
ax.imshow(T, cmap=cmap, vmin=8.4, vmax=19.0, extent=[0, EXT_X, 0, EXT_Y])
hs = hillshade(DEM, az=315, alt=38, ve=2.2)
ax.imshow(hs, cmap="gray", alpha=0.34, extent=[0, EXT_X, 0, EXT_Y])
ornament(ax)
cax = fig.add_axes([0.46, 0.108, 0.40, 0.014])
cb = fig.colorbar(plt.cm.ScalarMappable(norm=plt.Normalize(8.4, 19.0), cmap=cmap), cax=cax, orientation="horizontal")
cb.set_label("年均气温 ℃（谷底 18.6 ℃，按 6.5 ℃/km 递减）", fontsize=6.8, color=INK)
cb.ax.tick_params(labelsize=6.2, colors=INK, length=2)
cb.outline.set_linewidth(.4)
save(fig, "c1-wendu")

# ---------- 2-2 月气候（Walter-Lieth）----------
mon = C["monthly"]; ms = [str(i) for i in range(1, 13)]
tp = [mon[m]["tmean"] for m in ms]; pp = [mon[m]["pr"] for m in ms]
fig = plt.figure(figsize=(7.2, 4.1), dpi=210); ax = fig.add_axes([0.085, 0.13, 0.80, 0.80])
x = np.arange(1, 13)
dry = [p < 2 * t for p, t in zip(pp, tp)]
for i, p in enumerate(pp):
    ax.bar(x[i], p, width=.66, color="#8fb8c9" if not dry[i] else "#e6b98a", edgecolor="#6b7f88", lw=.5, zorder=2)
ax.set_ylim(0, 260); ax.set_ylabel("月降水量 mm", fontsize=8.5, color=INK); ax.set_xlabel("月份", fontsize=8.5, color=INK)
ax.set_xticks(x); ax.set_xticklabels([f"{i}月" for i in x], fontsize=7.6, color=INK)
ax.set_yticks(range(0, 261, 40)); ax.tick_params(colors=INK, labelsize=7)
ax2 = ax.twinx(); ax2.plot(x, tp, color="#b4573f", lw=2.0, marker="o", ms=3.6, zorder=3)
ax2.set_ylim(-2, 30); ax2.set_ylabel("月均气温 ℃", fontsize=8.5, color="#b4573f")
ax2.tick_params(colors="#b4573f", labelsize=7)
# 干旱期着色
run = []
for i in range(12):
    if dry[i]: run.append(i)
    else:
        if run: ax.axvspan(x[run[0]] - .5, x[run[-1]] + .5, color="#f3d9b4", alpha=.55, zorder=1); run = []
if run: ax.axvspan(x[run[0]] - .5, x[run[-1]] + .5, color="#f3d9b4", alpha=.55, zorder=1)
for i in range(1, 12):
    ax.axvline(x[i] - .5, color="#e4ded4", lw=.5, zorder=0)
for s in ["top"]: ax.spines[s].set_visible(False); ax2.spines[s].set_visible(False)
for s in ["left", "right", "bottom"]:
    ax.spines[s].set_color("#d8d0c5"); ax2.spines[s].set_color("#d8d0c5")
ax.legend(handles=[Patch(fc="#8fb8c9", ec="#6b7f88", label="湿润月（降水 > 2×气温）"),
                   Patch(fc="#e6b98a", ec="#6b7f88", label="干旱月（降水 < 2×气温）")],
          fontsize=7, loc="upper left", frameon=False, ncol=2, bbox_to_anchor=(0.0, 1.12))
ax.set_title("宾居集镇 1996—2025 年月气候：降水柱 + 气温线（Walter-Lieth 判据）", fontsize=9, color=INK, pad=26)
save(fig, "c2-yue-qihou", maxw=1500)

# ---------- 2-3 风玫瑰 ----------
rose = C["wind_rose"]; bins = C["wind_bins"]
cols = ["#cfe0d4", "#9fc4ab", "#6ba57f", "#3f7d5c", "#204a38"]
fig = plt.figure(figsize=(5.4, 5.4), dpi=210); ax = plt.subplot(111, projection="polar")
ax.set_theta_zero_location("N"); ax.set_theta_direction(-1)
ang = np.deg2rad(np.arange(16) * 22.5); wid = np.deg2rad(22.5) * .92
bottom = np.zeros(16)
for b in range(5):
    v = np.array(rose["all"][b])
    lab = f"{bins[b]}–{bins[b+1] if bins[b+1]<100 else '∞'} km/h"
    ax.bar(ang, v, width=wid, bottom=bottom, color=cols[b], edgecolor="white", lw=.4, label=lab, zorder=3)
    bottom += v
ax.set_yticklabels([]); ax.set_rlabel_position(112)
ax.set_xticks(np.deg2rad(np.arange(0, 360, 45)))
ax.set_xticklabels(["北", "东北", "东", "东南", "南", "西南", "西", "西北"], fontsize=8.5, color=INK)
ax.tick_params(colors=INK)
ax.grid(color="#e0d9cf", lw=.6); ax.spines["polar"].set_color("#e0d9cf")
ax.legend(loc="lower center", bbox_to_anchor=(0.5, -0.24), ncol=3, fontsize=6.6, frameon=False)
ax.set_title("全年风向频率（2023—2025 逐时，静风 %.1f%%）" % C["calm_pct"], fontsize=9, color=INK, pad=16)
save(fig, "c3-fengmeigui", maxw=1000)

# ---------- 2-4 四季风玫瑰 ----------
fig, axes = plt.subplots(2, 2, figsize=(6.4, 6.4), dpi=200, subplot_kw=dict(projection="polar"))
for ax, (k, name) in zip(axes.ravel(), [("DJF", "冬（12–2 月）"), ("MAM", "春（3–5 月）"),
                                        ("JJA", "夏（6–8 月）"), ("SON", "秋（9–11 月）")]):
    ax.set_theta_zero_location("N"); ax.set_theta_direction(-1)
    b0 = np.zeros(16)
    for b in range(5):
        v = np.array(rose[k][b]); ax.bar(ang, v, width=wid, bottom=b0, color=cols[b], edgecolor="white", lw=.3, zorder=3); b0 += v
    ax.set_yticklabels([]); ax.set_xticks(np.deg2rad(np.arange(0, 360, 90)))
    ax.set_xticklabels(["北", "东", "南", "西"], fontsize=7.4, color=INK)
    ax.grid(color="#e6e0d6", lw=.5); ax.spines["polar"].set_color("#e6e0d6")
    ax.set_title(name, fontsize=8.6, color=INK, pad=6)
    ax.tick_params(colors=INK)
fig.suptitle("四个季节的风向：干季与雨季不是同一阵风", fontsize=9.4, color=INK, y=0.97)
save(fig, "c4-siji-feng", maxw=1100)

# ---------- 2-5 降水的地形梯度 ----------
pts = PL["points"]; z = np.array([p["z"] for p in pts]); pv = np.array([p["pr"] for p in pts])
fig = plt.figure(figsize=(6.6, 4.0), dpi=210); ax = fig.add_axes([0.10, 0.14, 0.66, 0.76])
zz = np.linspace(z.min() - 60, z.max() + 60, 50)
ax.plot(zz, PL["intercept"] + PL["slope_per_100m"] / 100 * zz, color="#b4573f", lw=1.6, zorder=2,
        label="线性拟合：每升高 100 m 多 %.0f mm（R²=%.2f）" % (PL["slope_per_100m"], PL["r2"]))
ax.scatter(z, pv, s=34, color="#3f7d5c", zorder=3, edgecolor="white", lw=.8, label="Open-Meteo 格点（2001—2020 年均）")
for p in pts:
    if abs(p["z"] - 1517) < 5:
        ax.annotate("谷底格点 1517 m\n887 mm", (p["z"], p["pr"]), textcoords="offset points", xytext=(10, -22),
                    fontsize=7, color=INK)
ax.axvline(1535, color="#8a7a68", ls=":", lw=.9); ax.text(1545, ax.get_ylim()[0] + 8, "集镇 1535 m", fontsize=7, color=MUT)
ax.set_xlabel("格点高程 m", fontsize=8, color=INK); ax.set_ylabel("年降水量 mm", fontsize=8, color=INK)
ax.tick_params(colors=INK, labelsize=7); ax.grid(color="#eee8de", lw=.6)
for s in ["top", "right"]: ax.spines[s].set_visible(False)
ax.legend(fontsize=7, frameon=False, loc="lower right")
ax.set_title("雨是跟着山来的：降水随高度递增", fontsize=9, color=INK)
save(fig, "c5-jiangshui-tidu", maxw=1200)

# ---------- 2-6 年降水年际 ----------
ys = [r["y"] for r in C["yearly"]]; pv2 = np.array([r["pr"] for r in C["yearly"]])
fig = plt.figure(figsize=(7.2, 3.9), dpi=210); ax = fig.add_axes([0.085, 0.15, 0.89, 0.73])
cl = ["#8fb8c9" if v >= C["pr_mean"] else "#d8c7ae" for v in pv2]
ax.bar(ys, pv2, color=cl, edgecolor="#6b7f88", lw=.4, width=.72, zorder=2)
ax.axhline(C["pr_mean"], color="#b4573f", lw=1.2, ls="--", zorder=3)
ax.text(ys[0], C["pr_mean"] + 18, "30 年均值 %.0f mm" % C["pr_mean"], fontsize=7.2, color="#b4573f")
k5 = np.convolve(pv2, np.ones(5) / 5, mode="valid")
ax.plot(ys[2:-2], k5, color="#3f7d5c", lw=1.8, zorder=4, label="5 年滑动平均")
A = np.vstack([np.array(ys), np.ones(len(ys))]).T
sl, it = np.linalg.lstsq(A, pv2, rcond=None)[0]
ax.plot(ys, it + sl * np.array(ys), color="#7a5c3f", lw=1.2, ls=":", zorder=4,
        label="趋势 +%.0f mm/10 年" % C["pr_trend_per_decade"])
ax.set_ylabel("年降水量 mm", fontsize=8, color=INK); ax.tick_params(colors=INK, labelsize=7)
ax.set_ylim(0, max(pv2) * 1.16); ax.grid(axis="y", color="#eee8de", lw=.6)
for s in ["top", "right"]: ax.spines[s].set_visible(False)
ax.legend(fontsize=7, frameon=False, loc="upper left", ncol=2)
ax.set_title("30 年降水：没有一年是「平均年」（CV %.0f%%）" % (C["pr_cv"] * 100), fontsize=9, color=INK)
save(fig, "c6-nianjiangshui", maxw=1500)

# ---------- 2-7 30 年日历热图 ----------
mat_p = np.full((30, 366), np.nan); mat_t = np.full((30, 366), np.nan)
y0 = 1996
for i, d in enumerate(date):
    r = int(str(d)[:4]) - y0
    doy = (d - np.datetime64(f"{str(d)[:4]}-01-01")).astype(int)
    if 0 <= r < 30: mat_p[r, doy] = pr[i]; mat_t[r, doy] = tmean[i]
for r in range(30):
    mat_p[r][np.isnan(mat_p[r])] = 0.0
    for j in range(1, 366):
        if np.isnan(mat_t[r, j]): mat_t[r, j] = mat_t[r, j - 1]
    mat_t[r][np.isnan(mat_t[r])] = mat_t[r, 0]
fig = plt.figure(figsize=(9.6, 4.6), dpi=200)
ax = fig.add_axes([0.075, 0.60, 0.90, 0.31])
pm = np.log10(mat_p + 1)
cm = LinearSegmentedColormap.from_list("p", ["#faf8f4", "#d9e6e8", "#8fb8c9", "#3f7d9c", "#1d4a63"])
ax.imshow(pm, aspect="auto", cmap=cm, vmin=0, vmax=1.95, interpolation="nearest")
ax.set_yticks(range(0, 30, 3)); ax.set_yticklabels([str(y0 + i) for i in range(0, 30, 3)], fontsize=6.4, color=INK)
ax.set_xticks([0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334])
ax.set_xticklabels(["1月", "2月", "3月", "4月", "5月", "6月", "7月", "8月", "9月", "10月", "11月", "12月"], fontsize=6.6, color=INK)
ax.set_title("逐日降水（30 年 × 366 天，色标为 mm 的对数：浅=干，深=雨）", fontsize=8.4, color=INK, pad=6)
ax.tick_params(length=0)
ax2 = fig.add_axes([0.075, 0.13, 0.90, 0.31])
cm2 = LinearSegmentedColormap.from_list("t", ["#2f5d7c", "#5d90a8", "#cfd9b8", "#e8c98a", "#c1743f", "#8f3f2c"])
ax2.imshow(mat_t, aspect="auto", cmap=cm2, vmin=0, vmax=26, interpolation="nearest")
ax2.set_yticks(range(0, 30, 3)); ax2.set_yticklabels([str(y0 + i) for i in range(0, 30, 3)], fontsize=6.4, color=INK)
ax2.set_xticks([0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334])
ax2.set_xticklabels(["1月", "2月", "3月", "4月", "5月", "6月", "7月", "8月", "9月", "10月", "11月", "12月"], fontsize=6.6, color=INK)
ax2.set_title("逐日平均气温（℃）：最热的 6—8 月正是雨最多的 6—8 月，雨热同季", fontsize=8.4, color=INK, pad=6)
ax2.tick_params(length=0)
save(fig, "c7-30nian-rili", maxw=1500)

# ---------- 2-8 低温与霜：两种口径 ----------
yrs30 = sorted(set(yr.tolist()))
tmin_y = np.array([tmin[yr == y].min() for y in yrs30])
fig = plt.figure(figsize=(7.2, 4.2), dpi=210)
ax = fig.add_axes([0.085, 0.16, 0.40, 0.70])
ax.plot(yrs30, tmin_y, color="#3f6b8c", lw=1.4, marker="o", ms=2.6, zorder=3)
for th, c_ in [(0, "#b4573f"), (2, "#d08a5a"), (4, "#c9b48c")]:
    ax.axhline(th, color=c_, lw=.9, ls="--")
    ax.text(yrs30[0], th + .25, f"{th} ℃", fontsize=6.6, color=c_)
ax.set_ylabel("当年最低气温 ℃", fontsize=8, color=INK); ax.tick_params(colors=INK, labelsize=6.8)
ax.grid(color="#eee8de", lw=.6)
for s in ["top", "right"]: ax.spines[s].set_visible(False)
ax.set_title("逐年最低气温（谷底 1535 m）", fontsize=8.6, color=INK)
i_min = int(np.argmin(tmin_y))
ax.annotate("%d 年 %.1f ℃" % (yrs30[i_min], tmin_y[i_min]), (yrs30[i_min], tmin_y[i_min]),
            textcoords="offset points", xytext=(-6, 28), fontsize=6.6, color=INK,
            arrowprops=dict(arrowstyle="-", color=MUT, lw=.6))

ax2 = fig.add_axes([0.575, 0.16, 0.40, 0.70])
edges = [1535, 1700, 1900, 2200, 2500, 2800, 3100]
n0 = [int(((tmin - 0.0065 * (z - 1535)) <= 0).sum() / 30) for z in edges[:-1]]
n2 = [int(((tmin - 0.0065 * (z - 1535)) <= 2).sum() / 30) for z in edges[:-1]]
yy_ = np.arange(len(n0))
ax2.barh(yy_ + .19, n0, height=.36, color="#8fa8bd", label="≤0 ℃ 日/年")
ax2.barh(yy_ - .19, n2, height=.36, color="#c9a37a", label="≤2 ℃ 日/年")
ax2.set_yticks(yy_); ax2.set_yticklabels([f"{edges[i]}–{edges[i+1]}" for i in range(len(n0))], fontsize=6.6, color=INK)
ax2.invert_yaxis(); ax2.set_xlabel("年平均日数（按递减率换算）", fontsize=7.6, color=INK)
ax2.tick_params(colors=INK, labelsize=6.8); ax2.grid(axis="x", color="#eee8de", lw=.6)
for s in ["top", "right"]: ax2.spines[s].set_visible(False)
ax2.legend(fontsize=6.6, frameon=False, loc="upper right")
ax2.set_title("往上走 100 m，霜就多几天", fontsize=8.6, color=INK)
save(fig, "c8-dishuang", maxw=1500)

# ---------- 2-9 月水分盈亏 ----------
mpr = np.array([mon[str(m)]["pr"] for m in range(1, 13)])
met = np.array([mon[str(m)]["et0"] for m in range(1, 13)])
fig = plt.figure(figsize=(7.2, 3.8), dpi=210); ax = fig.add_axes([0.085, 0.15, 0.89, 0.72])
ax.bar(x - .19, mpr, width=.38, color="#8fb8c9", edgecolor="#6b7f88", lw=.4, label="降水")
ax.bar(x + .19, met, width=.38, color="#e0b98f", edgecolor="#a8845f", lw=.4, label="参考蒸散 ET0")
ax.plot(x, mpr - met, color="#b4573f", lw=1.8, marker="o", ms=3.4, label="盈亏（降水−蒸散）")
ax.axhline(0, color="#b8b0a4", lw=.8)
ax.set_xticks(x); ax.set_xticklabels([f"{i}月" for i in x], fontsize=7.4, color=INK)
ax.set_ylabel("水层厚度 mm", fontsize=8, color=INK); ax.tick_params(colors=INK, labelsize=7)
ax.grid(axis="y", color="#eee8de", lw=.6)
for s in ["top", "right"]: ax.spines[s].set_visible(False)
ax.legend(fontsize=7, frameon=False, ncol=3, loc="upper left")
ax.set_title("水账：11 月到次年 4 月，降水补不上蒸散", fontsize=9, color=INK)
save(fig, "c9-shuizhang", maxw=1500)

# ---------- 2-10 农业气候带 ----------
Z = DEM.copy()
band = np.digitize(Z, [1630, 1900, 2200, 2500, 2800])
cols_b = ["#5f9e78", "#94b566", "#d8c25c", "#d99a4e", "#b96f4a", "#7d5245"]
labs = ["<1630 m 坝区 18–19 ℃", "1630–1900 m 缓坡 17–18 ℃", "1900–2200 m 半山 15–17 ℃",
        "2200–2500 m 中山 13–15 ℃", "2500–2800 m 高山 11–13 ℃", ">2800 m 山顶 <11 ℃"]
fig, ax = canvas(7.2)
ax.imshow(hillshade(DEM, az=315, alt=45, ve=2.6), cmap="gray", extent=[0, EXT_X, 0, EXT_Y], alpha=0.9)
from matplotlib.colors import ListedColormap
cmapb = ListedColormap(cols_b)
im = ax.imshow(np.ma.masked_where(Z > 3100, band), cmap=cmapb, vmin=-.5, vmax=5.5, alpha=.86, extent=[0, EXT_X, 0, EXT_Y])
ornament(ax)
hs_ = [Patch(fc=cols_b[i], ec="none", alpha=.75, label=labs[i]) for i in range(6)]
ax.legend(handles=hs_, loc="lower right", fontsize=6.4, frameon=True, facecolor="white", framealpha=.82,
          edgecolor="#e0d9cf", borderpad=.6, labelspacing=.35)
save(fig, "c10-nongye-dai", maxw=1400)
print("done")
