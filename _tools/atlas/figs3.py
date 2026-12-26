# -*- coding: utf-8 -*-
"""第三部《水与流域》制图件：读取 vol3 计算件，输出 w1–w9 到 C:\\tmp\\geo\\figs。
坐标：lon 100.28–100.66 / lat 25.47–25.86，1107×1260，sx 34.47 m，sy 34.24 m，行 0 在北。"""
import os, json, math
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LightSource, BoundaryNorm, ListedColormap
from matplotlib.patches import Rectangle, FancyArrow
from scipy.ndimage import gaussian_filter, distance_transform_edt
import mapkit as mk

G = r"C:\tmp\geo"
V = os.path.join(G, "vol3")
S = json.load(open(os.path.join(V, "stats30.json"), encoding="utf-8"))
D = np.load(os.path.join(V, "watershed30.npz"))
dem = D["dem"].astype(float)
fill = D["fill"].astype(float)
acc = D["acc_area"].astype(float)
order = D["order"]
stream = D["stream"]
basin = D["basin"]
lab = D["lab"]
slope = D["slope"].astype(float)
stem_p = D["stem"]

meta = S["meta"]
LON0, LON1, LAT0, LAT1 = meta["lon0"], meta["lon1"], meta["lat0"], meta["lat1"]
ny, nx = dem.shape
SX, SY = meta["sx"], meta["sy"]
XK = nx * SX / 1000.0
YK = ny * SY / 1000.0
CELL_M = math.sqrt(SX * SY)

osm_w = json.load(open(os.path.join(G, "osm", "water_slim.json"), encoding="utf-8"))
osm_p = json.load(open(os.path.join(G, "osm", "places_slim.json"), encoding="utf-8"))


def fx(lon):
    return (lon - LON0) / (LON1 - LON0) * XK


def fy(lat):
    return (LAT1 - lat) / (LAT1 - LAT0) * YK


def new_map(w=7.4):
    fig = plt.figure(figsize=(w, w * YK / XK), dpi=210)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, XK)
    ax.set_ylim(YK, 0)
    ax.axis("off")
    return fig, ax


def shade(ax, cmap="gray", alpha=1.0):
    hs = LightSource(azdeg=315, altdeg=42).hillshade(dem, vert_exag=2.0, dx=SX, dy=SY)
    ax.imshow(hs, extent=[0, XK, 0, YK], origin="upper", cmap=cmap, alpha=alpha,
              vmin=0.25, vmax=1.0, zorder=1)


def draw_osm_rivers(ax, lw=0.7, color="#2f6f9f"):
    for e in osm_w:
        t = e.get("tags", {})
        if not e["name"] or t.get("waterway") not in ("river", "stream"):
            continue
        xs = [fx(p[0]) for p in e["pts"]]
        ys = [fy(p[1]) for p in e["pts"]]
        ax.plot(xs, ys, color=color, lw=lw, alpha=0.75, zorder=3)


def annot_pt(ax, lon, lat, txt, dx=0.0, dy=0.9, fs=8.0, color="#2b231d",
             ha="center", marker="o", s=14):
    ax.scatter([fx(lon)], [fy(lat)], s=s, color=color, marker=marker, zorder=7)
    ax.text(fx(lon) + dx, fy(lat) + dy, txt, fontsize=fs, color=color, zorder=7,
            ha=ha, va="bottom")


TOWNS = [
    (100.5164, 25.6898, "宾居镇", 0.0, 0.9, "center"),
    (100.5826, 25.7418, "州城镇", 1.1, 0.6, "left"),
    (100.4630, 25.7886, "大营镇", 0.0, 0.9, "center"),
    (100.4401, 25.6450, "乌龙坝村", -1.2, 0.4, "right"),
    (100.4564, 25.6303, "大箐", 0.0, -0.6, "center"),
]
# 已核实属宾居镇的水库；异水系（游蜂坝/小官村/品甸海/浑水海）不标为本镇水源
RES = [
    (100.4452, 25.6443, "乌龙坝水库", -1.0, -0.7, "right"),
    (100.5019, 25.6882, "人池湖水库（名待核）", 1.1, -0.9, "left"),
    (100.5330, 25.7092, "三家村（待核）", 1.0, 0.5, "left"),
]

def draw_towns(ax):
    for lon, lat, txt, dx, dy, ha in TOWNS:
        annot_pt(ax, lon, lat, txt, dx, dy, ha=ha)


LOC = S["loc"]  # 8.6 m 局部框 (lon0,lon1,lat0,lat1)


def loc_rect(ax):
    l0, l1, b0, b1 = LOC
    r = Rectangle((fx(l0), fy(b1)), fx(l1) - fx(l0), fy(b0) - fy(b1))
    r.set_facecolor("none")
    r.set_edgecolor("#8a5a3b")
    r.set_linewidth(1.1)
    r.set_linestyle("--")
    r.set_zorder(6)
    ax.add_patch(r)


# ---------- w1 流域边界 + 分级河网 + 出口 ----------
def w1():
    fig, ax = new_map()
    shade(ax)
    # 流域边界
    ax.contour(basin, levels=[0.5], extent=[0, XK, 0, YK], origin="upper",
               colors="#5b4632", linewidths=1.4, zorder=4)
    draw_osm_rivers(ax)
    # 河网按 Strahler 分级上色
    order_mask = order[stream]
    cmap = ListedColormap(["#cfe3ee", "#a9d2e6", "#7fbdd9", "#55a6c9", "#368fb8",
                           "#1f7aa6", "#15668f", "#0f5276", "#0a3f5c"])
    norm = BoundaryNorm(np.arange(0.5, 10.5, 1), cmap.N)
    ax.imshow(np.where(stream, order, np.nan), extent=[0, XK, 0, YK], origin="upper",
              cmap=cmap, norm=norm, zorder=5)
    # 干流加粗
    sr = stem_p // nx
    sc = stem_p % nx
    slon = LON0 + sc / (nx - 1) * (LON1 - LON0)
    slat = LAT1 - sr / (ny - 1) * (LAT1 - LAT0)
    ax.plot(fx(slon), fy(slat), color="#0a3f5c", lw=1.6, zorder=6)
    # 出口
    o = S["outlet"]
    ax.scatter([fx(o["lon"])], [fy(o["lat"])], s=64, marker="*", color="#b4573f", zorder=8)
    ax.text(fx(o["lon"]), fy(o["lat"]) + 1.1, "出口", fontsize=8.5, color="#b4573f",
            ha="center", zorder=8)
    loc_rect(ax)
    draw_towns(ax)
    # 水库点
    for lon, lat, txt, dx, dy, ha in RES:
        annot_pt(ax, lon, lat, txt, dx, dy, fs=6.6, color="#3f7d5c", ha=ha,
                 marker="s", s=20)
    # 河名
    ax.text(fx(100.40), fy(25.755), "宾居河", fontsize=7.6, color="#2f6f9f", zorder=7)
    ax.text(fx(100.44), fy(25.812), "大营河", fontsize=7.6, color="#2f6f9f", zorder=7)
    ax.text(fx(100.595), fy(25.710), "桑园河", fontsize=7.6, color="#2f6f9f", zorder=7)
    mk.ornament(ax, km=5.0)
    mk.save(fig, "w1-liuyu", quality=62, maxw=1000)


# ---------- w2 填洼深度 + 封闭洼地 ----------
def w2():
    fig, ax = new_map()
    shade(ax, alpha=0.55)
    f = np.where(basin & (fill > 0.3), fill, np.nan)
    im = ax.imshow(f, extent=[0, XK, 0, YK], origin="upper", cmap="YlOrBr",
                   vmin=0, vmax=25, zorder=4)
    cb = fig.colorbar(im, ax=ax, fraction=0.035, pad=0.02)
    cb.set_label("填洼深度 m", fontsize=8)
    for i, d in enumerate(S["depressions"], 1):
        ax.scatter([fx(d["lon"])], [fy(d["lat"])], s=46, color="#7a2e1d", zorder=7,
                   edgecolor="white", linewidth=0.7)
        ax.text(fx(d["lon"]), fy(d["lat"]), str(i), fontsize=7.5, color="white",
                ha="center", va="center", zorder=8)
    loc_rect(ax)
    draw_towns(ax)
    mk.ornament(ax, km=5.0)
    mk.save(fig, "w2-tianwa", quality=72, maxw=1200)


# ---------- w3 汇流累积 ----------
def w3():
    fig, ax = new_map()
    shade(ax)
    a = np.where(basin & (acc > 0.01), np.log10(acc), np.nan)
    im = ax.imshow(a, extent=[0, XK, 0, YK], origin="upper", cmap="Blues",
                   vmin=-2, vmax=2.5, zorder=4)
    ax.contour(basin, levels=[0.5], extent=[0, XK, 0, YK], origin="upper",
               colors="#5b4632", linewidths=1.0, zorder=5)
    cb = fig.colorbar(im, ax=ax, fraction=0.035, pad=0.02)
    cb.set_label("log10 汇流累积面积（km²）", fontsize=8)
    loc_rect(ax)
    draw_towns(ax)
    mk.ornament(ax, km=5.0)
    mk.save(fig, "w3-huiliu", quality=62, maxw=1000)


# ---------- w4 沟谷密度 ----------
def w4():
    # 河网长度密度（km/km²），窗口约 1 km 高斯平滑
    w = int(1000 / SX)
    dens = gaussian_filter(stream.astype(float), sigma=w / 3.0) * CELL_M / (SX * SY) * 1000.0
    dens = np.where(basin, dens, np.nan)
    fig, ax = new_map()
    shade(ax, alpha=0.5)
    edges = [0, 0.5, 1.0, 1.5, 2.0, 10]
    cmap = ListedColormap(["#eef3f0", "#cfe3d8", "#9ecbb6", "#6fae92", "#3f8567"])
    im = ax.imshow(dens, extent=[0, XK, 0, YK], origin="upper",
                   cmap=cmap, norm=BoundaryNorm(edges, cmap.N), zorder=4)
    cb = fig.colorbar(im, ax=ax, fraction=0.035, pad=0.02, ticks=edges[:-1])
    cb.set_label("沟谷密度 km/km²", fontsize=8)
    loc_rect(ax)
    draw_towns(ax)
    mk.ornament(ax, km=5.0)
    mk.save(fig, "w4-gougu-midu", quality=72, maxw=1200)


# ---------- w5 干流纵剖面 ----------
def w5():
    pr = np.array([p // nx for p in stem_p])
    pc = np.array([p % nx for p in stem_p])
    elev = dem[pr, pc]
    dist = [0.0]
    for i in range(1, len(stem_p)):
        dist.append(dist[-1] + math.hypot(abs(pr[i] - pr[i - 1]) * SY,
                                          abs(pc[i] - pc[i - 1]) * SX))
    dist = np.array(dist) / 1000.0
    l0, l1, b0, b1 = LOC
    in_box = np.array([l0 <= (LON0 + c / (nx - 1) * (LON1 - LON0)) <= l1 and
                       b0 <= (LAT1 - r / (ny - 1) * (LAT1 - LAT0)) <= b1
                       for r, c in zip(pr, pc)])
    fig, ax = plt.subplots(figsize=(7.6, 4.4), dpi=210)
    ax.plot(dist, elev, color="#0a3f5c", lw=2.0)
    # 坝区段（局部框内）
    if in_box.any():
        ib = np.where(in_box)[0]
        ax.plot(dist[ib], elev[ib], color="#b4573f", lw=3.2, zorder=5)
        d0, d1 = dist[ib[0]], dist[ib[-1]]
        e0, e1 = elev[ib[0]], elev[ib[-1]]
        ax.text((d0 + d1) / 2, min(e0, e1) - 55, "坝区段（局部框内）", fontsize=8.5,
                color="#b4573f", ha="center")
    st = S["stem"]
    # The legacy fields are percentages from the old local-frame calculation.
    # This figure prints the endpoint-recomputed watershed values used in the
    # HTML tables. Keep the unit explicitly per mille.
    ax.text(0.98, 0.95, f"干流 {st['len_km']} km　总落差 {st['drop_m']:.0f} m\n"
            "坝区段比降 14.5‰　山区段比降 39.0‰",
            transform=ax.transAxes, ha="right", va="top", fontsize=8.6,
            bbox=dict(fc="#fffdf9", ec="#e3dccf", lw=0.6))
    ax.set_xlabel("距出口距离（km，上游方向）", fontsize=9)
    ax.set_ylabel("高程 m", fontsize=9)
    ax.set_ylim(st["elev_min"] - 80, st["elev_max"] + 120)
    ax.grid(alpha=0.25)
    fig.tight_layout()
    mk.save(fig, "w5-zongpoumian")


# ---------- w6 面积-高程曲线 ----------
def w6():
    hy = S["hyps"]
    edges = np.array(hy["edges"])
    cum = np.array(hy["area_cum"])
    fig, ax = plt.subplots(figsize=(7.6, 4.4), dpi=210)
    ax.plot(cum, edges[:-1], color="#368fb8", lw=2.2)
    ax.fill_betweenx(edges[:-1], 0, cum, color="#368fb8", alpha=0.18)
    ax.axhline(hy["zmin"], color="#6d5c4a", lw=0.8, ls="--")
    ax.axhline(hy["zmax"], color="#6d5c4a", lw=0.8, ls="--")
    ax.text(0.02, 0.06, f"HI = {hy['HI']}（<0.4 偏 Davis 老年期侵蚀阶段）",
            transform=ax.transAxes, fontsize=9.5, color="#2b231d")
    ax.set_xlabel("相对面积（高于该高程的面积占比）", fontsize=9)
    ax.set_ylabel("高程 m", fontsize=9)
    ax.set_xlim(0, 1.02)
    ax.grid(alpha=0.25)
    fig.tight_layout()
    mk.save(fig, "w6-mianji-gaocheng")


# ---------- w7 子流域分区 ----------
def w7():
    subs = sorted(S["subbasins"], key=lambda s: -s["area_km2"])
    top = subs[:12]
    top_ids = {s["id"]: s["lab_id"] for s in top}
    fig, ax = new_map()
    shade(ax, alpha=0.5)
    # 子流域着色（按面积档）
    # 全部 ≥2 km² 子流域铺浅色底，前 12 名上彩色
    base = np.where(lab >= 0, 1.0, np.nan)
    ax.imshow(base, extent=[0, XK, 0, YK], origin="upper",
              cmap=ListedColormap(["#e8ddc8"]), alpha=0.75, zorder=3)
    cmap = plt.get_cmap("tab20")
    sub_img = np.full(dem.shape, np.nan, dtype=float)
    for i, s in enumerate(top):
        sub_img[lab == s["lab_id"]] = i
    cmap12 = ListedColormap([cmap(i % 20) for i in range(12)])
    cmap12.set_bad(alpha=0.0)
    ax.imshow(sub_img, extent=[0, XK, 0, YK], origin="upper",
              cmap=cmap12, norm=BoundaryNorm(np.arange(-0.5, 12.5, 1), 12), zorder=4)
    ax.contour(basin, levels=[0.5], extent=[0, XK, 0, YK], origin="upper",
               colors="#5b4632", linewidths=1.0, zorder=5)
    for i, s in enumerate(top, 1):
        ax.scatter([fx(s["out_lon"])], [fy(s["out_lat"])], s=40, color="#2b231d",
                   zorder=7, edgecolor="white", linewidth=0.7)
        ax.text(fx(s["out_lon"]), fy(s["out_lat"]), str(i), fontsize=7.5, color="white",
                ha="center", va="center", zorder=8)
    # 编号即图上 1–12，对应下表排序名次
    loc_rect(ax)
    draw_towns(ax)
    mk.ornament(ax, km=5.0)
    mk.save(fig, "w7-zi-liuyu", quality=72, maxw=1200)


# ---------- w8 高程带与坝区占比 ----------
def w8():
    bands = S["band_area_km2"]
    keys = ["<1700", "1700-2000", "2000-2400", ">2400"]
    vals = [bands[k] for k in keys]
    total = sum(vals)
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(7.6, 3.8), dpi=210,
                                   gridspec_kw={"width_ratios": [1.25, 1]})
    colors = ["#7fbdd9", "#9ecbb6", "#d9c08a", "#b4573f"]
    bars = ax1.bar(keys, vals, color=colors)
    for b, v in zip(bars, vals):
        ax1.text(b.get_x() + b.get_width() / 2, v + 2, f"{v:.1f}", ha="center", fontsize=8.5)
    ax1.set_ylabel("面积 km²", fontsize=9)
    ax1.set_title("流域高程带面积", fontsize=9.5)
    ax1.grid(axis="y", alpha=0.25)
    # 坝区谷底占比
    dam = S["dam_area_km2"]
    rest = total - dam
    ax2.bar(["坝区谷底\n(<1700 m)", "其余山地"], [dam, rest], color=["#7fbdd9", "#d9c08a"])
    ax2.text(0, dam + 2, f"{dam:.1f} km²\n{S['dam_share_pct']}%", ha="center", fontsize=8.5)
    ax2.text(1, rest + 2, f"{rest:.1f} km²\n{100 - S['dam_share_pct']}%", ha="center", fontsize=8.5)
    ax2.set_ylabel("面积 km²", fontsize=9)
    ax2.set_title("坝区谷底 vs 山地", fontsize=9.5)
    ax2.grid(axis="y", alpha=0.25)
    fig.tight_layout()
    mk.save(fig, "w8-gaocheng-dai")


# ---------- w9 暴雨水量账 + 年水账 ----------
def w9():
    A = S["basin_area_km2"] * 1e6  # m²
    P = 0.0848  # m（84.8 mm 场次暴雨）
    rs = [0.3, 0.5, 0.7]
    vols = [r * P * A / 1e4 for r in rs]  # 万 m³
    subs = sorted(S["subbasins"], key=lambda s: -s["area_km2"])[:10]
    sub_vol = [s["area_km2"] * 1e6 * 0.5 * P / 1e4 for s in subs]

    fig = plt.figure(figsize=(7.6, 5.2), dpi=210)
    ax1 = fig.add_axes([0.09, 0.58, 0.86, 0.34])
    ax1.bar(["R=0.3", "R=0.5", "R=0.7"], vols, color=["#9ecbb6", "#368fb8", "#1f5f86"])
    for i, v in enumerate(vols):
        ax1.text(i, v + 20, f"{v:.0f} 万 m³", ha="center", fontsize=8.6)
    ax1.set_ylabel("产流体积（万 m³）", fontsize=9)
    ax1.set_title("84.8 mm 场次暴雨 · 全流域三档径流系数", fontsize=9.5)
    ax1.grid(axis="y", alpha=0.25)

    ax2 = fig.add_axes([0.09, 0.10, 0.86, 0.34])
    labels = [f"#{s['id']}" for s in subs]
    ax2.bar(labels, sub_vol, color="#d9c08a")
    ax2.set_ylabel("R=0.5 产流（万 m³）", fontsize=9)
    ax2.set_title("面积前 10 子流域同场次产流（R=0.5）", fontsize=9.5)
    ax2.tick_params(axis="x", labelsize=7.5)
    ax2.grid(axis="y", alpha=0.25)
    fig.tight_layout()
    mk.save(fig, "w9-baoyu-shuizhang")


if __name__ == "__main__":
    w1(); w2(); w3(); w4(); w5(); w6(); w7(); w8(); w9()
    print("all figures done")



