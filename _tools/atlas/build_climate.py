# -*- coding: utf-8 -*-
"""取宾居集镇长序列气候数据（Open-Meteo archive），分段抓取+本地缓存，断点续跑"""
import json, os, urllib.request, ssl, time
G = r"C:\tmp\geo"
LAT, LON = 25.6290, 100.4520
ctx = ssl.create_default_context(); ctx.check_hostname = False; ctx.verify_mode = ssl.CERT_NONE
HDR = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) place-atlas/1.0"}

DAILY = ("temperature_2m_max,temperature_2m_min,temperature_2m_mean,precipitation_sum,"
         "wind_speed_10m_max,wind_direction_10m_dominant,et0_fao_evapotranspiration,"
         "shortwave_radiation_sum,relative_humidity_2m_mean")

os.makedirs(os.path.join(G, "clim_cache"), exist_ok=True)


def fetch(url, tries=6):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers=HDR)
            with urllib.request.urlopen(req, timeout=120, context=ctx) as r:
                return json.loads(r.read().decode())
        except Exception as e:
            w = 8 * (i + 1)
            print(f"  retry {i} ({e}) sleep {w}s", flush=True)
            time.sleep(w)
    return None


def chunk(y0, y1):
    p = os.path.join(G, "clim_cache", f"daily_{y0}_{y1}.json")
    if os.path.exists(p):
        return json.load(open(p, encoding="utf-8"))
    u = ("https://archive-api.open-meteo.com/v1/archive?latitude=%.4f&longitude=%.4f"
         "&start_date=%d-01-01&end_date=%d-12-31&daily=%s&timezone=Asia%%2FShanghai"
         "&windspeed_unit=kmh&models=best_match") % (LAT, LON, y0, y1, DAILY)
    d = fetch(u)
    if d:
        json.dump(d, open(p, "w", encoding="utf-8"), ensure_ascii=False)
        print(f"  {y0}-{y1} ok {len(d['daily']['time'])}d", flush=True)
    return d


parts = []
for y0 in range(1996, 2031, 5):
    y1 = min(y0 + 4, 2025)
    d = chunk(y0, y1)
    if not d:
        print("FAIL", y0, y1); break
    parts.append(d)
    time.sleep(4)

if parts:
    keys = list(parts[0]["daily"].keys())
    merged = {k: [] for k in keys}
    for d in parts:
        for k in keys:
            merged[k] += d["daily"][k]
    out = {"latitude": LAT, "longitude": LON, "elevation": parts[0].get("elevation"),
           "timezone": "Asia/Shanghai", "daily": merged}
    json.dump(out, open(os.path.join(G, "climate_daily.json"), "w", encoding="utf-8"), ensure_ascii=False)
    print("merged", len(merged["time"]), "天; 格点高程", out["elevation"])
