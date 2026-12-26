# -*- coding: utf-8 -*-
"""无标题图版：给 HTML 报告用的纯图面（地图 / 坡度），图例与说明全部交给 HTML"""
import numpy as np, os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LightSource, LinearSegmentedColormap, to_rgb
from matplotlib.patches import Rectangle
from scipy import ndimage

SRC = r"C:\tmp\lidar\out"
OUT = r"C:\tmp\lidar\atlas"
plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False


def read_asc(path):
    with open(path, encoding="ascii") as f:
        hdr = {}
        for _ in range(6):
            k, v = f.readline().split()
            hdr[k.lower()] = float(v)
        g = np.loadtxt(f)
    return np.where(g == hdr["nodata_value"], np.nan, g), hdr


dtm, hdr = read_asc(os.path.join(SRC, "dtm.asc"))
cs = hdr["cellsize"]
ny, nx = dtm.shape
ext_x, ext_y = nx * cs, ny * cs

holes = ~np.isfinite(dtm)
dist, (jy, jx) = ndimage.distance_transform_edt(holes, return_indices=True)
disp = dtm.copy()
disp[holes] = dtm[jy[holes], jx[holes]]
fillok = holes & (dist * cs <= 15)
hole_vis = holes & ~fillok

zmin, zmax = float(np.nanmin(dtm)), float(np.nanmax(dtm))


def shade(z, az, alt=45, ve=2.2):
    return LightSource(azdeg=az, altdeg=alt).hillshade(z, vert_exag=ve, dx=cs, dy=cs)


VE = 3.0
hs = 0.60 * shade(disp, 315, ve=VE) + 0.22 * shade(disp, 45, ve=VE) + 0.18 * shade(disp, 225, ve=VE)
hs = (hs - np.percentile(hs, 2)) / (np.percentile(hs, 98) - np.percentile(hs, 2))
hs = np.clip(0.46 + 0.54 * hs, 0.30, 1.0)

ramp = LinearSegmentedColormap.from_list("binshu", [
    (0.00, "#d3e3c6"), (0.20, "#b9d2a3"), (0.40, "#dfe0b0"),
    (0.60, "#d5c193"), (0.78, "#bd9c7c"), (1.00, "#9c8069")])
tint = ramp(np.clip((disp - zmin) / (zmax - zmin), 0, 1))[:, :, :3]
rgb = np.clip(tint * hs[:, :, None] * 1.06, 0, 1)
rgb[fillok] = np.clip(rgb[fillok] * 0.80 + 0.20 * np.array([0.95, 0.94, 0.92]), 0, 1)
rgb[hole_vis] = np.array([0.973, 0.969, 0.960])

W = 9.6
ratio = ext_y / ext_x

# ===== 地图 =====
fig = plt.figure(figsize=(W, W * ratio), dpi=200)
ax = fig.add_axes([0, 0, 1, 1])
ax.axis("off")
ax.imshow(rgb, extent=[0, ext_x, 0, ext_y], origin="lower", interpolation="bilinear", aspect="equal")
ax.contour(disp, levels=np.arange(np.floor(zmin / 5) * 5, zmax + 5, 5), extent=[0, ext_x, 0, ext_y],
           colors="#6d5c48", linewidths=0.34, alpha=0.40)
ax.contour(disp, levels=np.arange(120, 200, 20), extent=[0, ext_x, 0, ext_y],
           colors="#42362a", linewidths=0.95, alpha=0.82)
ax.set_xlim(0, ext_x); ax.set_ylim(0, ext_y)
bx, by = 90, 120
ax.add_patch(Rectangle((bx - 22, by - 66), 282, 138, fc="white", ec="none", alpha=0.52))
ax.add_patch(Rectangle((bx, by), 200, 20, fc="#42362a", ec="#42362a", lw=.6))
ax.add_patch(Rectangle((bx, by), 100, 20, fc="white", ec="#42362a", lw=.6))
ax.text(bx, by - 34, "0", color="#3a2e24", ha="center", fontsize=9)
ax.text(bx + 200, by - 34, "200 m", color="#3a2e24", ha="center", fontsize=9)
ax.text(bx - 12, by + 48, "比例尺", color="#5b4735", ha="left", fontsize=8.4)
ax.annotate("", xy=(ext_x - 125, ext_y - 120), xytext=(ext_x - 125, ext_y - 265),
            arrowprops=dict(arrowstyle="-|>", color="#42362a", lw=1.4))
ax.text(ext_x - 125, ext_y - 96, "N", color="#2b231d", ha="center", fontsize=12, fontweight="bold")
fig.savefig(os.path.join(OUT, "map.png"), facecolor="white", bbox_inches="tight", pad_inches=0)
plt.close(fig)

# ===== 坡度 =====
p = np.pad(disp, 1, mode="edge")
a_, b_, c_ = p[:-2, :-2], p[:-2, 1:-1], p[:-2, 2:]
d_, e_, f_ = p[1:-1, :-2], p[1:-1, 1:-1], p[1:-1, 2:]
g_, h_, i_ = p[2:, :-2], p[2:, 1:-1], p[2:, 2:]
dzdx = ((c_ + 2 * f_ + i_) - (a_ + 2 * d_ + g_)) / (8 * cs)
dzdy = ((g_ + 2 * h_ + i_) - (a_ + 2 * b_ + c_)) / (8 * cs)
slope = np.degrees(np.arctan(np.hypot(dzdx, dzdy)))
cls = np.full(dtm.shape, -1, dtype=np.int8)
valid = ~holes
cls[valid] = np.digitize(slope[valid], [5, 15, 25, 35])
colors = ["#cfe3c4", "#a5cd94", "#f0d78a", "#d08f4e", "#9d3324"]
img = np.ones((*cls.shape, 3)) * np.array([0.93, 0.915, 0.895])
for k_, cc in enumerate(colors):
    img[cls == k_] = to_rgb(cc)
img = np.clip(img * (0.74 + 0.26 * hs)[:, :, None], 0, 1)
img[holes] = np.array([0.93, 0.915, 0.895])

fig = plt.figure(figsize=(W, W * ratio), dpi=200)
ax = fig.add_axes([0, 0, 1, 1])
ax.axis("off")
ax.imshow(img, extent=[0, ext_x, 0, ext_y], origin="lower", interpolation="nearest", aspect="equal")
ax.set_xlim(0, ext_x); ax.set_ylim(0, ext_y)
fig.savefig(os.path.join(OUT, "slope_map.png"), facecolor="white", bbox_inches="tight", pad_inches=0)
plt.close(fig)
print("ok")
