# -*- coding: utf-8 -*-
"""
vol12_calc.py — 12-农业手册 附册全部数字复算脚本
只读：climate_daily.json / climate.json / village_climate.json / precip_lapse.json / dem.npy
输出：C:\\tmp\\geo\\vol12\\facts12.json
口径与 08-气候手册.html 对齐：
  坝区基准 1535 m；逐日 raw tmean + lapse_correction(5.85 ℃) 订正到坝区；
  其他海拔 t(z) = t_base - 0.0065*(z-1535)；GDD10 = sum max(t-10, 0)。
"""
import json, os, math, datetime as dt
import numpy as np

BASE = r"C:\tmp\geo"
OUT_DIR = os.path.join(BASE, "vol12")
os.makedirs(OUT_DIR, exist_ok=True)

daily = json.load(open(os.path.join(BASE, "climate_daily.json"), encoding="utf-8"))["daily"]
clim = json.load(open(os.path.join(BASE, "climate.json"), encoding="utf-8"))
vill = json.load(open(os.path.join(BASE, "village_climate.json"), encoding="utf-8"))
plapse = json.load(open(os.path.join(BASE, "precip_lapse.json"), encoding="utf-8"))

time = daily["time"]
n = len(time)
dates = [dt.date.fromisoformat(s) for s in time]
year = np.array([d.year for d in dates])
months = np.array([d.month for d in dates])
ys = sorted(set(year.tolist()))

tmax = np.array(daily["temperature_2m_max"], float)
tmin = np.array(daily["temperature_2m_min"], float)
tmean_raw = np.array(daily["temperature_2m_mean"], float)
pr = np.array(daily["precipitation_sum"], float)
et0 = np.array(daily["et0_fao_evapotranspiration"], float)
rh = np.array(daily["relative_humidity_2m_mean"], float)

CORR = clim["lapse_correction"]  # 5.85
tmean_base = tmean_raw + CORR
tmax_base = tmax + CORR
tmin_base = tmin + CORR

# ---------- 海拔带定义 ----------
BANDS = [
    {"key": "baqu",  "name": "坝区",       "z": 1535, "zlabel": "1515—1540 m"},
    {"key": "banshan_low", "name": "低半山", "z": 1632, "zlabel": "1626—1632 m"},
    {"key": "banshan_high", "name": "高半山", "z": 1667, "zlabel": "1667—1689 m"},
    {"key": "wulong", "name": "乌龙坝",     "z": 2599, "zlabel": "2599 m"},
]

def band_temp(z):
    dT = 0.0065 * (z - 1535)
    return tmean_base - dT, tmax_base - dT, tmin_base - dT

def pct(x, q):
    return float(np.percentile(x, q))

# ---------- 1. 各海拔带年际指标 ----------
band_facts = {}
for b in BANDS:
    tm, tx, tn = band_temp(b["z"])
    gdd = np.array([np.maximum(tm[year == y] - 10, 0).sum() for y in ys])
    f2 = np.array([(tn[year == y] <= 2).sum() for y in ys])
    f0 = np.array([(tn[year == y] <= 0).sum() for y in ys])
    h30 = np.array([(tx[year == y] >= 30).sum() for y in ys])
    g10 = np.array([(tm[year == y] >= 10).sum() for y in ys])
    # 降水按梯度外推：P(z)=886 + slope/100*(z-1535)
    P = clim["monthly"]["1"]["pr"]  # placeholder
    Pz = plapse["valley_pr_1535"] + plapse["slope_per_100m"] * (b["z"] - 1535) / 100.0
    band_facts[b["key"]] = {
        "name": b["name"], "z": b["z"], "zlabel": b["zlabel"],
        "T_mean": round(float(tm.mean()), 1),
        "P_mm": round(Pz, 1),
        "gdd10_mean": round(float(gdd.mean()), 0),
        "gdd10_min": int(gdd.min()), "gdd10_max": int(gdd.max()),
        "f2_mean": round(float(f2.mean()), 1), "f2_max": int(f2.max()),
        "f0_mean": round(float(f0.mean()), 1), "f0_max": int(f0.max()),
        "h30_mean": round(float(h30.mean()), 1), "h30_max": int(h30.max()),
        "g10_mean": round(float(g10.mean()), 0),
    }

# ---------- 2. 80% 保证率窗口（30 年，至少 24 年满足） ----------
def rolling_mean(x, w=5):
    out = np.full_like(x, np.nan, dtype=float)
    cs = np.concatenate([[0.0], np.cumsum(x)])
    for i in range(len(x)):
        a = max(0, i - w + 1)
        out[i] = (cs[i + 1] - cs[a]) / (i + 1 - a)
    return out

def year_indices(y):
    return np.where(year == y)[0]

def date_md(idx):
    return dates[idx].strftime("%m-%d")

def doy(d):
    return d.timetuple().tm_yday

windows = {}
for b in BANDS:
    tm, tx, tn = band_temp(b["z"])
    rm_t = rolling_mean(tm)
    rm_p_sum = rolling_mean(pr) * 5  # 5 日降水累计 mm
    onset10, cease10, onset15, lastf2, firstf2, ronset, rend = [], [], [], [], [], [], []
    for y in ys:
        idx = year_indices(y)
        yi_t = tm[idx]; yi_rmt = rm_t[idx]; yi_tn = tn[idx]
        yi_rm_p = rm_p_sum[idx]
        idates = [dates[i] for i in idx]
        # 稳定通过 10 ℃ 初日（2—4 月窗口）：5 日滑动均温 ≥10 且其后 5 日仍 ≥10
        on = None
        for k, i in enumerate(idx):
            m = idates[k].month
            if m < 2 or m > 4:
                continue
            if yi_rmt[k] >= 10 and k + 5 < len(idx) and yi_rmt[k:k+5].min() >= 10:
                on = doy(idates[k]); break
        if on is not None: onset10.append(on)
        # 稳定通过 15 ℃ 初日（4—5 月窗口，喜温作物栽插判据）
        on15 = None
        for k, i in enumerate(idx):
            m = idates[k].month
            if m < 4 or m > 5:
                continue
            if yi_rmt[k] >= 15 and k + 5 < len(idx) and yi_rmt[k:k+5].min() >= 15:
                on15 = doy(idates[k]); break
        if on15 is not None: onset15.append(on15)
        # 稳定通过 10 ℃ 终日（10—12 月窗口）
        ce = None
        for k in range(len(idx) - 1, -1, -1):
            m = idates[k].month
            if m < 10:
                break
            if yi_rmt[k] >= 10:
                ce = doy(idates[k]); break
        if ce is not None: cease10.append(ce)
        # 春 ≤2 ℃ 终日（1—7 月窗口，倒序）
        lf = None
        for k in range(len(idx) - 1, -1, -1):
            m = idates[k].month
            if m > 7:
                continue
            if yi_tn[k] <= 2:
                lf = doy(idates[k]); break
        if lf is not None: lastf2.append(lf)
        # 秋 ≤2 ℃ 初日（9—12 月窗口）
        ff = None
        for k, i in enumerate(idx):
            if idates[k].month < 9:
                continue
            if yi_tn[k] <= 2:
                ff = doy(idates[k]); break
        if ff is not None: firstf2.append(ff)
        # 雨季开始：4 月后首个 5 日累计降水 ≥10 mm
        ro = None
        for k, i in enumerate(idx):
            if idates[k].month < 4:
                continue
            if yi_rm_p[k] >= 10:
                ro = doy(idates[k]); break
        if ro is not None: ronset.append(ro)
        # 雨季结束：9—11 月最后一个 5 日累计 ≥10 mm
        re_ = None
        for k in range(len(idx) - 1, -1, -1):
            m = idates[k].month
            if m < 9 or m > 11:
                continue
            if yi_rm_p[k] >= 10:
                re_ = doy(idates[k]); break
        if re_ is not None: rend.append(re_)
    def md_pct(lst, q):
        if not lst: return None
        v = int(round(np.percentile(np.array(lst), q)))
        v = min(max(v, 1), 366)
        return dt.date(2000, 1, 1) + dt.timedelta(days=v - 1)
    windows[b["key"]] = {
        "onset_10c": md_pct(onset10, 20).strftime("%m-%d") if onset10 else None,
        "cease_10c": md_pct(cease10, 80).strftime("%m-%d") if cease10 else None,
        "onset_15c": md_pct(onset15, 20).strftime("%m-%d") if onset15 else None,
        "last_frost2": md_pct(lastf2, 80).strftime("%m-%d") if lastf2 else None,
        "first_frost2": md_pct(firstf2, 20).strftime("%m-%d") if firstf2 else None,
        "rainy_onset": md_pct(ronset, 20).strftime("%m-%d") if ronset else None,
        "rainy_end": md_pct(rend, 80).strftime("%m-%d") if rend else None,
        "n_years": len(ys),
    }

# ---------- 3. 水账 ----------
et0_daily_field = float(et0.sum()) / len(ys)   # 逐日 et0 字段求和 / 30 年
ET0_PUBLISHED = 1237.0  # 02/03/08/11/13 已发布册口径（FAO56 参考蒸散年值）
pr_grid = clim["pr_mean"]
P_baqu = 886.0
water = {
    "et0_published_mm": ET0_PUBLISHED,
    "et0_daily_field_mm": round(et0_daily_field, 1),
    "et0_note": "主账采用已发布册 1237 mm；逐日 et0 字段 30 年求和为 1193 mm，差 44 mm 属字段版本/口径差，未并入主账",
    "pr_grid_mm": round(pr_grid, 1),
    "pr_baqu_mm": P_baqu,
    "deficit_grid_mm": round(pr_grid - ET0_PUBLISHED, 1),
    "deficit_baqu_mm": round(P_baqu - ET0_PUBLISHED, 1),
    "m3_per_mm_per_mu": 0.667,
    "irr_full_baqu_mm": round(ET0_PUBLISHED - P_baqu, 1),
    "irr_full_baqu_m3_mu": round((ET0_PUBLISHED - P_baqu) * 0.667, 1),
    "effective_k": 0.75,
    "irr_eff_baqu_mm": round(ET0_PUBLISHED - 0.75 * P_baqu, 1),
    "irr_eff_baqu_m3_mu": round((ET0_PUBLISHED - 0.75 * P_baqu) * 0.667, 1),
    "monthly": {str(m): {"pr": round(clim["monthly"][str(m)]["pr"], 1),
                         "et0": round(clim["monthly"][str(m)]["et0"], 1),
                         "deficit": round(clim["monthly"][str(m)]["pr"] - clim["monthly"][str(m)]["et0"], 1)}
                for m in range(1, 13)},
    "wet_season_share": clim["wet_season_share"],
    "rain_days_jul": clim["monthly"]["7"]["rain_days"],
    "rain_days_aug": clim["monthly"]["8"]["rain_days"],
    "pr_p10": clim["pr_p10"], "pr_p90": clim["pr_p90"],
    "pr_max_day": clim["pr_max_day"], "pr_max_day_date": clim["pr_max_day_date"],
}

# 连阴雨：年最长连续雨日（日降水 ≥1 mm）
max_cwd = []
for y in ys:
    idx = year_indices(y)
    flags = (pr[idx] >= 1).astype(int)
    best = cur = 0
    for f in flags:
        cur = cur + 1 if f else 0
        best = max(best, cur)
    max_cwd.append(best)
water["max_consec_wet_days_mean"] = round(float(np.mean(max_cwd)), 1)
water["max_consec_wet_days_max"] = int(max(max_cwd))

# ---------- 4. 坡度分级（本地 DEM） ----------
dem = np.load(os.path.join(BASE, "dem.npy"))
meta = json.load(open(os.path.join(BASE, "dem_meta.json"), encoding="utf-8"))
sx, sy = meta["sx"], meta["sy"]
# 中心差分求坡度
dy, dx = np.gradient(dem, sy, sx)
slope = np.degrees(np.arctan(np.sqrt(dx**2 + dy**2)))
valid = (dem > 0) & (dem < 3200)
slope_v = slope[valid]
slope_bins = {"lt5": 0, "5_15": 0, "15_25": 0, "25_35": 0, "gt35": 0}
for s in slope_v:
    if s < 5: slope_bins["lt5"] += 1
    elif s < 15: slope_bins["5_15"] += 1
    elif s < 25: slope_bins["15_25"] += 1
    elif s < 35: slope_bins["25_35"] += 1
    else: slope_bins["gt35"] += 1
tot = len(slope_v)
slope_share = {k: round(v / tot * 100, 1) for k, v in slope_bins.items()}
slope = {"share_pct": slope_share, "valid_cells": int(tot),
         "note": "DEM 8.6 m 栅格中心差分；坡度分级阈值为农地利用规范常用分界，非本地实测"}

# ---------- 5. 边界作物判据 ----------
baqu = band_facts["baqu"]; bsh = band_facts["banshan_high"]; wl = band_facts["wulong"]
boundary = {
    "coffee": {
        "need": "年均温 ≥20 ℃、基本无霜；GDD10 需求高（暖温—亚热带）",
        "local": {"T_baqu": baqu["T_mean"], "f2_baqu": baqu["f2_mean"], "gdd_baqu": baqu["gdd10_mean"]},
        "verdict": "不能（坝区）",
        "block": "卡在年均温：坝区 18.6 ℃，低于 20 ℃ 门槛 1.4 ℃；霜日虽仅 0.1 天，热量不足是主因",
    },
    "mango": {
        "need": "年均温 22—27 ℃、≥10 ℃ 年积温 ≥5000 ℃·d；<10 ℃ 即有冷害风险",
        "local": {"T_baqu": baqu["T_mean"], "gdd_baqu": baqu["gdd10_mean"], "h30_baqu": baqu["h30_mean"]},
        "verdict": "不能",
        "block": "卡在积温与年均温：坝区 GDD10 3163、年均 18.6 ℃，距 5000 ℃·d 与 22 ℃ 差距明显；冬季偶发 ≤2 ℃ 天气构成冷害",
    },
    "danggui": {
        "need": "当归/木香类：年均温 8—12 ℃、凉爽湿润、怕热怕积水；无霜期宜 150 天以上",
        "local": {"T_wulong": wl["T_mean"], "gdd_wulong": wl["gdd10_mean"], "f2_wulong": wl["f2_mean"], "g10_wulong": wl["g10_mean"]},
        "verdict": "乌龙坝一带可试，坝区不能",
        "block": "坝区年均 18.6 ℃ 偏热；乌龙坝年均 11.7 ℃、生长季 237 天，温度带匹配，但需另验土壤排水与越夏高温",
    },
}

# ---------- 6. 畜牧气候指标 ----------
livestock = {
    "pig": {"heat": "育肥猪适宜 15—25 ℃；≥30 ℃ 日坝区 24.3 天/年，需遮荫通风",
            "humidity": "7—8 月相对湿度 84%，高湿叠加高温易中暑与呼吸道病",
            "rain": "雨季 5—10 月占降水 89.7%，圈舍防潮",
            "frost": "坝区霜日 0.1 天，仔猪保温压力小；乌龙坝 77.7 天需防寒",
            "forage": "坝区全年可青饲，高山生长季 237 天",
            "h30_baqu": baqu["h30_mean"], "f2_wulong": wl["f2_mean"]},
    "cattle": {"heat": "适宜 10—20 ℃；≥30 ℃ 日坝区 24.3 天，热应激降低采食量",
               "humidity": "雨季湿度 83—84%，注意蹄病与腐蹄",
               "rain": "雨季坡地放牧需避雨防滑",
               "frost": "冬晨坝区最低均 6.6 ℃，成年牛可耐；高山霜期长",
               "forage": "半山—高山可放牧，坝区以舍饲 + 青贮为主",
               "h30_baqu": baqu["h30_mean"]},
    "sheep": {"heat": "耐寒怕热，坝区 ≥30 ℃ 24.3 天偏热，宜半山以上",
              "humidity": "高湿环境易患皮肤病与寄生虫",
              "rain": "连阴雨期不宜野外放牧",
              "frost": "高山霜日 77.7 天，羊毛覆盖可御寒，羔羊需棚圈",
              "forage": "乌龙坝生长季 237 天，夏秋放牧、冬春补饲",
              "g10_wulong": wl["g10_mean"]},
    "chicken": {"heat": "蛋鸡适宜 13—24 ℃；≥30 ℃ 日 24.3 天影响产蛋率",
                "humidity": "7—8 月湿度 84%，垫料易霉，需通风除潮",
                "rain": "雨季球虫病风险随湿度上升",
                "frost": "坝区基本无霜，雏鸡仍需保温",
                "forage": "—",
                "h30_baqu": baqu["h30_mean"]},
}

# ---------- 7. 作物 GDD 需求（文献区间，标注非本地试验） ----------
crop_gdd = {
    "rice":   {"name": "水稻（一季中稻）", "gdd_need": "2500—3000", "gdd_need_min": 2500, "gdd_need_max": 3000},
    "corn":   {"name": "玉米", "gdd_need": "2200—2800", "gdd_need_min": 2200, "gdd_need_max": 2800},
    "tobacco":{"name": "烤烟", "gdd_need": "2600—3000", "gdd_need_min": 2600, "gdd_need_max": 3000},
    "garlic": {"name": "大蒜（秋播越冬）", "gdd_need": "1200—1800", "gdd_need_min": 1200, "gdd_need_max": 1800},
    "grape":  {"name": "葡萄（中熟）", "gdd_need": "2800—3200", "gdd_need_min": 2800, "gdd_need_max": 3200},
    "citrus": {"name": "柑橘", "gdd_need": "年≥10 ℃ 积温 ≥5000（08 册口径）", "gdd_need_min": 5000, "gdd_need_max": None},
    "leafleg":{"name": "叶菜/豆类", "gdd_need": "1200—2200", "gdd_need_min": 1200, "gdd_need_max": 2200},
    "walnut": {"name": "核桃", "gdd_need": "年均 8—15 ℃、无霜期 ≥150 天", "gdd_need_min": None, "gdd_need_max": None},
}

# ---------- 8. 镇情硬事实（来自 research/notes.md，官方统计口径） ----------
hard_facts = {
    "town_area_km2": 158.23,
    "town_mean_elev": 1540,
    "communities": "2 社区 + 6 村委会 + 60 自然村",
    "county_fruit_wanmu": 42.77,
    "county_grape_wanmu": 22.12,
    "county_citrus_wanmu": 13.81,
    "county_veg_wanmu": 20.23,
    "county_garlic_wanmu": 4.89,
    "county_scallion_wanmu": 3.46,
    "town_fruit_wanmu": 3.52,
    "town_veg_wanmu": 5.12,
    "delayed_grape_elev": "1500—1700 m",
    "band_banshan_range": "1626—1690 m",
    "tmin_abs": 0.05,
    "tmin_abs_date": "2013-12-17",
    "rain_days_jul_r": 23.2,
    "rain_days_aug_r": 23.7,
    "pr_p10_r": 758.7,
    "pr_p90_r": 1426.6,
    "slope_gt15_pct": round(slope_bins["15_25"]/tot*100 + slope_bins["25_35"]/tot*100 + slope_bins["gt35"]/tot*100, 1),
    "effective_pr_baqu": round(0.75 * P_baqu, 1),
    "lapse_per_100m": 0.65,
}

# ---------- 汇总输出 ----------
facts = {
    "meta": {
        "source": "Open-Meteo Archive 1996—2025 逐日 10958 天；village_climate.json；precip_lapse.json；dem.npy",
        "correction": f"raw tmean + {CORR} ℃ 订正到 1535 m；递减率 0.0065 ℃/m",
        "guarantee_def": "80% 保证率：30 年中至少 24 年满足阈值；初日取 20% 分位（偏早安全），终日取 80% 分位（偏晚安全）",
        "generated": "2026-12-26",
    },
    "bands": band_facts,
    "windows": windows,
    "water": water,
    "slope": slope,
    "boundary": boundary,
    "livestock": livestock,
    "crop_gdd_literature": crop_gdd,
    "hard_facts": hard_facts,
    "village_ref": vill,
}

with open(os.path.join(OUT_DIR, "facts12.json"), "w", encoding="utf-8") as f:
    json.dump(facts, f, ensure_ascii=False, indent=1)

# ---------- 控制台核对输出 ----------
print("=== 各海拔带 ===")
for k, v in band_facts.items():
    print(f"{v['name']} {v['z']}m  T={v['T_mean']}  P={v['P_mm']}  GDD10={v['gdd10_mean']} ({v['gdd10_min']}-{v['gdd10_max']})  f2={v['f2_mean']}  f0={v['f0_mean']}  h30={v['h30_mean']}  g10={v['g10_mean']}")
print("\n=== 80% 保证率窗口 ===")
for k, w in windows.items():
    print(k, w)
print("\n=== 水账 ===")
print(json.dumps(water, ensure_ascii=False, indent=1))
print("\n=== 坡度分级占比 % ===")
print(slope_share)
print("\n输出:", os.path.join(OUT_DIR, "facts12.json"))
