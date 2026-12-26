# -*- coding: utf-8 -*-
"""降水的地形梯度：取区域内多个 Open-Meteo 格点，回归 年降水~格点高程"""
import json, os, urllib.request, ssl, time
import numpy as np
G = r"C:\tmp\geo"
ctx = ssl.create_default_context(); ctx.check_hostname = False; ctx.verify_mode = ssl.CERT_NONE
HDR = {"User-Agent": "Mozilla/5.0 place-atlas/1.0"}
os.makedirs(os.path.join(G, "clim_cache"), exist_ok=True)

PTS = [(25.629, 100.452), (25.600, 100.410), (25.660, 100.500), (25.575, 100.470),
       (25.720, 100.550), (25.745, 100.405), (25.690, 100.430), (25.560, 100.560)]


def fetch(url, tries=5):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers=HDR)
            with urllib.request.urlopen(req, timeout=120, context=ctx) as r:
                return json.loads(r.read().decode())
        except Exception as e:
            print("  retry", i, e, flush=True); time.sleep(8 * (i + 1))
    return None


rows = []
for lat, lon in PTS:
    p = os.path.join(G, "clim_cache", f"pt_{lat:.3f}_{lon:.3f}.json")
    if os.path.exists(p):
        d = json.load(open(p, encoding="utf-8"))
    else:
        u = ("https://archive-api.open-meteo.com/v1/archive?latitude=%.4f&longitude=%.4f"
             "&start_date=2001-01-01&end_date=2020-12-31&daily=precipitation_sum,temperature_2m_mean"
             "&timezone=Asia%%2FShanghai&models=best_match") % (lat, lon)
        d = fetch(u)
        if not d:
            print("fail", lat, lon); continue
        json.dump(d, open(p, "w", encoding="utf-8"), ensure_ascii=False)
        time.sleep(6)
    pr = np.array(d["daily"]["precipitation_sum"], float)
    n = len(pr) / 365.25
    rows.append(dict(lat=lat, lon=lon, z=d.get("elevation"), pr=float(pr.sum() / n),
                     t=float(np.mean(d["daily"]["temperature_2m_mean"]))))
    print(f"{lat:.3f},{lon:.3f} z={d.get('elevation')} pr={pr.sum()/n:.0f}mm t={np.mean(d['daily']['temperature_2m_mean']):.1f}")

z = np.array([r["z"] for r in rows], float); prr = np.array([r["pr"] for r in rows], float)
A = np.vstack([z, np.ones(len(z))]).T
k, b = np.linalg.lstsq(A, prr, rcond=None)[0]
pred = k * z + b
r2 = 1 - ((prr - pred) ** 2).sum() / ((prr - prr.mean()) ** 2).sum()
out = dict(points=rows, slope_per_100m=float(k * 100), intercept=float(b), r2=float(r2),
           valley_pr_1535=float(k * 1535 + b), zmin=float(z.min()), zmax=float(z.max()))
json.dump(out, open(os.path.join(G, "precip_lapse.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(json.dumps({k2: out[k2] for k2 in ["slope_per_100m", "r2", "valley_pr_1535"]}, ensure_ascii=False))
