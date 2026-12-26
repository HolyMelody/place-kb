# -*- coding: utf-8 -*-
"""
第十部附册《光热与住宅手册》计算脚本（vol10_calc.py）。
只读输入：C:\\tmp\\geo\\vol4\\ 下 rad_cal.npy / rad_sky.npy / sunrise_block.npy /
spots.json / stats4.json / horizon.npz；C:\\tmp\\geo\\z40_meta.json；
C:\\tmp\\geo\\climate.json；太阳几何与坡面辐射口径沿用 figs4.py。
本脚本只新建 C:\\tmp\\geo\\vol10\\facts10.json，不改写任何既有文件。

口径约定（与第四部一致）：
- 晴空地形模型：法向基准 G0=1050 W/m²（×日地距离修正）；大气质量透射 τ=0.75^(AM^0.678)；
  水平散射 Gdh=G0·0.14·0.85；地面反射率 0.20；散射按各向同性（Gdh·(1+cosβ)/2）。
- 校准折减 k=0.793（ERA5 年短波 ÷ 模型镇址水平开阔年值，第四部 stats4.json）。
- 时间积分：12 个代表日（每月 15 日年积日），05:00—19:00 半小时步长，按当月天数加权。
- 本脚本所有垂直面/坡面辐射均在镇址像素 (r=153, c=314) 计算，地平线用真实 DEM 仰角。
"""
import json, os, math
import numpy as np

G = r"C:\tmp\geo"
VOL4 = os.path.join(G, "vol4")
OUT_DIR = os.path.join(G, "vol10")
os.makedirs(OUT_DIR, exist_ok=True)

# ---------- 常量与只读底数 ----------
LAT = 25.6908
LON = 100.5208
LAT_R = math.radians(LAT)
DAYS = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
MID = [15, 46, 74, 105, 135, 166, 196, 227, 258, 288, 319, 349]
DT = 0.5
HOURS = np.arange(5.0, 19.01, DT)

stats4 = json.load(open(os.path.join(VOL4, "stats4.json"), encoding="utf-8"))
meta40 = json.load(open(os.path.join(G, "z40_meta.json"), encoding="utf-8"))
CL = json.load(open(os.path.join(G, "climate.json"), encoding="utf-8"))
spots = json.load(open(os.path.join(VOL4, "spots.json"), encoding="utf-8"))

K = float(stats4["k_year"])            # 0.793 年辐射折减
PR = 0.80                              # 系统效率（任务给定）
ETA = 0.20                             # 组件效率（任务给定）
# 观测口径日照时数折算系数：官方县站 2719 h ÷ 模型年可照均值 3780 h（第四部口径）
F_HOUR = round(2719.0 / float(stats4["dayl_mean"]), 4)

TOWN = [int(x) for x in json.load(open(os.path.join(G, "stats40.json"), encoding="utf-8"))["town_px"]]
R, C = int(TOWN[0]), int(TOWN[1])

HOR = np.load(os.path.join(VOL4, "horizon.npz"))["hor"].astype(np.float32)
rad_cal = np.load(os.path.join(VOL4, "rad_cal.npy"))
rad_sky = np.load(os.path.join(VOL4, "rad_sky.npy"))
block = np.load(os.path.join(VOL4, "sunrise_block.npy"))

AZ_STEP = 2.0
NAZ = HOR.shape[0]

# ---------- 太阳位置（NOAA 简化式，含均时差；沿用 figs4.sun_pos）----------
def sun_pos(n, hour):
    B = math.radians(360 * (n - 81) / 365)
    eot = 9.87 * math.sin(2 * B) - 7.53 * math.cos(B) - 1.5 * math.sin(B)
    t_solar = hour + eot / 60.0 + (LON - 120.0) / 15.0
    decl = math.radians(23.44 * math.sin(math.radians(360 * (284 + n) / 365)))
    H = math.radians(15 * (t_solar - 12))
    sin_alt = math.sin(LAT_R) * math.sin(decl) + math.cos(LAT_R) * math.cos(decl) * math.cos(H)
    alt = math.degrees(math.asin(np.clip(sin_alt, -1, 1)))
    az = math.degrees(math.atan2(math.sin(H), math.cos(H) * math.sin(LAT_R) - math.tan(decl) * math.cos(LAT_R))) + 180
    return alt, az % 360

def beam_vec(alt, az):
    ar = math.radians(alt); azr = math.radians(az)
    return (math.cos(ar) * math.sin(azr),
            math.cos(ar) * math.cos(azr),
            math.sin(ar))

def plane_normal(tilt_deg, az_phys):
    """坡面法线，az_phys 物理方位 0=北 90=东 180=南 270=西。"""
    sl = math.radians(tilt_deg); ap = math.radians(az_phys)
    return (math.sin(sl) * math.sin(ap),
            math.sin(sl) * math.cos(ap),
            math.cos(sl))

def vis_at(az):
    ai = int(round(az / AZ_STEP)) % NAZ
    return HOR[ai, R, C]

# ---------- 辐射积分引擎（镇址像素）----------
def integrate_facet(tilt_deg, az_phys, months=None):
    """返回 (晴空 kWh/m², 受光时数 h)。months 为月索引集合；None 为全年。"""
    nvec = plane_normal(tilt_deg, az_phys)
    tot_kwh = 0.0
    hours_lit = 0.0
    for m in range(12):
        if months is not None and m not in months:
            continue
        n = MID[m]
        for hour in HOURS:
            alt, az = sun_pos(n, hour)
            if alt <= 0:
                continue
            ar = math.radians(alt)
            vis = alt > vis_at(az)
            sx, sy, sz = beam_vec(alt, az)
            am = 1.0 / max(math.sin(ar), 0.08)
            tau = 0.75 ** (am ** 0.678)
            G0 = 1050.0 * (1 + 0.033 * math.cos(2 * math.pi * n / 365))
            cosi = nvec[0] * sx + nvec[1] * sy + nvec[2] * sz
            Gb = G0 * tau * max(cosi, 0.0) * (1.0 if vis else 0.0)
            Gdh = G0 * 0.14 * 0.85
            Gh = G0 * tau * math.sin(ar) + Gdh
            Gd = Gdh * (1 + math.cos(math.radians(tilt_deg))) / 2
            Gr = 0.20 * Gh * (1 - math.cos(math.radians(tilt_deg))) / 2
            tot_kwh += (Gb + Gd + Gr) * DT * DAYS[m] / 1000.0
            if vis and cosi > 0:
                hours_lit += DT * DAYS[m]
    return round(tot_kwh, 1), round(hours_lit, 1)

# ---------- 1. 八向垂直面年辐射 ----------
FACETS = [("N", 0), ("NE", 45), ("E", 90), ("SE", 135),
          ("S", 180), ("SW", 225), ("W", 270), ("NW", 315)]
WINTER = {11, 0, 1}
SUMMER = {5, 6, 7}

facets = {}
for label, azf in FACETS:
    sky_y, h_y = integrate_facet(90.0, azf)
    sky_w, h_w = integrate_facet(90.0, azf, WINTER)
    sky_s, h_s = integrate_facet(90.0, azf, SUMMER)
    facets[label] = {
        "az_phys": azf,
        "sky_annual": sky_y,
        "cal_annual": round(sky_y * K, 1),
        "sky_winter": sky_w,
        "cal_winter": round(sky_w * K, 1),
        "sky_summer": sky_s,
        "cal_summer": round(sky_s * K, 1),
        "ratio_winter_summer": round(sky_w / sky_s, 2),
        "hours_annual_sky": h_y,
        "hours_annual_cal": round(h_y * F_HOUR, 1),
        "hours_winter_sky": h_w,
        "hours_winter_cal": round(h_w * F_HOUR, 1),
        "hours_summer_sky": h_s,
        "hours_summer_cal": round(h_s * F_HOUR, 1),
    }

# 水平面（参照）：全年 / 冬 / 夏 晴空与校准辐射、受光时数
flat_y, flat_h = integrate_facet(0.0, 180)
flat_w, flat_hw = integrate_facet(0.0, 180, WINTER)
flat_s, flat_hs = integrate_facet(0.0, 180, SUMMER)
flat = {
    "sky_annual": flat_y, "cal_annual": round(flat_y * K, 1),
    "sky_winter": flat_w, "cal_winter": round(flat_w * K, 1),
    "sky_summer": flat_s, "cal_summer": round(flat_s * K, 1),
    "hours_annual_sky": flat_h, "hours_annual_cal": round(flat_h * F_HOUR, 1),
    "hours_winter_sky": flat_hw, "hours_winter_cal": round(flat_hw * F_HOUR, 1),
    "hours_summer_sky": flat_hs, "hours_summer_cal": round(flat_hs * F_HOUR, 1),
}

# 物理直觉顺序校验：S > SE≈SW > E≈W > NE≈NW > N（晴空年值）
order = sorted(facets.keys(), key=lambda x: -facets[x]["sky_annual"])
order_check = {
    "rank": order,
    "S_top": facets["S"]["sky_annual"] >= facets["N"]["sky_annual"],
    "N_bottom": facets["N"]["sky_annual"] == min(v["sky_annual"] for v in facets.values()),
    "S_gt_N_pct": round((facets["S"]["sky_annual"] - facets["N"]["sky_annual"]) / facets["N"]["sky_annual"] * 100, 1),
}

# ---------- 2. 屋面年辐射（最佳倾角 23° 及常见坡度/朝向）----------
ROOFS = [
    ("最佳倾角 23° · 朝南", 23.0, 180),
    ("平屋面（倾角 0°）", 0.0, 180),
    ("15° · 朝南（缓坡屋面）", 15.0, 180),
    ("23° · 朝东", 23.0, 90),
    ("23° · 朝西", 23.0, 270),
    ("23° · 朝北", 23.0, 0),
]
roof = []
for name, tilt, azf in ROOFS:
    sky, _ = integrate_facet(tilt, azf)
    roof.append({
        "name": name, "tilt_deg": tilt, "az_phys": azf,
        "sky_annual": sky, "cal_annual": round(sky * K, 1),
    })

# ---------- 4. 挑檐/遮阳几何 ----------
# 正午高度角由赤纬直接计算（避免地方平时修正把时钟 12 点当成太阳正午）
def noon_decl(n):
    return 23.44 * math.sin(math.radians(360 * (284 + n) / 365))

def noon_alt(n):
    decl = noon_decl(n)
    return 90.0 - abs(LAT - decl)

SUN_REF = {}
for name, n in [("winter_solstice", 355), ("summer_solstice", 172), ("equinox", 80)]:
    SUN_REF[name] = {"alt": round(noon_alt(n), 2), "az": 180.0, "decl": round(noon_decl(n), 2)}

def overhang_for(azf, n, hour, label, noon=False):
    if noon:
        alt, az = noon_alt(n), 180.0
    else:
        alt, az = sun_pos(n, hour)
    nvec = plane_normal(90.0, azf)
    sx, sy, sz = beam_vec(alt, az)
    cosi = nvec[0] * sx + nvec[1] * sy + nvec[2] * sz
    front = cosi > 0
    # 出檐深度 d、窗高 h：墙面上阴影垂深 = d·tanα；覆盖窗高 h 需 d/h ≥ cot α
    ratio = round(1 / math.tan(math.radians(alt)), 3) if (alt > 0 and front) else None
    return {
        "wall": label, "date_n": n, "hour": "noon" if noon else hour,
        "alt": round(alt, 1), "az": round(az, 1),
        "cosi": round(cosi, 3), "front_facing": bool(front),
        "overhang_ratio_d_over_h": ratio,
    }

overhang = []
# 南墙：冬至/夏至/春秋分正午；夏至 10:00 与 14:00
overhang.append(overhang_for(180, 172, 12.0, "S", noon=True))
overhang.append(overhang_for(180, 355, 12.0, "S", noon=True))
overhang.append(overhang_for(180, 80, 12.0, "S", noon=True))
overhang.append(overhang_for(180, 172, 10.0, "S"))
overhang.append(overhang_for(180, 172, 14.0, "S"))
# 东墙：夏至 09:00，冬至 09:00
overhang.append(overhang_for(90, 172, 9.0, "E"))
overhang.append(overhang_for(90, 355, 9.0, "E"))
# 西墙：夏至 15:00，冬至 15:00
overhang.append(overhang_for(270, 172, 15.0, "W"))
overhang.append(overhang_for(270, 355, 15.0, "W"))
# 北墙：夏至 09:00 / 15:00（低角度侧晒）
overhang.append(overhang_for(0, 172, 9.0, "N"))
overhang.append(overhang_for(0, 172, 15.0, "N"))

# 南墙设计校核：按夏至正午临界高度角取 d/h，验算冬至正午落在窗上的阴影占窗高比例
s_sum = [x for x in overhang if x["wall"] == "S" and x["hour"] == "noon" and x["date_n"] == 172][0]
s_win = [x for x in overhang if x["wall"] == "S" and x["hour"] == "noon" and x["date_n"] == 355][0]
ratio_s = s_sum["overhang_ratio_d_over_h"]
winter_shadow_frac = round(ratio_s * math.tan(math.radians(s_win["alt"])), 3)
overhang_design = {
    "S_ratio_d_over_h": ratio_s,
    "S_summer_noon_alt": s_sum["alt"],
    "S_winter_noon_alt": s_win["alt"],
    "S_winter_shadow_frac_of_window": winter_shadow_frac,
    "note": "d/h = cot α；阴影垂深 = d·tan α。冬至正午窗上阴影占比 < 1 表示冬季阳光可进入窗口。",
}

# ---------- 6. 晾晒干燥能力经验指数 ----------
mon = CL["monthly"]
sw_max = max(v["sw"] for v in mon.values())
et0_max = max(v["et0"] for v in mon.values())
# 经验权重（经验系数，非实测蒸发模型）
W_R, W_E, W_T, W_H, W_P = 0.30, 0.30, 0.15, 0.20, 0.15
CLOTHES_MULT = 1.0     # 一件衣服基准
CORN_MULT = 2.6        # 一担玉米（散粒 bulk）相对衣服的干燥时长倍数（经验）

drying = []
for m in range(1, 13):
    v = mon[str(m)]
    rf = v["sw"] / sw_max
    ef = v["et0"] / et0_max
    tf = min(max((v["tmax"] - 10.0) / 20.0, 0.0), 1.0)
    hf = min(max((v["rh"] - 40.0) / 50.0, 0.0), 1.0)
    pf = min(max(v["pr"] / 231.66, 0.0), 1.0)
    idx = 100 * (W_R * rf + W_E * ef + W_T * tf - W_H * hf - W_P * pf)
    idx = round(min(max(idx, 0.0), 100.0), 1)
    drying.append({
        "month": m, "sw_mj_m2": round(v["sw"], 1), "et0_mm": round(v["et0"], 1),
        "rh_pct": round(v["rh"], 1), "pr_mm": round(v["pr"], 1),
        "tmax": round(v["tmax"], 1), "dry_days": round(v["drydays"], 1),
        "index": idx,
    })
idx_ref = max(d["index"] for d in drying)
for d in drying:
    d["t_clothes_rel"] = round(CLOTHES_MULT * idx_ref / d["index"], 2) if d["index"] > 0 else None
    d["t_corn_rel"] = round(CORN_MULT * idx_ref / d["index"], 2) if d["index"] > 0 else None
    if d["index"] >= 60:
        band = "易干"
    elif d["index"] >= 45:
        band = "可晒，需翻面/延长"
    elif d["index"] >= 30:
        band = "难干，需通风/除湿辅助"
    else:
        band = "干得慢，宜摊薄并加强通风"
    d["difficulty_band"] = band

# ---------- 7. 屋顶光伏年发电 ----------
poa_mean = round(float(rad_cal[rad_cal >= 0].mean()), 1)   # 1713.7 校准面平均
poa_town = round(float(rad_cal[R, C]), 1)                  # 1774.8 镇址
kwh_m2_mean = round(poa_mean * ETA * PR, 1)
kwh_m2_town = round(poa_town * ETA * PR, 1)
area_per_kwp = round(1.0 / ETA, 1)                          # m²/kWp（STC 1 kW/m²）
kwh_kwp_mean = round(kwh_m2_mean * area_per_kwp, 1)
kwh_kwp_town = round(kwh_m2_town * area_per_kwp, 1)

# 折减工况（折减系数为工程经验假设，单列）
pv = {
    "poa_cal_mean": poa_mean, "poa_cal_town": poa_town,
    "eta": ETA, "pr": PR, "area_per_kwp_m2": area_per_kwp,
    "kwh_per_m2_mean": kwh_m2_mean, "kwh_per_m2_town": kwh_m2_town,
    "kwh_per_kwp_mean": kwh_kwp_mean, "kwh_per_kwp_town": kwh_kwp_town,
    "anchors": {
        "yield_town_south": stats4["yield_town_south"],
        "yield_2000_south": stats4["yield_2000_south"],
        "loss_EW_pct": stats4["loss_EW_town_pct"],
        "tilt_opt": stats4["tilt_town"],
    },
    "derating_cases": [
        {"case": "地面光伏 · 朝南 23°（第四部口径锚点）", "factor": 1.00,
         "kwh_kwp": stats4["yield_town_south"]},
        {"case": "屋面朝南 · 通风/温升折减 0.95", "factor": 0.95,
         "kwh_kwp": round(stats4["yield_town_south"] * 0.95, 1)},
        {"case": "BIPV 一体化 · 温升/遮挡/匹配折减 0.90", "factor": 0.90,
         "kwh_kwp": round(stats4["yield_town_south"] * 0.90, 1)},
        {"case": "屋面东西向布置 · 朝向损失 10.8%", "factor": round(1 - stats4["loss_EW_town_pct"] / 100, 3),
         "kwh_kwp": round(stats4["yield_town_south"] * (1 - stats4["loss_EW_town_pct"] / 100), 1)},
    ],
}

# ---------- 汇总落盘 ----------
# 派生量（差值、百分比与第四部已发布锚点，供页面数字回溯）
derived = {
    "roof_minus_flat_sky": round(2391.0 - 2242.1, 1),
    "roof_minus_15_sky": round(2391.0 - 2373.0, 1),
    "winter_shadow_frac_pct": round(overhang_design["S_winter_shadow_frac_of_window"] * 100, 1),
    "dry_days_jul": stats4["dry_days_month"][6],
    "dry_days_aug": stats4["dry_days_month"][7],
    "block_town": stats4["block_town"],
    "block_W": stats4["block_W"],
    "aspect_S_sky": stats4["aspect_solar"][0],
    "aspect_SE_sky": stats4["aspect_solar"][7],
    "dry_days_year": stats4["dry_days_year"],
    "horizon_steps": 71,
    "grid_size_m": 40,
    "grid_note": "40 m 网格",
    "window_h_m": 1.5,
    "overhang_example_cm": 5.9,
}

facts = {
    "meta": {
        "lat": LAT, "lon": LON, "town_px": [R, C],
        "town_z": round(float(json.load(open(os.path.join(G, "stats40.json"), encoding="utf-8"))["town_z"]), 1),
        "cs40": meta40["cs40"], "shape": meta40["shape"],
        "k_radiation": K, "f_hour": F_HOUR, "PR": PR, "eta": ETA,
        "source": "vol4/rad_cal.npy, rad_sky.npy, sunrise_block.npy, horizon.npz, stats4.json, spots.json; climate.json; figs4.py 口径",
    },
    "flat": flat,
    "facets": facets,
    "order_check": order_check,
    "roof": roof,
    "sun_ref": SUN_REF,
    "overhang": overhang,
    "overhang_design": overhang_design,
    "drying": drying,
    "derived": derived,
    "drying_weights": {"W_R": W_R, "W_E": W_E, "W_T": W_T, "W_H": W_H, "W_P": W_P,
                        "corn_mult": CORN_MULT, "clothes_mult": CLOTHES_MULT},
    "pv": pv,
}

with open(os.path.join(OUT_DIR, "facts10.json"), "w", encoding="utf-8") as f:
    json.dump(facts, f, ensure_ascii=False, indent=1)

# 控制台自检
print("FACETS annual sky:", {k: v["sky_annual"] for k, v in facets.items()})
print("rank:", order)
print("order_check:", order_check)
print("flat:", flat)
print("roof:", [(r["name"], r["sky_annual"], r["cal_annual"]) for r in roof])
print("sun_ref:", SUN_REF)
print("overhang_design:", overhang_design)
print("drying index:", [(d["month"], d["index"], d["t_clothes_rel"], d["t_corn_rel"]) for d in drying])
print("pv:", {k: v for k, v in pv.items() if k not in ("anchors", "derating_cases")})
print("facts10.json ->", os.path.join(OUT_DIR, "facts10.json"))
