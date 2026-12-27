#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""宾居实况天气：拉 Open-Meteo 当前+24h，写站内 JSON（供图集页面读取）"""
import json, os, ssl, time, urllib.request
from datetime import datetime, timezone, timedelta

LAT, LON = 25.6961, 100.5189          # 镇政府
OUT = "/data/kb/place/人类阅读/图集/_wx"
os.makedirs(OUT, exist_ok=True)
CTX = ssl.create_default_context()
HDR = {"User-Agent": "binju-atlas/1.0 (personal, offline-first)"}

URL = ("https://api.open-meteo.com/v1/forecast?latitude=%.4f&longitude=%.4f"
       "&current=temperature_2m,relative_humidity_2m,apparent_temperature,precipitation,"
       "weather_code,cloud_cover,wind_speed_10m,wind_direction_10m,wind_gusts_10m,is_day"
       "&hourly=temperature_2m,precipitation,precipitation_probability,wind_speed_10m"
       "&daily=temperature_2m_max,temperature_2m_min,precipitation_sum,precipitation_probability_max"
       "&timezone=Asia%%2FShanghai&forecast_days=3&windspeed_unit=kmh&elevation=1535") % (LAT, LON)


def fetch(tries=4):
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(URL, headers=HDR)
            with urllib.request.urlopen(req, timeout=25, context=CTX) as r:
                return json.loads(r.read().decode())
        except Exception as e:
            last = e
            time.sleep(3 * (i + 1))
    raise last


def main():
    d = fetch()
    c = d["current"]; h = d["hourly"]; dy = d["daily"]
    now = datetime.now(timezone(timedelta(hours=8)))
    # 未来 24 小时（从当前整点起）
    t0 = c["time"][:13] + ":00"
    idx = [i for i, t in enumerate(h["time"]) if t >= t0][:24]
    rows = [{"t": h["time"][i][11:16], "T": h["temperature_2m"][i],
             "P": h["precipitation"][i], "PP": h["precipitation_probability"][i],
             "W": h["wind_speed_10m"][i]} for i in idx]
    out = {"updated": now.strftime("%Y-%m-%d %H:%M"),
           "source": "Open-Meteo（ECMWF/ICON 混合，非气象站实测）",
           "grid_elev": d.get("elevation"),
           "current": {k: c.get(k) for k in ("temperature_2m", "relative_humidity_2m", "apparent_temperature",
                                             "precipitation", "weather_code", "cloud_cover", "wind_speed_10m",
                                             "wind_direction_10m", "wind_gusts_10m", "is_day", "time")},
           "next24": rows,
           "daily": [{"d": dy["time"][i], "tmax": dy["temperature_2m_max"][i], "tmin": dy["temperature_2m_min"][i],
                      "p": dy["precipitation_sum"][i], "pp": dy["precipitation_probability_max"][i]}
                     for i in range(len(dy["time"]))]}
    tmp = os.path.join(OUT, "now.json.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, os.path.join(OUT, "now.json"))
    print(out["updated"], out["current"]["temperature_2m"], "℃", len(rows), "h")


if __name__ == "__main__":
    main()
