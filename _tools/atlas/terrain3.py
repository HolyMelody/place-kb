# -*- coding: utf-8 -*-
"""v3：40 m 网格补算——多尺度沟谷/山脊指数、微洼地、视域（旋转扫描）"""
import numpy as np, json, os
from scipy import ndimage

G = r"C:\tmp\geo"
R = np.load(os.path.join(G, "r40.npz"))
z = R["z"].astype(float)
meta = json.load(open(os.path.join(G, "dem_meta.json"), encoding="utf-8"))
st = json.load(open(os.path.join(G, "stats40.json"), encoding="utf-8"))
cs = st["cs40"]
H, Wd = z.shape

# 多尺度地形位：负=沟谷，正=山脊
tpi = np.zeros_like(z)
for s in (5, 11, 21, 41):
    tpi += z - ndimage.uniform_filter(z, s)
tpi /= 4

# 微洼地深度（5×5 局部最低，深度=邻域最低-自身，用于看平地积水倾向）
mn = ndimage.minimum_filter(z, 5)
mn2 = ndimage.minimum_filter(z, 9)
pit = np.maximum(mn - z, 0)

# 视域：旋转扫描
R0, C0 = st["town_px"]
PAD = 400
big = np.full((2 * PAD + 1, 2 * PAD + 1), -1e4)
r0, r1 = PAD - R0, PAD - R0 + H
c0, c1 = PAD - C0, PAD - C0 + Wd
big[r0:r1, c0:c1] = z
z0 = z[R0, C0]
vis_rot = np.zeros(big.shape, dtype=bool)
for a in range(0, 180, 5):
    rot = ndimage.rotate(big, a, reshape=False, order=1, cval=-1e4)
    line = np.zeros(big.shape, dtype=bool)
    for sgn in (1, -1):
        mx = -90.0
        for k in range(1, PAD):
            j = PAD + sgn * k
            if j < 0 or j >= big.shape[1]:
                break
            ang = np.degrees(np.arctan((rot[PAD, j] - z0) / (k * cs)))
            if ang > mx:
                line[PAD, j] = True
                mx = ang
    back = ndimage.rotate(line.astype(float), -a, reshape=False, order=0) > 0.5
    vis_rot = vis_rot | (back & (big > -1e3))
vis = vis_rot[r0:r1, c0:c1]
print("viewshed %", round(100 * float(vis.mean()), 1))

np.savez(os.path.join(G, "r40b.npz"), tpi=tpi.astype(np.float32), pit=pit.astype(np.float32), vis=vis)
st["vis_pct"] = float(100 * vis.mean())
json.dump(st, open(os.path.join(G, "stats40.json"), "w"), ensure_ascii=False, indent=1)
print("done", z.shape)
