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


def keep_figure_margins(fig):
    # mapkit.save 裁切到可见元素的边缘；将图幅范围纳入裁切框以保留留白。
    fig.add_artist(Rectangle((0, 0), 1, 1, transform=fig.transFigure,
                             facecolor="none", edgecolor="none", clip_on=False))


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
    pr, pc = np.divmod(stem_p, nx)
    elev = dem[pr, pc]
    step_m = np.hypot(np.diff(pr) * SY, np.diff(pc) * SX)
    dist = np.r_[0.0, np.cumsum(step_m)] / 1000.0
    # 链从出口排到沟头。按归档第九部的口径，从沟头向出口取首个等高节点。
    split_above_outlet_m = 350
    matches = np.flatnonzero(elev[1:-1] == elev[0] + split_above_outlet_m)
    if not matches.size:
        raise ValueError("干流中找不到高于出口 350 m 的分界节点")
    split = matches[-1] + 1
    dam_length, mountain_length = dist[split], dist[-1] - dist[split]
    dam_drop, mountain_drop = elev[split] - elev[0], elev[-1] - elev[split]
    total_drop = elev[-1] - elev[0]

    fig, ax = plt.subplots(figsize=(7.6, 4.4), dpi=210)
    for start, end, name, color, length, drop in (
        (0, split, "坝区段", "#a74d37", dam_length, dam_drop),
        (split, len(elev) - 1, "山区段", "#0a3f5c", mountain_length, mountain_drop),
    ):
        ax.plot(dist[start:end + 1], elev[start:end + 1], color=color, lw=2.1,
                label=f"{name}　{length:.2f} km　落差 {drop:.0f} m　{drop / length:.1f}‰")
    ax.vlines(dist[split], elev.min() - 90, elev[split], color="#7c766b",
              linestyles="--", lw=0.9, zorder=2)
    points = [0, split, len(elev) - 1]
    ax.scatter(dist[points], elev[points], s=19, color="#453d33", zorder=4)
    for i, name, offset, align in (
        (0, "出口", (5, -13), "left"),
        (split, "约定分界", (0, -17), "center"),
        (len(elev) - 1, "沟头", (-6, 8), "right"),
    ):
        ax.annotate(f"{name} {elev[i]:.0f} m", (dist[i], elev[i]), xytext=offset,
                    textcoords="offset points", ha=align, fontsize=8.5,
                    color="#453d33", bbox=dict(fc=mk.LAND, ec="none", pad=1.5))
    ax.set_title(f"干流纵剖面　{dist[-1]:.2f} km　端点落差 {total_drop:.0f} m　"
                 f"平均比降 {total_drop / dist[-1]:.1f}‰", fontsize=10.5, pad=10)
    ax.legend(loc="upper left", fontsize=8.5, facecolor="#fffdf9", edgecolor="#e3dccf")
    ax.set_xlabel("距出口距离（km，上游方向）", fontsize=9)
    ax.set_ylabel("高程（m）", fontsize=9)
    ax.set_ylim(elev.min() - 90, elev.max() + 120)
    ax.grid(alpha=0.25)
    fig.tight_layout()
    keep_figure_margins(fig)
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
    ax2.bar(["局部谷底\n(<1700 m)", "其余范围"], [dam, rest], color=["#7fbdd9", "#d9c08a"])
    ax2.text(0, dam + 2, f"{dam:.1f} km²\n{S['dam_share_pct']}%", ha="center", fontsize=8.5)
    ax2.text(1, rest + 2, f"{rest:.1f} km²\n{100 - S['dam_share_pct']}%", ha="center", fontsize=8.5)
    ax2.set_ylabel("面积 km²", fontsize=9)
    ax2.set_title("局部谷底与其余范围", fontsize=9.5)
    ax2.grid(axis="y", alpha=0.25)
    fig.tight_layout()
    mk.save(fig, "w8-gaocheng-dai")


# ---------- w9 同日均匀降水假设下的水量算例 ----------
def w9():
    area_km2 = S["basin_area_km2"]
    precipitation_mm = 84.8
    # 1 mm × 1 km² = 1,000 m³，即 0.1 万 m³。
    precipitation_vol = precipitation_mm * area_km2 / 10
    rs = [0.3, 0.5, 0.7]
    vols = [r * precipitation_vol for r in rs]  # 万 m³
    subs = sorted(S["subbasins"], key=lambda s: -s["area_km2"])[:10]
    sub_vol = [s["area_km2"] * precipitation_mm * 0.5 / 10 for s in subs]

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(7.6, 5.8), dpi=210)
    ax1.bar([f"R={r:.1f}" for r in rs], vols, color=["#9ecbb6", "#368fb8", "#1f5f86"])
    for i, v in enumerate(vols):
        ax1.annotate(f"{v:.0f}", (i, v), xytext=(0, 3), textcoords="offset points",
                     ha="center", fontsize=8.6)
    ax1.set_ylim(0, max(vols) * 1.15)
    ax1.set_ylabel("算例产流量（万 m³）", fontsize=9)
    ax1.set_title("同日均匀降水假设 · 全流域三档径流系数（R）\n"
                  f"{area_km2:.2f} km² 均降 {precipitation_mm:.1f} mm，"
                  f"总降水约 {precipitation_vol:.0f} 万 m³", fontsize=10)
    ax1.set_axisbelow(True)
    ax1.grid(axis="y", alpha=0.25)

    labels = [f"#{s['id']}" for s in subs]
    ax2.bar(labels, sub_vol, color="#d9c08a")
    ax2.set_ylabel("算例产流量（万 m³）", fontsize=9)
    ax2.set_title("同日均匀降水假设 · 面积前 10 子流域各自计算（R=0.5）", fontsize=10)
    ax2.tick_params(axis="x", labelsize=7.5)
    ax2.set_axisbelow(True)
    ax2.grid(axis="y", alpha=0.25)
    fig.tight_layout(rect=(0.04, 0.10, 0.99, 1), h_pad=1.5)
    fig.text(0.04, 0.028, "84.8 mm 是 Open-Meteo Archive（best_match）的格点最大日累计（2014-06-07）。\n"
             "格点日累计无法说明当天实测流域面雨量、小时雨强或洪灾频率。",
             fontsize=8.1, color="#564d40", linespacing=1.4)
    keep_figure_margins(fig)
    mk.save(fig, "w9-baoyu-shuizhang")


if __name__ == "__main__":
    w1(); w2(); w3(); w4(); w5(); w6(); w7(); w8(); w9()
    print("all figures done")



