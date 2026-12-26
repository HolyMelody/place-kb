# -*- coding: utf-8 -*-
"""降水/风逐时数据 + 气候态统计"""
import json, os, urllib.request, ssl, time
import numpy as np
G = r"C:\tmp\geo"
LAT, LON = 25.6290, 100.4520
ctx = ssl.create_default_context(); ctx.check_hostname = False; ctx.verify_mode = ssl.CERT_NONE
HDR = {"User-Agent": "Mozilla/5.0 place-atlas/1.0"}


def fetch(url, tries=5):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers=HDR)
            with urllib.request.urlopen(req, timeout=120, context=ctx) as r:
                return json.loads(r.read().decode())
        except Exception as e:
            print("retry", i, e, flush=True); time.sleep(8 * (i + 1))
    return None


p = os.path.join(G, "climate_hourly_wind.json")
if not os.path.exists(p):
    u = ("https://archive-api.open-meteo.com/v1/archive?latitude=%.4f&longitude=%.4f"
         "&start_date=2023-01-01&end_date=2025-12-31&hourly=wind_speed_10m,wind_direction_10m"
         "&timezone=Asia%%2FShanghai&windspeed_unit=kmh&elevation=1535") % (LAT, LON)
    h = fetch(u)
    if h:
        json.dump(h, open(p, "w", encoding="utf-8"), ensure_ascii=False)
        print("hourly ok", len(h["hourly"]["time"]))

D = json.load(open(os.path.join(G, "climate_daily.json"), encoding="utf-8"))["daily"]
t = np.array(D["time"])
date = np.array([np.datetime64(s) for s in t])
yr = np.array([int(s[:4]) for s in t]); mo = np.array([int(s[5:7]) for s in t]); dy = np.array([int(s[8:10]) for s in t])
tmax = np.array(D["temperature_2m_max"], float); tmin = np.array(D["temperature_2m_min"], float)
tmean = np.array(D["temperature_2m_mean"], float); pr = np.array(D["precipitation_sum"], float)
ws = np.array(D["wind_speed_10m_max"], float); wd = np.array(D["wind_direction_10m_dominant"], float)
et0 = np.array(D["et0_fao_evapotranspiration"], float); sw = np.array(D["shortwave_radiation_sum"], float)
rh = np.array(D["relative_humidity_2m_mean"], float)

GRID_Z, VALLEY_Z = 2435.0, 1535.0        # ERA5 格点高程 / 集镇所在谷底高程（预报 API 实测格点 1535 m）
LAPSE = 0.0065
OFF = LAPSE * (GRID_Z - VALLEY_Z)         # 5.85 ℃ 高程订正

out = {"n_days": len(t), "grid_elev": GRID_Z, "valley_elev": VALLEY_Z,
       "lapse_correction": OFF, "years": [int(yr.min()), int(yr.max())],
       "tmean_all_raw": float(tmean.mean()), "tmean_all": float(tmean.mean() + OFF)}

# 月气候态
mon = {}
for m in range(1, 13):
    k = mo == m
    mon[m] = dict(tmean=float(tmean[k].mean() + OFF), tmax=float(tmax[k].mean() + OFF),
                  tmin=float(tmin[k].mean() + OFF), pr=float(pr[k].sum() / len(set(yr[k]))),
                  et0=float(et0[k].sum() / len(set(yr[k]))), sw=float(sw[k].sum() / len(set(yr[k]))),
                  rh=float(rh[k].mean()), drydays=float((pr[k] < 0.1).mean() * 100),
                  rain_days=float((pr[k] >= 1.0).mean() * 30.4),
                  wd=float(np.mean(np.rad2deg(np.arctan2(np.sin(np.deg2rad(wd[k])), np.cos(np.deg2rad(wd[k])))) % 360)))
out["monthly"] = {str(k): v for k, v in mon.items()}

# 年际
years = sorted(set(yr.tolist())); yrs = []
for y in years:
    k = yr == y
    if k.sum() < 360: continue
    pr_y = float(pr[k].sum())
    yrs.append(dict(y=y, pr=pr_y, tmean=float(tmean[k].mean() + OFF),
                    et0=float(et0[k].sum()), dry=pr_y / max(float(et0[k].sum()), 1e-6),
                    tmax_max=float(tmax[k].max() + OFF), tmin_min=float(tmin[k].min() + OFF),
                    wet=float((pr[k] >= 50).sum())))
out["yearly"] = yrs
pry = np.array([r["pr"] for r in yrs])
out["pr_mean"] = float(pry.mean()); out["pr_sd"] = float(pry.std()); out["pr_cv"] = float(pry.std() / pry.mean())
prs = np.sort(pry)
out["pr_p10"] = float(np.percentile(pry, 10)); out["pr_p90"] = float(np.percentile(pry, 90))
# 排名：线性趋势
A = np.vstack([np.array([r["y"] for r in yrs]), np.ones(len(yrs))]).T
sl, it = np.linalg.lstsq(A, pry, rcond=None)[0]
out["pr_trend_per_decade"] = float(sl * 10)
ty = np.array([r["tmean"] for r in yrs])
sl2, _ = np.linalg.lstsq(A, ty, rcond=None)[0]
out["t_trend_per_decade"] = float(sl2 * 10)

# 干湿季：月降水量 > 2×月均 的判据用 Walter 比例，直接给 5–10 月雨季占比
wet_m = pr[np.isin(mo, [5, 6, 7, 8, 9, 10])].sum() / pr.sum()
out["wet_season_share"] = float(wet_m)

# 霜：最低气温 ≤ 2 ℃（地面霜近似：用最低气温 2 ℃ 阈值，并给 0 ℃ 口径）
def frost_stats(thr=2.0):
    rows = []
    for y in years:
        k = yr == y
        if k.sum() < 360: continue
        dts = date[k]; tn = tmin[k] + OFF
        f = dts[tn <= thr]
        if len(f) == 0:
            rows.append((y, None, None, 365)); continue
        # 按水文年（7 月起）切：上年秋霜 + 当年春霜
        spring = [d for d in f if 1 <= (d - np.datetime64(f"{y}-01-01")).astype(int) <= 181]
        autumn = [d for d in f if (d - np.datetime64(f"{y}-01-01")).astype(int) > 181]
        last = spring[-1] if spring else None
        first = autumn[0] if autumn else None
        rows.append((y, str(first) if first is not None else None,
                     str(last) if last is not None else None, len(f)))
    return rows
out["frost_days_le2"] = frost_stats(2.0)
out["frost_days_le0"] = frost_stats(0.0)

# 高温/低温极值（30 年）
out["tmax_abs"] = float(tmax.max() + OFF); out["tmax_abs_date"] = str(date[tmax.argmax()])
out["tmin_abs"] = float(tmin.min() + OFF); out["tmin_abs_date"] = str(date[tmin.argmin()])
out["pr_max_day"] = float(pr.max()); out["pr_max_day_date"] = str(date[pr.argmax()])
out["days_ge30"] = float((tmax + OFF >= 30).mean() * 365.25)
out["days_ge25"] = float((tmax + OFF >= 25).mean() * 365.25)
out["days_le0"] = float((tmin + OFF <= 0).mean() * 365.25)
out["pr_ge50_per_year"] = float((pr >= 50).sum() / len(yrs))
out["pr_ge25_per_year"] = float((pr >= 25).sum() / len(yrs))
out["pr_ge10_per_year"] = float((pr >= 10).sum() / len(yrs))
out["dry_days_pct"] = float((pr < 1).mean() * 100)
out["ws_mean"] = float(ws.mean())
out["ws_p95"] = float(np.percentile(ws, 95))
out["rh_mean"] = float(rh.mean())
# 风玫瑰：16 向 × 4 季（用逐时风）
H = json.load(open(os.path.join(G, "climate_hourly_wind.json"), encoding="utf-8"))["hourly"]
hw_t = np.array(H["time"]); hw_s = np.array(H["wind_speed_10m"], float); hw_d = np.array(H["wind_direction_10m"], float)
hw_m = np.array([int(s[5:7]) for s in hw_t])
rose = {}
bins = [0, 6, 12, 20, 30, 200]
for name, k in [("all", np.ones(len(hw_t), bool)), ("DJF", np.isin(hw_m, [12, 1, 2])),
                ("MAM", np.isin(hw_m, [3, 4, 5])), ("JJA", np.isin(hw_m, [6, 7, 8])),
                ("SON", np.isin(hw_m, [9, 10, 11]))]:
    ss, dd = hw_s[k], hw_d[k]
    band = np.digitize(ss, bins) - 1
    tab = np.zeros((5, 16))
    for b in range(5):
        for s in range(16):
            lo, hi = s * 22.5 - 11.25, s * 22.5 + 11.25
            ang = (dd[band == b] - lo) % 360
            tab[b, s] = ((ang <= 22.5) & (ss[band == b] > 0)).sum()
    tab = tab / max(tab.sum(), 1) * 100
    rose[name] = tab.round(2).tolist()
out["wind_rose"] = rose
out["wind_bins"] = bins
out["calm_pct"] = float((hw_s < 1).mean() * 100)

json.dump(out, open(os.path.join(G, "climate.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(json.dumps({k: out[k] for k in ["tmean_all", "lapse_correction", "pr_mean", "pr_cv", "tmax_abs",
                                      "tmin_abs", "pr_max_day", "days_ge30", "days_le0", "dry_days_pct",
                                      "wet_season_share", "ws_mean", "calm_pct", "pr_trend_per_decade",
                                      "t_trend_per_decade"]}, ensure_ascii=False, indent=1))
