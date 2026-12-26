# -*- coding: utf-8 -*-
"""对比器专用：无标题纯地形图（高程分级着色 + 多方位晕渲），1 m vs 30 m 同范围同色带"""
import numpy as np, os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LightSource, LinearSegmentedColormap
from scipy import ndimage

SRC = r"C:\tmp\lidar\out"
OUT = r"C:\tmp\lidar\atlas"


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
far = holes & (dist * cs > 15)
disp[holes] = dtm[jy[holes], jx[holes]]
disp[far] = np.nan

ZMIN, ZMAX = 123.9, 147.0
CMAP = LinearSegmentedColormap.from_list("tint", [
    (0.00, (0.85, 0.87, 0.80)),
    (0.22, (0.77, 0.82, 0.70)),
    (0.45, (0.86, 0.85, 0.72)),
    (0.70, (0.82, 0.76, 0.63)),
    (1.00, (0.71, 0.62, 0.51)),
])


def render(z, csx, ve, sigma):
    zz = ndimage.gaussian_filter(np.nan_to_num(z, nan=np.nanmedian(z)), sigma, mode="nearest")
    hs = 0.68 * LightSource(azdeg=315, altdeg=45).hillshade(zz, vert_exag=ve, dx=csx, dy=csx) \
        + 0.32 * LightSource(azdeg=45, altdeg=45).hillshade(zz, vert_exag=ve, dx=csx, dy=csx)
    lo, hi = np.percentile(hs, 3), np.percentile(hs, 97)
    hs = np.clip((hs - lo) / max(hi - lo, 1e-6), 0, 1)
    tint = CMAP(np.clip((z - ZMIN) / (ZMAX - ZMIN), 0, 1))
    f = (0.48 + 0.52 * hs)[..., None]
    rgb = np.clip(tint[..., :3] * f, 0, 1)
    rgb[np.isnan(z)] = 1.0
    return rgb


ratio = ext_y / ext_x
W = 7.2
for name, z, csx, ve, sig, interp in (
    ("cmp1", disp, cs, 2.4, 1.2, "bilinear"),
    ("cmp30", None, cs * 26, 4.0, 0.0, "nearest"),
):
    if name == "cmp30":
        k = 26
        ny2, nx2 = (ny // k) * k, (nx // k) * k
        z = np.nanmean(dtm[:ny2, :nx2].reshape(ny2 // k, k, nx2 // k, k), axis=(1, 3))
    rgb = render(z, csx, ve, sig)
    fig = plt.figure(figsize=(W, W * ratio), dpi=260)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.imshow(rgb, extent=[0, ext_x, 0, ext_y], origin="lower",
              interpolation=interp, aspect="equal")
    ax.set_xlim(0, ext_x); ax.set_ylim(0, ext_y); ax.axis("off")
    fig.savefig(os.path.join(OUT, name + ".png"), facecolor="white", bbox_inches="tight", pad_inches=0)
    plt.close(fig)

print("ok")
