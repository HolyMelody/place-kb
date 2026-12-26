# -*- coding: utf-8 -*-
"""图集共用的绘图件：统一底色、比例尺、指北针、无标题图面"""
import numpy as np, json, os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LightSource, LinearSegmentedColormap, to_rgb, Normalize, BoundaryNorm
from matplotlib.patches import Rectangle

G = r"C:\tmp\geo"
OUT = r"C:\tmp\geo\figs"
os.makedirs(OUT, exist_ok=True)
plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False

META = json.load(open(os.path.join(G, "dem_meta.json"), encoding="utf-8"))
SX, SY = META["sx"], META["sy"]
LAND = "#faf8f4"


def load(name):
    return np.load(os.path.join(G, name))


R = np.load(os.path.join(G, "rasters.npz"))
DEM = R["dem"].astype(float)
SLOPE = R["slope"].astype(float)
ASPECT = R["aspect"].astype(float)
RELIEF = R["relief"].astype(float)
ROUGH = R["rough"].astype(float)
CURV = R["curv"].astype(float)
EXT_X = DEM.shape[1] * SX / 1000.0
EXT_Y = DEM.shape[0] * SY / 1000.0


def hillshade(z, az=315, alt=42, ve=2.0, cs=None):
    cs = cs or SX
    return LightSource(azdeg=az, altdeg=alt).hillshade(z, vert_exag=ve, dx=cs, dy=cs)


def canvas(w=7.4, ratio=None, dpi=210):
    ratio = ratio or (EXT_Y / EXT_X)
    fig = plt.figure(figsize=(w, w * ratio), dpi=dpi)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.axis("off")
    ax.set_xlim(0, EXT_X)
    ax.set_ylim(0, EXT_Y)
    return fig, ax


def ornament(ax, km=2.0, dark="#3a2e24", light="white"):
    x0, y0 = EXT_X * 0.05, EXT_Y * 0.045
    h = EXT_Y * 0.009
    ax.add_patch(Rectangle((x0 - EXT_X * 0.012, y0 - EXT_Y * 0.018), km / 2 * 2 + EXT_X * 0.024, EXT_Y * 0.05,
                           fc="white", ec="none", alpha=0.42, zorder=5))
    for i in range(2):
        ax.add_patch(Rectangle((x0 + i * km / 2, y0), km / 2, h,
                               fc=dark if i % 2 == 0 else light, ec=dark, lw=.45, zorder=6))
    ax.text(x0, y0 + EXT_Y * 0.016, "0", color=dark, fontsize=6.8, ha="center", zorder=6)
    ax.text(x0 + km, y0 + EXT_Y * 0.016, f"{km:g} km", color=dark, fontsize=6.8, ha="center", zorder=6)
    nx_, ny_ = EXT_X * 0.945, EXT_Y * 0.905
    ax.annotate("", xy=(nx_, ny_ + EXT_Y * 0.035), xytext=(nx_, ny_),
                arrowprops=dict(arrowstyle="-|>,head_width=0.18,head_length=0.42", color=dark, lw=1.0), zorder=6)
    ax.text(nx_, ny_ + EXT_Y * 0.043, "N", color=dark, fontsize=8.6, ha="center", fontweight="bold", zorder=6)


def save(fig, name, quality=84, maxw=1600):
    from PIL import Image
    p = os.path.join(OUT, name + ".png")
    fig.savefig(p, facecolor=LAND, bbox_inches="tight", pad_inches=0)
    plt.close(fig)
    im = Image.open(p).convert("RGB")
    if im.width > maxw:
        im = im.resize((maxw, int(im.height * maxw / im.width)), Image.LANCZOS)
    im.save(os.path.join(OUT, name + ".webp"), "WEBP", quality=quality, method=5)
    print(name, im.size, round(os.path.getsize(os.path.join(OUT, name + ".webp")) / 1024), "KB")
