# -*- coding: utf-8 -*-
"""第一章图面：高程、起伏、粗糙、曲率、脊谷、坡度、坡向、山影、天际线、立体块"""
import numpy as np, json, os
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap, to_rgb, BoundaryNorm
from matplotlib.patches import Rectangle
from scipy import ndimage
import mapkit as mk

G = r"C:\tmp\geo"
DEM, SLOPE, ASPECT = mk.DEM, mk.SLOPE, mk.ASPECT
RELIEF, ROUGH, CURV = mk.RELIEF, mk.ROUGH, mk.CURV
EXT_X, EXT_Y = mk.EXT_X, mk.EXT_Y
land = mk.LAND
hs = mk.hillshade(DEM, 315, 42, 2.0)
hs2 = 0.62 * mk.hillshade(DEM, 315, 42, 2.0) + 0.24 * mk.hillshade(DEM, 45, 40, 2.0) + 0.14 * mk.hillshade(DEM, 200, 38, 2.0)
hs2 = (hs2 - np.percentile(hs2, 2)) / (np.percentile(hs2, 98) - np.percentile(hs2, 2))
hs2 = np.clip(hs2, 0, 1)

STATS = {}
STATS["zmin"] = float(DEM.min()); STATS["zmax"] = float(DEM.max())
STATS["zmean"] = float(DEM.mean())
STATS["z_p"] = [float(np.percentile(DEM, q)) for q in (5, 25, 50, 75, 95)]

# ---------- F01 高程 ----------
ramp = LinearSegmentedColormap.from_list("hyp", [
    (0.00, "#dfe8cf"), (0.08, "#c8dcaf"), (0.18, "#e3e3b4"), (0.30, "#d9c78e"),
    (0.45, "#c8a878"), (0.60, "#b08a63"), (0.75, "#8f6a52"), (0.88, "#6f5343"), (1.00, "#57413a")])
nz = (DEM - DEM.min()) / (DEM.max() - DEM.min())
tint = ramp(nz)[:, :, :3]
rgb = np.clip(tint * (0.55 + 0.55 * hs2)[:, :, None], 0, 1)
fig, ax = mk.canvas()
ax.imshow(rgb, extent=[0, EXT_X, 0, EXT_Y], origin="upper", interpolation="bilinear", aspect="equal")
ax.contour(DEM, levels=np.arange(1400, 3200, 100), extent=[0, EXT_X, 0, EXT_Y],
           colors="#4a3c30", linewidths=0.22, alpha=0.33)
ax.contour(DEM, levels=np.arange(1500, 3200, 500), extent=[0, EXT_X, 0, EXT_Y],
           colors="#3a2e24", linewidths=0.72, alpha=0.6)
mk.ornament(ax)
mk.save(fig, "01-gaocheng")

# ---------- F02 起伏度 ----------
cl = [0, 20, 50, 100, 200, 1e9]
cols = ["#e8efdc", "#cfdcb4", "#e6d59a", "#d8a86f", "#a9673f"]
img = np.zeros((*RELIEF.shape, 3))
cls = np.digitize(RELIEF, cl[1:-1])
for i, c in enumerate(cols):
    img[cls == i] = to_rgb(c)
img = np.clip(img * (0.72 + 0.38 * hs2)[:, :, None], 0, 1)
fig, ax = mk.canvas()
ax.imshow(img, extent=[0, EXT_X, 0, EXT_Y], origin="upper", interpolation="nearest", aspect="equal")
mk.ornament(ax)
mk.save(fig, "02-qifu")
STATS["relief"] = {lab: float(100 * (cls == i).mean()) for i, lab in enumerate(["<20", "20-50", "50-100", "100-200", ">200"])}

# ---------- F03 粗糙度 ----------
cl = [0, 1, 3, 6, 12, 1e9]
cols = ["#eef1e6", "#d5e0c2", "#bfd0a4", "#cbb083", "#a8794f"]
img = np.zeros((*ROUGH.shape, 3))
cls = np.digitize(ROUGH, cl[1:-1])
for i, c in enumerate(cols):
    img[cls == i] = to_rgb(c)
img = np.clip(img * (0.75 + 0.34 * hs2)[:, :, None], 0, 1)
fig, ax = mk.canvas()
ax.imshow(img, extent=[0, EXT_X, 0, EXT_Y], origin="upper", interpolation="nearest", aspect="equal")
mk.ornament(ax)
mk.save(fig, "03-cucao")
STATS["rough"] = {lab: float(100 * (cls == i).mean()) for i, lab in enumerate(["<1", "1-3", "3-6", "6-12", ">12"])}

# ---------- F04 曲率 ----------
cm = LinearSegmentedColormap.from_list("curv", ["#2f6f8f", "#8fb8c9", "#f6f4ee", "#d9a07a", "#9c4a2f"])
fig, ax = mk.canvas()
ax.imshow(CURV, cmap=cm, vmin=-1.2, vmax=1.2, extent=[0, EXT_X, 0, EXT_Y],
          origin="upper", interpolation="nearest", aspect="equal", alpha=0.92)
ax.contour(DEM, levels=np.arange(1500, 3200, 200), extent=[0, EXT_X, 0, EXT_Y],
           colors="#3a2e24", linewidths=0.2, alpha=0.22)
mk.ornament(ax)
mk.save(fig, "04-quv")

# ---------- F05 脊谷（多尺度 TPI） ----------
B = np.load(os.path.join(G, "r40b.npz"))
TPI = B["tpi"]
hs_t = ndimage.zoom(hs2, (TPI.shape[0] / hs2.shape[0], TPI.shape[1] / hs2.shape[1]), order=1)[:TPI.shape[0], :TPI.shape[1]]
base = 0.60 + 0.40 * hs_t
img = np.stack([base, base, base], axis=-1) * np.array([1.0, 0.995, 0.985])
valley = TPI < -8
ridge = TPI > 8
img[valley] = img[valley] * 0.35 + np.array([0.24, 0.42, 0.52]) * 0.65
img[ridge] = img[ridge] * 0.55 + np.array([0.66, 0.45, 0.30]) * 0.45
img = np.clip(img, 0, 1)
fig, ax = mk.canvas()
ax.imshow(img, extent=[0, EXT_X, 0, EXT_Y], origin="upper", interpolation="bilinear", aspect="equal")
mk.ornament(ax)
mk.save(fig, "05-jigu")
STATS["tpi"] = {"ridge": float(100 * (TPI > 8).mean()), "valley": float(100 * (TPI < -8).mean())}

# ---------- F06 坡度五级 ----------
cl = [0, 5, 15, 25, 35, 90]
cols = ["#cfe3c4", "#a5cd94", "#f0d78a", "#d08f4e", "#9d3324"]
cls = np.digitize(SLOPE, cl[1:-1])
img = np.zeros((*SLOPE.shape, 3))
for i, c in enumerate(cols):
    img[cls == i] = to_rgb(c)
img = np.clip(img * (0.74 + 0.30 * hs2)[:, :, None], 0, 1)
fig, ax = mk.canvas()
ax.imshow(img, extent=[0, EXT_X, 0, EXT_Y], origin="upper", interpolation="nearest", aspect="equal")
ax.contour(DEM, levels=np.arange(1500, 3200, 250), extent=[0, EXT_X, 0, EXT_Y],
           colors="#3a2e24", linewidths=0.18, alpha=0.22)
mk.ornament(ax)
mk.save(fig, "06-podu")
STATS["slope"] = {lab: float(100 * (cls == i).mean()) for i, lab in enumerate(["0-5", "5-15", "15-25", "25-35", ">35"])}
STATS["slope_med"] = float(np.median(SLOPE)); STATS["slope_p95"] = float(np.percentile(SLOPE, 95))
STATS["slope_mean"] = float(SLOPE.mean())

# ---------- F07 坡向八向 ----------
adir = (ASPECT + 22.5) % 360
acls = (adir // 45).astype(int)
acols = ["#c9d8e8", "#a9c6d6", "#bcd9c2", "#cfe3c4", "#f0e2a8", "#ecc98c", "#dda670", "#c98a6a"]
img = np.zeros((*ASPECT.shape, 3))
for i, c in enumerate(acols):
    img[acls == i] = to_rgb(c)
img = np.clip(img * (0.78 + 0.30 * hs2)[:, :, None], 0, 1)
fig, ax = mk.canvas()
ax.imshow(img, extent=[0, EXT_X, 0, EXT_Y], origin="upper", interpolation="nearest", aspect="equal")
mk.ornament(ax)
mk.save(fig, "07-poxiang")
STATS["aspect"] = {lab: float(100 * (acls == i).mean()) for i, lab in enumerate(["N", "NE", "E", "SE", "S", "SW", "W", "NW"])}

# ---------- F08 山影 ----------
fig, ax = mk.canvas()
ax.imshow(hs2, cmap="gray", vmin=0, vmax=1, extent=[0, EXT_X, 0, EXT_Y],
          origin="upper", interpolation="bilinear", aspect="equal")
mk.ornament(ax, dark="#1d1a17", light="#f2efe9")
mk.save(fig, "08-shanying", quality=80)

# ---------- F09 天际线环（从集镇 360°） ----------
AZ = list(range(0, 360, 22))
meta = json.load(open(os.path.join(G, "stats40.json"), encoding="utf-8"))
f = meta["shape"][0] * 1.0
B2 = np.load(os.path.join(G, "r40.npz"))
z40 = B2["z"].astype(float)
st = json.load(open(os.path.join(G, "stats40.json"), encoding="utf-8"))
cs = st["cs40"]
R0, C0 = st["town_px"]
H, Wd = z40.shape
z0 = z40[R0, C0]
azs, elev, dists, zs = [], [], [], []
for a in range(0, 360, 2):
    ar = np.radians(a)
    dy, dx = -np.cos(ar), np.sin(ar)
    best_ang, best_k = -90, 0
    for k in range(1, 400):
        r, c = int(round(R0 + dy * k)), int(round(C0 + dx * k))
        if not (0 <= r < H and 0 <= c < Wd):
            break
        ang = np.degrees(np.arctan((z40[r, c] - z0) / (k * cs)))
        if ang > best_ang:
            best_ang, best_k = ang, k
    azs.append(a); elev.append(best_ang); dists.append(best_k * cs / 1000); zs.append(z40[int(round(R0 - np.cos(ar) * best_k)), int(round(C0 + np.sin(ar) * best_k))])

fig = plt.figure(figsize=(7.6, 3.5), dpi=210)
ax = fig.add_axes([0.055, 0.14, 0.92, 0.80])
ax.fill_between(azs, 0, elev, color="#b9a68d", alpha=0.85, lw=0)
ax.plot(azs, elev, color="#4a3c30", lw=1.1)
for s in ax.spines.values():
    s.set_color("#8a7a66")
ax.set_xlim(0, 360); ax.set_ylim(0, max(elev) * 1.32)
ax.set_xticks([0, 45, 90, 135, 180, 225, 270, 315, 360])
ax.set_xticklabels(["北", "东北", "东", "东南", "南", "西南", "西", "西北", "北"], fontsize=9, color="#3a2e24")
ax.set_yticks([0, 5, 10, 15, 20, 25])
ax.tick_params(colors="#5b4735", labelsize=8.5)
ax.set_ylabel("仰角（度）", fontsize=9, color="#5b4735")
ax.grid(axis="y", color="#d8cfc0", lw=0.6, alpha=0.8)
imax = int(np.argmax(elev))
ax.annotate(f"最高：{azs[imax]}° 方向，仰角 {elev[imax]:.1f}°，山脊在 {dists[imax]:.1f} km 外",
            (azs[imax], elev[imax]), textcoords="offset points", xytext=(-8, 8),
            ha="center", fontsize=8, color="#6d5c4a")
fig.savefig(os.path.join(mk.OUT, "09-tianjixian.png"), facecolor=land, bbox_inches="tight", pad_inches=0.06)
plt.close(fig)
from PIL import Image
im = Image.open(os.path.join(mk.OUT, "09-tianjixian.png")).convert("RGB")
im.save(os.path.join(mk.OUT, "09-tianjixian.webp"), "WEBP", quality=85)
print("09-tianjixian", im.size)
STATS["skyline"] = {"max_el": float(max(elev)), "at_az": float(azs[int(np.argmax(elev))]),
                    "mean_el": float(np.mean(elev)), "min_el": float(min(elev)),
                    "town_z": float(z0)}

# ---------- F10 立体块 ----------
f2 = 4
ny2, nx2 = (z40.shape[0] // 1) * 1, (z40.shape[1] // 1) * 1
X, Y = np.meshgrid(np.linspace(0, EXT_X, Wd), np.linspace(EXT_Y, 0, H))
fig = plt.figure(figsize=(8.2, 6.0), dpi=240)
ax = fig.add_subplot(111, projection="3d")
fc = np.clip(ramp((z40 - DEM.min()) / (DEM.max() - DEM.min()))[:, :, :3] * 1.45, 0, 1)
ax.plot_surface(X, Y, z40, facecolors=fc,
                rstride=2, cstride=2, linewidth=0, antialiased=False, shade=True,
                lightsource=__import__("matplotlib").colors.LightSource(azdeg=315, altdeg=55))
ax.set_box_aspect((EXT_X, EXT_Y, EXT_Y * 0.42))
ax.view_init(elev=32, azim=-52)
ax.set_axis_off()
fig.savefig(os.path.join(mk.OUT, "10-liti.png"), facecolor=land, bbox_inches="tight", pad_inches=0)
plt.close(fig)
im = Image.open(os.path.join(mk.OUT, "10-liti.png")).convert("RGB")
if im.width > 1500:
    im = im.resize((1500, int(im.height * 1500 / im.width)), Image.LANCZOS)
im.save(os.path.join(mk.OUT, "10-liti.webp"), "WEBP", quality=84)
print("10-liti", im.size)

json.dump(STATS, open(os.path.join(G, "stats_fig.json"), "w"), ensure_ascii=False, indent=1)
print(json.dumps(STATS, ensure_ascii=False, indent=1)[:2000])
