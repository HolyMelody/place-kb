# -*- coding: utf-8 -*-
"""第四部《光与热》图面：l1—l8 八图 + 关键数字。
口径：晴空模型（DEM 地平线遮挡、坡面接收）+ ERA5 实测短波折减校准，两套口径分列。
方位采样 2°，时间步 30 min，分月代表性日（每月 15 日）积分，按当月天数加权。
"""
import json, os, math
import numpy as np
from PIL import Image
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap, BoundaryNorm
from matplotlib.patches import Patch
import mapkit as mk
from mapkit import DEM, SX, SY, EXT_X, EXT_Y, LAND, OUT, save, hillshade, ornament, canvas

G = mk.G
VOL = os.path.join(G, "vol4")
os.makedirs(VOL, exist_ok=True)
INK = "#3a2e24"; MUT = "#8a7a68"
LAT = 25.6908
LON = 100.5208
LAT_R = math.radians(LAT)
LON0, LON1, LAT0, LAT1 = 100.386, 100.572, 25.572, 25.75

# ---------- 数据 ----------
z40 = np.load(os.path.join(G, "z40.npy")).astype(np.float64)
H, Wd = z40.shape
meta = json.load(open(os.path.join(G, "dem_meta.json"), encoding="utf-8"))
cs40 = float(json.load(open(os.path.join(G, "z40_meta.json"), encoding="utf-8"))["cs40"])
# Horn 坡度坡向（40 m 网格，0=北 90=东 180=南 270=西）
_p = np.pad(z40, 1, mode="edge")
_a, _b, _c = _p[:-2, :-2], _p[:-2, 1:-1], _p[:-2, 2:]
_d, _e, _f = _p[1:-1, :-2], _p[1:-1, 1:-1], _p[1:-1, 2:]
_g, _h, _i = _p[2:, :-2], _p[2:, 1:-1], _p[2:, 2:]
_dzdx = ((_c + 2 * _f + _i) - (_a + 2 * _d + _g)) / (8 * cs40)
_dzdy = ((_g + 2 * _h + _i) - (_a + 2 * _b + _c)) / (8 * cs40)
slope40 = np.degrees(np.arctan(np.hypot(_dzdx, _dzdy)))
aspect40 = (np.degrees(np.arctan2(-_dzdx, _dzdy)) + 360) % 360
town = tuple(int(x) for x in json.load(open(os.path.join(G, "stats40.json"), encoding="utf-8"))["town_px"])

CL = json.load(open(os.path.join(G, "climate.json"), encoding="utf-8"))
DA = json.load(open(os.path.join(G, "climate_daily.json"), encoding="utf-8"))["daily"]
t_d = np.array(DA["time"]); mo_d = np.array([int(s[5:7]) for s in t_d])
yr_d = np.array([int(s[:4]) for s in t_d])
sw_d = np.array(DA["shortwave_radiation_sum"], float)   # MJ/m²（Open-Meteo 日短波总量）
pr_d = np.array(DA["precipitation_sum"], float)
rh_d = np.array(DA["relative_humidity_2m_mean"], float)
tmax_d = np.array(DA["temperature_2m_max"], float) + CL["lapse_correction"]
et0_d = np.array(DA["et0_fao_evapotranspiration"], float)
ws_d = np.array(DA["wind_speed_10m_max"], float)

PLACES = json.load(open(os.path.join(G, "osm", "places_slim.json"), encoding="utf-8"))
WATER = json.load(open(os.path.join(G, "osm", "water_slim.json"), encoding="utf-8"))

DAYS = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
MID = [15, 46, 74, 105, 135, 166, 196, 227, 258, 288, 319, 349]  # 每月 15 日年积日

def lonlat_xy(lon, lat):
    x = (lon - LON0) / (LON1 - LON0) * EXT_X
    y = (LAT1 - lat) / (LAT1 - LAT0) * EXT_Y
    return x, y

# ---------- 太阳位置（NOAA 简化式，含均时差）----------
def sun_pos(n, hour):
    """n 年积日，hour 地方平时；返回高度角、方位角（北起顺时针，度）。"""
    B = math.radians(360 * (n - 81) / 365)
    eot = 9.87 * math.sin(2 * B) - 7.53 * math.cos(B) - 1.5 * math.sin(B)  # 分钟
    t_solar = hour + eot / 60.0 + (LON - 120.0) / 15.0
    decl = math.radians(23.44 * math.sin(math.radians(360 * (284 + n) / 365)))
    H = math.radians(15 * (t_solar - 12))
    sin_alt = math.sin(LAT_R) * math.sin(decl) + math.cos(LAT_R) * math.cos(decl) * math.cos(H)
    alt = math.degrees(math.asin(np.clip(sin_alt, -1, 1)))
    az = math.degrees(math.atan2(math.sin(H), math.cos(H) * math.sin(LAT_R) - math.tan(decl) * math.cos(LAT_R))) + 180
    return alt, az % 360

# ---------- 地平线（2° 方位，真实仰角）----------
hor_path = os.path.join(VOL, "horizon.npz")
AZ_STEP = 2.0
AZS = list(range(0, 360, int(AZ_STEP)))
NAZ = len(AZS)

if os.path.exists(hor_path):
    HOR = np.load(hor_path)["hor"].astype(np.float32)
else:
    HOR = np.full((NAZ, H, Wd), -90.0, dtype=np.float32)
    for ai, az in enumerate(AZS):
        azr = math.radians(az)
        dy, dx = -math.cos(azr), math.sin(azr)
        hor = np.full(z40.shape, -90.0)
        for k in range(1, 71):
            sy_, sx_ = int(round(dy * k)), int(round(dx * k))
            if (sy_, sx_) == (0, 0):
                continue
            sh = np.full(z40.shape, -1e6)
            ys = slice(max(0, sy_), H + min(0, sy_)) if sy_ >= 0 else slice(0, H + sy_)
            yt = slice(max(0, -sy_), H - max(0, sy_)) if sy_ >= 0 else slice(-sy_, H)
            xs = slice(max(0, sx_), Wd + min(0, sx_)) if sx_ >= 0 else slice(0, Wd + sx_)
            xt = slice(max(0, -sx_), Wd - max(0, sx_)) if sx_ >= 0 else slice(-sx_, Wd)
            sh[ys, xs] = z40[yt, xt]
            dist = k * cs40
            hs = np.degrees(np.arctan((sh - z40) / dist))
            hor = np.maximum(hor, hs)
        HOR[ai] = hor
        print("horizon az", az, "done", flush=True)
    np.savez_compressed(hor_path, hor=HOR)

# 坡面法向量
sl = np.radians(slope40); ap = np.radians(aspect40)
nx_ = -np.sin(sl) * np.sin(ap)
ny_ = -np.sin(sl) * np.cos(ap)
nz_ = np.cos(sl)

# ---------- 积分引擎 ----------
DT = 0.5  # 小时
hours = np.arange(5.0, 19.01, DT)
sol_m = np.zeros((12, H, Wd))      # 坡面接收 Wh/m²（晴空，地形遮挡）
flat_m = np.zeros((12, H, Wd))     # 水平开阔晴空 Wh/m²
dayl_m = np.zeros((12, H, Wd))    # 可照 h
block_m = np.zeros((12, H, Wd))    # 被山挡 min

for m in range(12):
    n = MID[m]
    for hour in hours:
        alt, az = sun_pos(n, hour)
        if alt <= 0:
            continue
        ai = int(round(az / AZ_STEP)) % NAZ
        hor = HOR[ai]
        vis = alt > hor
        ar = math.radians(alt); azr = math.radians(az)
        sx_, sy_, sz_ = math.cos(ar) * math.sin(azr), math.cos(ar) * math.cos(azr), math.sin(ar)
        am = 1.0 / max(math.sin(ar), 0.08)
        tau = 0.75 ** (am ** 0.678)
        G0 = 1050.0 * (1 + 0.033 * math.cos(2 * math.pi * n / 365))
        cosi = nx_ * sx_ + ny_ * sy_ + nz_ * sz_
        Gb = G0 * tau * np.clip(cosi, 0, None) * vis
        Gdh = G0 * 0.14 * 0.85
        Gh = G0 * tau * math.sin(ar) + Gdh
        Gd = Gdh * (1 + np.cos(sl)) / 2
        Gr = 0.20 * Gh * (1 - np.cos(sl)) / 2
        sol_m[m] += (Gb + Gd + Gr) * DT
        flat_m[m] += Gh * DT
        dayl_m[m] += vis * DT
        block_m[m] += (~vis) * DT * 60.0
    print("month", m + 1, "integrated", flush=True)

sol_yr = (sol_m * np.array(DAYS)[:, None, None]).sum(0) / 1000.0   # kWh/m²
flat_yr = (flat_m * np.array(DAYS)[:, None, None]).sum(0) / 1000.0
dayl_yr = (dayl_m * np.array(DAYS)[:, None, None]).sum(0)
block_yr = (block_m * np.array(DAYS)[:, None, None]).sum(0)  # 年累计被挡 min
block_daily = block_yr / 365.25                            # 日均被挡 min/日

# 40 m 数组放大到 8.6 m 帧对齐全图幅（双线性，供 imshow 叠加）
def pad_full(a):
    im = Image.fromarray(a.astype(np.float32))
    im = im.resize((DEM.shape[1], DEM.shape[0]), Image.BILINEAR)
    return np.asarray(im)

sol_full = pad_full(sol_yr)
flat_full = pad_full(flat_yr)
dayl_full = pad_full(dayl_yr)
block_full = pad_full(block_daily)
loss_pct = (flat_yr - sol_yr) / flat_yr * 100
loss_full = pad_full(loss_pct)

# ---------- 样本像素 ----------
def nearest(mask, lon, lat):
    ys, xs = np.where(mask)
    if len(ys) == 0:
        return town
    x0, y0 = lonlat_xy(lon, lat)
    # 40m 像素坐标换算
    c0 = (lon - LON0) / (LON1 - LON0) * Wd
    r0 = (LAT1 - lat) / (LAT1 - LAT0) * H
    d = (ys - r0) ** 2 + (xs - c0) ** 2
    i = int(np.argmin(d))
    return int(ys[i]), int(xs[i])

mask_e = (aspect40 > 60) & (aspect40 < 120) & (slope40 > 8) & (slope40 < 25) & (z40 > 1700) & (z40 < 2050)
mask_w = (aspect40 > 240) & (aspect40 < 300) & (slope40 > 8) & (slope40 < 25) & (z40 > 1700) & (z40 < 2050)
mask_v = (z40 < 1605) & (slope40 < 12)
P_e = nearest(mask_e, 100.53, 25.66)
P_w = nearest(mask_w, 100.49, 25.66)
P_v = nearest(mask_v, 100.4926, 25.6764)
print("samples town", town, "E", P_e, "W", P_w, "V", P_v)

# ---------- 统计底数 ----------
valley = z40 < 1630
shadow = sol_yr < np.percentile(sol_yr, 5)
stats = {
    "sol_mean": round(float(sol_yr.mean()), 1),
    "sol_max": round(float(sol_yr.max()), 1),
    "sol_p1": round(float(np.percentile(sol_yr, 1)), 1),
    "sol_valley": round(float(sol_yr[valley].mean()), 1),
    "sol_shadow": round(float(sol_yr[shadow].mean()), 1),
    "sol_town": round(float(sol_yr[town]), 1),
    "flat_mean": round(float(flat_yr.mean()), 1),
    "dayl_mean": round(float(dayl_yr.mean()), 0),
    "dayl_min": round(float(np.percentile(dayl_yr, 1)), 0),
    "dayl_max": round(float(dayl_yr.max()), 0),
    "block_town": round(float(block_daily[town]), 1),
    "block_E": round(float(block_daily[P_e]), 1),
    "block_W": round(float(block_daily[P_w]), 1),
    "block_V": round(float(block_daily[P_v]), 1),
    "block_town_djf": round(float(np.mean([block_m[11][town], block_m[0][town], block_m[1][town]])), 1),
    "block_V_djf": round(float(np.mean([block_m[11][P_v], block_m[0][P_v], block_m[1][P_v]])), 1),
    "loss_lt1": round(float((loss_pct < 1).mean() * 100), 1),
    "loss_1_5": round(float(((loss_pct >= 1) & (loss_pct < 5)).mean() * 100), 1),
    "loss_5_10": round(float(((loss_pct >= 5) & (loss_pct < 10)).mean() * 100), 1),
    "loss_10_15": round(float(((loss_pct >= 10) & (loss_pct < 15)).mean() * 100), 1),
    "loss_gt15": round(float((loss_pct >= 15).mean() * 100), 1),
}

# ERA5 月短波（kWh/m²）
era5_m = np.array([sw_d[mo_d == m].sum() / len(set(yr_d[mo_d == m])) / 3.6 for m in range(1, 13)])
# 模型晴空月值（镇址水平开阔）
model_m = np.array([flat_m[m][town] * DAYS[m] / 1000.0 for m in range(12)])
k_m = era5_m / model_m
k_year = float(era5_m.sum() / model_m.sum())
stats["era5_annual_kwh"] = round(float(era5_m.sum()), 1)
stats["model_annual_town"] = round(float(model_m.sum()), 1)
stats["k_year"] = round(k_year, 3)
stats["k_month"] = [round(float(x), 3) for x in k_m]
stats["era5_month"] = [round(float(x), 1) for x in era5_m]
stats["model_month"] = [round(float(x), 1) for x in model_m]
# 校准后年辐射（地形口径 × 全年折减系数）
sol_cal = sol_yr * k_year
stats["sol_cal_mean"] = round(float(sol_cal.mean()), 1)
stats["sol_cal_town"] = round(float(sol_cal[town]), 1)
stats["sol_cal_valley"] = round(float(sol_cal[valley].mean()), 1)

print("STATS", json.dumps(stats, ensure_ascii=False))

# 地名标注白名单（落在图幅内的关键居民点）
KEY_PLACES = ["宾居镇", "康家河", "乌龙坝村", "干海子", "白土坡", "小石桥", "三洞岗", "大箐",
              "李子园", "华侨社区", "上杨柳村", "河底"]
def label_places(ax, fs=6.6, dy=0.0):
    for p in PLACES:
        if p["name"] not in KEY_PLACES:
            continue
        x, y = lonlat_xy(p["lon"], p["lat"])
        if not (0 <= x <= EXT_X and 0 <= y <= EXT_Y):
            continue
        ax.plot(x, y, "o", ms=2.6, color=INK, zorder=7)
        ax.text(x, y + EXT_Y * 0.012 + dy, p["name"], fontsize=fs, color=INK,
                ha="center", va="bottom", zorder=8,
                bbox=dict(fc="white", ec="none", alpha=0.62, pad=0.6))

def draw_water(ax, color="#7fa8b4", lw=1.1):
    for w in WATER:
        pts = w.get("pts") or []
        if len(pts) < 2:
            continue
        xs = [lonlat_xy(p[0], p[1])[0] for p in pts]
        ys = [lonlat_xy(p[0], p[1])[1] for p in pts]
        ax.plot(xs, ys, color=color, lw=lw, alpha=0.8, zorder=4)

# ============ l1 年总辐射（晴空地形口径）============
fig, ax = canvas(7.2)
cmap = LinearSegmentedColormap.from_list("sol", ["#5b7fa6", "#8fb8c9", "#cfe0c3", "#f0e6a2", "#e8b96a", "#c47a4f"])
levels = [1500, 1650, 1800, 1900, 2000, 2100, 2200, 2400]
norm = BoundaryNorm(levels, cmap.N)
ax.imshow(sol_full, cmap=cmap, norm=norm, extent=[0, EXT_X, 0, EXT_Y])
hs = hillshade(DEM, az=315, alt=38, ve=2.2)
ax.imshow(hs, cmap="gray", alpha=0.30, extent=[0, EXT_X, 0, EXT_Y])
draw_water(ax)
label_places(ax)
ornament(ax)
cax = fig.add_axes([0.46, 0.108, 0.40, 0.014])
cb = fig.colorbar(plt.cm.ScalarMappable(norm=plt.Normalize(1500, 2400), cmap=cmap), cax=cax, orientation="horizontal")
cb.set_label("年总辐射 kWh/m²（晴空 · 地形遮挡后）", fontsize=6.8, color=INK)
cb.ax.tick_params(labelsize=6.2, colors=INK, length=2); cb.outline.set_linewidth(.4)
save(fig, "l1-nian-fushe", quality=70, maxw=1300)

# ============ l2 冬至 / 夏至可照时数 ============
def day_hours(month_idx):
    out = np.zeros(z40.shape)
    n = MID[month_idx]
    for hour in hours:
        alt, az = sun_pos(n, hour)
        if alt <= 0:
            continue
        ai = int(round(az / AZ_STEP)) % NAZ
        vis = alt > HOR[ai]
        out += vis * DT
    return out

h_jan = day_hours(0)
h_jul = day_hours(6)
fig = plt.figure(figsize=(7.4, 3.9), dpi=210)
for k, (hh, title) in enumerate([(h_jan, "1 月 15 日（冬至前后）"), (h_jul, "7 月 15 日（夏至前后）")]):
    ax = fig.add_axes([0.03 + k * 0.5, 0.06, 0.44, 0.86])
    ax.imshow(pad_full(hh), cmap="YlOrBr", vmin=0, vmax=11, extent=[0, EXT_X, 0, EXT_Y])
    ax.imshow(DEM, cmap="gray", alpha=0.18, extent=[0, EXT_X, 0, EXT_Y])
    ax.set_title(title, fontsize=8.6, color=INK)
    ax.set_xticks([]); ax.set_yticks([])
    for s in ax.spines.values(): s.set_color("#d8d0c5")
cax = fig.add_axes([0.30, 0.02, 0.40, 0.014])
cb = fig.colorbar(plt.cm.ScalarMappable(norm=plt.Normalize(0, 11), cmap="YlOrBr"), cax=cax, orientation="horizontal")
cb.set_label("当日可照时数 h", fontsize=6.8, color=INK)
cb.ax.tick_params(labelsize=6.2, colors=INK, length=2); cb.outline.set_linewidth(.4)
save(fig, "l2-dong-xia-zhaoshi", maxw=1500)

# ============ l3 被山挡住的分钟 ============
fig = plt.figure(figsize=(7.4, 3.9), dpi=210)
ax = fig.add_axes([0.085, 0.13, 0.42, 0.78])
px = np.arange(1, 13)
series = [("坝区（集镇）", town, "#b4573f", "o"),
          ("东坡", P_e, "#3f7d5c", "s"),
          ("西坡", P_w, "#4a7f96", "^"),
          ("沟底", P_v, "#6d5c4a", "d")]
for name, p, c, mk_ in series:
    vals = [block_m[m][p] for m in range(12)]
    ax.plot(px, vals, color=c, lw=1.8, marker=mk_, ms=4, label=name)
ax.set_xticks(px); ax.set_xticklabels([f"{i}" for i in px], fontsize=7)
ax.set_ylabel("当日被挡 min", fontsize=8.5, color=INK)
ax.tick_params(colors=INK, labelsize=7)
ax.legend(fontsize=7, frameon=False, loc="upper left")
ax.set_title("逐月日出后被山地遮挡分钟数（代表日）", fontsize=8.6, color=INK)
for s in ["top", "right"]: ax.spines[s].set_visible(False)

ax2 = fig.add_axes([0.56, 0.06, 0.42, 0.86])
cmap2 = LinearSegmentedColormap.from_list("blk", ["#faf8f4", "#e8c9a0", "#c47a4f", "#7a3b28"])
ax2.imshow(block_full, cmap=cmap2, vmin=0, vmax=60, extent=[0, EXT_X, 0, EXT_Y])
ax2.imshow(DEM, cmap="gray", alpha=0.16, extent=[0, EXT_X, 0, EXT_Y])
label_places(ax2, fs=6.0)
ax2.set_title("年均被挡分钟数（日均 min/日）", fontsize=8.6, color=INK)
ax2.set_xticks([]); ax2.set_yticks([])
for s in ax2.spines.values(): s.set_color("#d8d0c5")
cax = fig.add_axes([0.60, 0.02, 0.30, 0.014])
cb = fig.colorbar(plt.cm.ScalarMappable(norm=plt.Normalize(0, 60), cmap=cmap2), cax=cax, orientation="horizontal")
cb.set_label("min/日（年均）", fontsize=6.8, color=INK)
cb.ax.tick_params(labelsize=6.2, colors=INK, length=2); cb.outline.set_linewidth(.4)
save(fig, "l3-richi-beidang", maxw=1500)

# ============ l4 坡向 × 辐射 ============
bins = np.arange(0, 361, 45)
# 主引擎坡向约定：物理方位 = (坡向 + 180) % 360，标签按物理方向排
labels8 = ["南", "西南", "西", "西北", "北", "东北", "东", "东南"]
solar_aspect = []
for i in range(8):
    m = (aspect40 >= bins[i]) & (aspect40 < bins[i + 1])
    solar_aspect.append(float(sol_yr[m].mean()) if m.any() else np.nan)
solar_aspect = np.array(solar_aspect)
flat_ref = float(flat_yr.mean())
ratio = solar_aspect / flat_ref * 100
iS, iN = 0, 4   # 物理南坡 / 物理北坡
stats["aspect_solar"] = [round(float(x), 1) for x in solar_aspect]
stats["aspect_ratio"] = [round(float(x), 1) for x in ratio]
stats["N_S_diff_pct"] = round(float((solar_aspect[iS] - solar_aspect[iN]) / solar_aspect[iN] * 100), 1)

fig = plt.figure(figsize=(7.2, 3.9), dpi=210)
ax = fig.add_axes([0.09, 0.16, 0.86, 0.72])
cols = ["#c47a4f" if i in (0, 1, 6, 7) else ("#4a7f96" if i in (3, 4, 5) else "#8a7a68") for i in range(8)]
ax.bar(range(8), solar_aspect, color=cols, edgecolor=INK, lw=.4)
for i, v in enumerate(solar_aspect):
    ax.text(i, v + 18, f"{v:.0f}\n({ratio[i]:.0f}%)", ha="center", fontsize=7, color=INK)
ax.set_xticks(range(8)); ax.set_xticklabels(labels8, fontsize=8)
ax.set_ylabel("年辐射 kWh/m²（晴空地形口径）", fontsize=8.5, color=INK)
ax.set_ylim(0, solar_aspect.max() * 1.18)
ax.axhline(flat_ref, color=MUT, ls="--", lw=1)
ax.text(7.4, flat_ref + 12, f"水平开阔 {flat_ref:.0f}", fontsize=6.8, color=MUT, ha="right")
ax.tick_params(colors=INK, labelsize=7.5)
for s in ["top", "right"]: ax.spines[s].set_visible(False)
ax.set_title("八向坡向年均辐射与水平开阔值之比", fontsize=8.6, color=INK)
save(fig, "l4-poxiang-fushe")

# ============ l5 地形遮挡损失 ============
fig, ax = canvas(7.2)
cmap5 = LinearSegmentedColormap.from_list("loss", ["#f3ede3", "#e8c9a0", "#d99a63", "#b4573f", "#6d2f22"])
ax.imshow(loss_full, cmap=cmap5, vmin=0, vmax=25, extent=[0, EXT_X, 0, EXT_Y])
ax.imshow(DEM, cmap="gray", alpha=0.18, extent=[0, EXT_X, 0, EXT_Y])
draw_water(ax); label_places(ax)
ornament(ax)
cax = fig.add_axes([0.46, 0.108, 0.40, 0.014])
cb = fig.colorbar(plt.cm.ScalarMappable(norm=plt.Normalize(0, 25), cmap=cmap5), cax=cax, orientation="horizontal")
cb.set_label("地形遮挡损失 %（水平开阔晴空 − 实际坡面）/ 水平开阔", fontsize=6.6, color=INK)
cb.ax.tick_params(labelsize=6.2, colors=INK, length=2); cb.outline.set_linewidth(.4)
save(fig, "l5-zhe-dansunshi", quality=78)

# ============ l6 校准：模型晴空 vs ERA5 实测 ============
fig = plt.figure(figsize=(7.2, 3.9), dpi=210)
ax = fig.add_axes([0.09, 0.16, 0.55, 0.72])
x = np.arange(1, 13)
ax.bar(x - 0.2, model_m, width=0.38, color="#cdb9a5", label="模型晴空（镇址水平）", edgecolor=INK, lw=.3)
ax.bar(x + 0.2, era5_m, width=0.38, color="#4a7f96", label="ERA5 实测短波", edgecolor=INK, lw=.3)
ax.set_xticks(x); ax.set_xticklabels([f"{i}月" for i in x], fontsize=7)
ax.set_ylabel("月辐射 kWh/m²", fontsize=8.5, color=INK)
ax.tick_params(colors=INK, labelsize=7)
ax.legend(fontsize=7, frameon=False, loc="upper right")
ax2 = ax.twinx()
ax2.plot(x, k_m, color="#b4573f", lw=1.8, marker="o", ms=4, label="折减系数 k")
ax2.set_ylabel("k = ERA5 / 模型", fontsize=8.5, color="#b4573f")
ax2.tick_params(colors="#b4573f", labelsize=7)
ax2.set_ylim(0.5, 1.15)
for s in ["top"]: ax.spines[s].set_visible(False); ax2.spines[s].set_visible(False)
ax.set_title("逐月晴空模型与 ERA5 实测短波对照", fontsize=8.6, color=INK)

axb = fig.add_axes([0.70, 0.16, 0.26, 0.72])
axb.imshow(pad_full(sol_cal), cmap=cmap, vmin=1200, vmax=2000, extent=[0, EXT_X, 0, EXT_Y])
axb.imshow(DEM, cmap="gray", alpha=0.18, extent=[0, EXT_X, 0, EXT_Y])
axb.set_title(f"校准后年辐射（k={k_year:.2f}）", fontsize=8.2, color=INK)
axb.set_xticks([]); axb.set_yticks([])
for s in axb.spines.values(): s.set_color("#d8d0c5")
save(fig, "l6-jiaozhun", maxw=1500)

# ============ l7 最佳倾角与发电 ============
def annual_on_plane(pix, tilt_deg, az_phys):
    """az_phys 为物理方位（0=北 90=东 180=南 270=西）；法向量口径与主引擎一致。"""
    r, c = pix
    sl0 = math.radians(tilt_deg); ap0 = math.radians((az_phys + 180) % 360)
    nxp = -math.sin(sl0) * math.sin(ap0); nyp = -math.sin(sl0) * math.cos(ap0); nzp = math.cos(sl0)
    total = 0.0
    for m in range(12):
        n = MID[m]
        for hour in hours:
            alt, az = sun_pos(n, hour)
            if alt <= 0: continue
            ar = math.radians(alt); azr = math.radians(az)
            sx_, sy_, sz_ = math.cos(ar) * math.sin(azr), math.cos(ar) * math.cos(azr), math.sin(ar)
            am = 1.0 / max(math.sin(ar), 0.08)
            tau = 0.75 ** (am ** 0.678)
            G0 = 1050.0 * (1 + 0.033 * math.cos(2 * math.pi * n / 365))
            vis = alt > HOR[int(round(az / AZ_STEP)) % NAZ][r, c]
            cosi = nxp * sx_ + nyp * sy_ + nzp * sz_
            Gb = G0 * tau * max(cosi, 0) * vis
            Gdh = G0 * 0.14 * 0.85
            Gh = G0 * tau * math.sin(ar) + Gdh
            Gd = Gdh * (1 + math.cos(sl0)) / 2
            Gr = 0.20 * Gh * (1 - math.cos(sl0)) / 2
            total += (Gb + Gd + Gr) * DT * DAYS[m]
    return total / 1000.0  # kWh/m²

P_2000 = nearest((z40 > 1950) & (z40 < 2050) & (slope40 < 18), 100.50, 25.62)
tilts = np.arange(0, 61, 1)
def opt_tilt(pix):
    vals = [annual_on_plane(pix, float(t), 180) for t in tilts]
    i = int(np.argmax(vals))
    return float(tilts[i]), vals, float(vals[i])

t_town, v_town, y_town = opt_tilt(town)
t_2k, v_2k, y_2k = opt_tilt(P_2000)
# 东西向（按各自最佳倾角）
e_town = annual_on_plane(town, t_town, 90)
w_town = annual_on_plane(town, t_town, 270)
e_2k = annual_on_plane(P_2000, t_2k, 90)
w_2k = annual_on_plane(P_2000, t_2k, 270)
PR = 0.80
stats["tilt_town"] = round(t_town, 1)
stats["tilt_2000"] = round(t_2k, 1)
stats["yield_town_south"] = round(y_town * k_year * PR, 1)
stats["yield_2000_south"] = round(y_2k * k_year * PR, 1)
stats["yield_town_E"] = round(e_town * k_year * PR, 1)
stats["yield_town_W"] = round(w_town * k_year * PR, 1)
stats["yield_2000_E"] = round(e_2k * k_year * PR, 1)
stats["yield_2000_W"] = round(w_2k * k_year * PR, 1)
stats["loss_EW_town_pct"] = round(float((1 - (e_town + w_town) / 2 / y_town) * 100), 1)
stats["P_2000"] = list(P_2000)

fig = plt.figure(figsize=(7.2, 3.9), dpi=210)
ax = fig.add_axes([0.09, 0.16, 0.86, 0.72])
ax.plot(tilts, v_town, color="#b4573f", lw=1.9, label=f"坝区集镇（最佳 {t_town:.0f}°）")
ax.plot(tilts, v_2k, color="#3f7d5c", lw=1.9, label=f"2000 m 坡地（最佳 {t_2k:.0f}°）")
ax.axvline(t_town, color="#b4573f", ls=":", lw=.8)
ax.axvline(t_2k, color="#3f7d5c", ls=":", lw=.8)
ax.set_xlabel("倾角 °（朝南）", fontsize=8.5, color=INK)
ax.set_ylabel("年接收 kWh/m²（晴空地形口径）", fontsize=8.5, color=INK)
ax.tick_params(colors=INK, labelsize=7)
ax.legend(fontsize=7, frameon=False)
for s in ["top", "right"]: ax.spines[s].set_visible(False)
ax.set_title("最佳倾角搜索：年接收量随倾角变化（1° 步长）", fontsize=8.6, color=INK)
save(fig, "l7-jiaojian-fadian")

# ============ l8 晾晒与蒸发 ============
# 可晒日：降水 <1 mm 且日均相对湿度 <80% 且日最高 ≥15 ℃
dry_m = []; rh_m = []; et0_m = []; tmax_m = []
for m in range(1, 13):
    k = mo_d == m
    dry = ((pr_d[k] < 1) & (rh_d[k] < 80) & (tmax_d[k] >= 15)).mean() * 30.4
    dry_m.append(float(dry))
    rh_m.append(float(rh_d[k].mean()))
    et0_m.append(float(et0_d[k].sum() / len(set(yr_d[k]))))
    tmax_m.append(float(tmax_d[k].mean()))
stats["dry_days_year"] = round(float(sum(dry_m)), 1)
stats["dry_days_month"] = [round(x, 1) for x in dry_m]
stats["et0_month"] = [round(x, 1) for x in et0_m]

fig = plt.figure(figsize=(7.4, 3.9), dpi=210)
ax = fig.add_axes([0.085, 0.16, 0.55, 0.72])
x = np.arange(1, 13)
ax.bar(x - 0.2, et0_m, width=0.38, color="#8fb8c9", label="月参考蒸散 ET0 mm", edgecolor=INK, lw=.3)
ax.bar(x + 0.2, dry_m, width=0.38, color="#e8b96a", label="可晒日数", edgecolor=INK, lw=.3)
ax.set_xticks(x); ax.set_xticklabels([f"{i}月" for i in x], fontsize=7)
ax.set_ylabel("mm / 天", fontsize=8.5, color=INK)
ax.tick_params(colors=INK, labelsize=7)
ax.legend(fontsize=7, frameon=False, loc="upper left")
ax2 = ax.twinx()
ax2.plot(x, rh_m, color="#6d5c4a", lw=1.6, marker="o", ms=3.6)
ax2.set_ylabel("平均相对湿度 %", fontsize=8.5, color="#6d5c4a")
ax2.tick_params(colors="#6d5c4a", labelsize=7)
for s in ["top"]: ax.spines[s].set_visible(False); ax2.spines[s].set_visible(False)
ax.set_title("逐月蒸散、可晒日数与湿度", fontsize=8.6, color=INK)

# 晒场适宜度：辐射高 + 坡缓
rad_p = (sol_yr - sol_yr.min()) / (sol_yr.max() - sol_yr.min())
gentle = np.clip(1 - slope40 / 25, 0, 1)
suit = rad_p * 0.65 + gentle * 0.35
suit[(slope40 > 18) | (z40 > 2200)] = np.nan
axb = fig.add_axes([0.70, 0.16, 0.26, 0.72])
axb.imshow(pad_full(suit), cmap="YlGn", vmin=0.2, vmax=1, extent=[0, EXT_X, 0, EXT_Y])
axb.imshow(DEM, cmap="gray", alpha=0.16, extent=[0, EXT_X, 0, EXT_Y])
draw_water(axb)
axb.set_title("晒场/晾房适宜度（坡缓+光足）", fontsize=8.2, color=INK)
axb.set_xticks([]); axb.set_yticks([])
for s in axb.spines.values(): s.set_color("#d8d0c5")
save(fig, "l8-liangshai-zhengfa", maxw=1500)

# ============ 固定点取数口子（供第七部综合矩阵）============
SPOT_DEFS = [
    ("P1", 100.5164, 25.6898),
    ("P2", 100.4926, 25.6764),
    ("P3", 100.4700, 25.6600),
    ("P4", 100.4401, 25.6450),
    ("P5", 100.4564, 25.6303),
]
spots = {"vol": "4", "points": []}
for sid, lon, lat in SPOT_DEFS:
    c = int(round((lon - LON0) / (LON1 - LON0) * Wd))
    r = int(round((LAT1 - lat) / (LAT1 - LAT0) * H))
    c = min(max(c, 0), Wd - 1); r = min(max(r, 0), H - 1)
    djf = float(np.mean([block_m[11][r, c], block_m[0][r, c], block_m[1][r, c]]))
    spots["points"].append({
        "id": sid, "lon": lon, "lat": lat,
        "elev_m": round(float(z40[r, c]), 1),
        "slope_deg": round(float(slope40[r, c]), 1),
        "aspect_deg": round(float(aspect40[r, c]), 1),
        "rad_kwh_m2_yr": round(float(sol_yr[r, c]), 1),
        "rad_cal_kwh_m2_yr": round(float(sol_cal[r, c]), 1),
        "sunrise_block_min_mean": round(float(block_daily[r, c]), 1),
        "sunrise_block_min_djf": round(djf, 1),
        "daylight_h_yr": round(float(dayl_yr[r, c]), 0),
        "pct_of_flat": round(float(sol_yr[r, c] / flat_yr[r, c] * 100), 1),
    })
json.dump(spots, open(os.path.join(VOL, "spots.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)

# 供第七部叠加的网格（与 z40 同形 460×433，行 0 在北，cs 43.06 m；缺测 -1）
def _f32(a):
    return np.where(np.isnan(a), -1.0, a).astype(np.float32)
np.save(os.path.join(VOL, "rad_cal.npy"), _f32(sol_cal))
np.save(os.path.join(VOL, "rad_sky.npy"), _f32(sol_yr))
np.save(os.path.join(VOL, "sunrise_block.npy"), _f32(block_daily))

json.dump(stats, open(os.path.join(VOL, "stats4.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("DONE", json.dumps(stats, ensure_ascii=False))
print("SPOTS", json.dumps(spots, ensure_ascii=False))
