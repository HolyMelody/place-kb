"""Recompute atlas climate summaries offline from the original response files."""

import argparse
from datetime import datetime, timedelta
import hashlib
import json
import math
from pathlib import Path

import numpy as np

GEO = Path(r"C:\tmp\geo")
ROOT = Path(__file__).resolve().parents[2]
POINTS = ROOT / "人类阅读" / "_map" / "points.json"
DAILY_REQUEST = (25.629, 100.452)
VALLEY = 1535
LAPSE = .0065
YEARS = list(range(1996, 2026))
DAILY_UNITS = {
    "time": "iso8601", "temperature_2m_max": "°C", "temperature_2m_min": "°C",
    "temperature_2m_mean": "°C", "precipitation_sum": "mm",
    "wind_speed_10m_max": "km/h", "wind_direction_10m_dominant": "°",
    "et0_fao_evapotranspiration": "mm", "shortwave_radiation_sum": "MJ/m²",
    "relative_humidity_2m_mean": "%",
}
PRECIP_UNITS = {k: DAILY_UNITS[k] for k in ("time", "precipitation_sum", "temperature_2m_mean")}
WIND_UNITS = {"time": "iso8601", "wind_speed_10m": "km/h", "wind_direction_10m": "°"}
LIMITS = {
    "temperature_2m_max": (-100, 70), "temperature_2m_min": (-100, 70),
    "temperature_2m_mean": (-100, 70), "precipitation_sum": (0, 3000),
    "wind_speed_10m_max": (0, 500), "wind_speed_10m": (0, 500),
    "wind_direction_10m_dominant": (0, 360), "wind_direction_10m": (0, 360),
    "et0_fao_evapotranspiration": (0, 50), "shortwave_radiation_sum": (0, 60),
    "relative_humidity_2m_mean": (0, 100),
}


def require(test, label):
    if not test:
        raise ValueError(label)


def read_series(path, grain, first_year, last_year, units, request):
    raw = path.read_bytes()
    data = json.loads(raw)
    require(data["timezone"] == "Asia/Shanghai" and data["utc_offset_seconds"] == 28800, f"{path}: time zone")
    require(data[f"{grain}_units"] == units, f"{path}: units")
    series = data[grain]
    require(set(series) == set(units), f"{path}: fields")
    start = datetime(first_year, 1, 1)
    end = datetime(last_year + 1, 1, 1)
    step = timedelta(days=1) if grain == "daily" else timedelta(hours=1)
    fmt = "%Y-%m-%d" if grain == "daily" else "%Y-%m-%dT%H:%M"
    expected = (end - start) // step
    require(len(series["time"]) == expected and all(t == (start + step * i).strftime(fmt)
            for i, t in enumerate(series["time"])), f"{path}: time coverage")
    for key in set(units) - {"time"}:
        lo, hi = LIMITS[key]
        require(len(series[key]) == expected and all(type(v) in (int, float) and lo <= v <= hi
                for v in series[key]), f"{path}: {key} length or range")
    if "temperature_2m_min" in series:
        require(all(a <= b <= c for a, b, c in zip(series["temperature_2m_min"],
                series["temperature_2m_mean"], series["temperature_2m_max"])), f"{path}: temperature order")
    meta = {k: data[k] for k in ("latitude", "longitude", "elevation", "timezone", "utc_offset_seconds")}
    require(all(isinstance(v, (int, float)) and math.isfinite(v) for v in
                (meta["latitude"], meta["longitude"], meta["elevation"])), f"{path}: coordinates")
    return series, dict(meta, file=path.name, sha256=hashlib.sha256(raw).hexdigest(),
                        rows=expected, first=series["time"][0], last=series["time"][-1], request_lat_lon=request)


def spread(seq):
    return {"mean": float(np.mean(seq)), "min": float(np.min(seq)), "max": float(np.max(seq))}


def calculate(geo=GEO, points=POINTS):
    cache = geo / "clim_cache"
    daily = {k: [] for k in DAILY_UNITS}
    sources = []
    for first in range(1996, 2026, 5):
        series, meta = read_series(cache / f"daily_{first}_{first + 4}.json", "daily",
                                   first, first + 4, DAILY_UNITS, DAILY_REQUEST)
        for k in daily:
            daily[k].extend(series[k])
        sources.append(meta)
    pos = {tuple(m[k] for k in ("latitude", "longitude", "elevation")) for m in sources}
    require(len(pos) == 1, "daily chunks returned different locations")
    lat, lon, height = pos.pop()
    yr = np.array([int(d[:4]) for d in daily["time"]])
    mo = np.array([int(d[5:7]) for d in daily["time"]])
    arr = {k: np.asarray(v, dtype=float) for k, v in daily.items() if k != "time"}
    tm, tn, tx = [arr[f"temperature_2m_{k}"] for k in ("mean", "min", "max")]
    pr, et = [arr[k] for k in ("precipitation_sum", "et0_fao_evapotranspiration")]
    base_correction = (height - VALLEY) * LAPSE
    all_years = [yr == y for y in YEARS]

    def temperatures(z):
        corr = (height - z) * LAPSE
        a, b, c = tm + corr, tn + corr, tx + corr
        return {
            "elevation": z, "tmean": float(a.mean()), "minimum": float(b.min()), "maximum": float(c.max()),
            "coldest_month": float(min(a[mo == m].mean() for m in range(1, 13))),
            "warmest_month": float(max(a[mo == m].mean() for m in range(1, 13))),
            "tmin_le_0": spread([(b[i] <= 0).sum() for i in all_years]),
            "tmin_le_2": spread([(b[i] <= 2).sum() for i in all_years]),
            "tmax_ge_30": spread([(c[i] >= 30).sum() for i in all_years]),
            "tmean_ge_10": spread([(a[i] >= 10 - 1e-9).sum() for i in all_years]),
            "gdd10": spread([np.maximum(a[i] - 10, 0).sum() for i in all_years]),
            "active_temperature_ge_10": spread([a[i & (a >= 10 - 1e-9)].sum() for i in all_years]),
        }

    monthly, yearly = {}, []
    for m in range(1, 13):
        i = mo == m
        monthly[str(m)] = {**{k: float(v[i].mean() + base_correction) for k, v in
                            (("tmean", tm), ("tmin", tn), ("tmax", tx))},
                           "pr": float(pr[i].sum() / len(YEARS)), "et0": float(et[i].sum() / len(YEARS)),
                           "pr_minus_et0": float((pr[i] - et[i]).sum() / len(YEARS)),
                           "wet_days_ge_1": float((pr[i] >= 1).sum() / len(YEARS)),
                           "rh_mean_pct": float(arr["relative_humidity_2m_mean"][i].mean()),
                           "shortwave_daily_mean_mj_m2": float(arr["shortwave_radiation_sum"][i].mean())}
    for y, i in zip(YEARS, all_years):
        yearly.append({"y": y, "pr": float(pr[i].sum()), "et0": float(et[i].sum()),
                       "tmean": float(tm[i].mean() + base_correction)})
    annual_rain = np.array([r["pr"] for r in yearly])
    tmax_i, tmin_i, pr_i = int(tx.argmax()), int(tn.argmin()), int(pr.argmax())
    rain_counts = {}
    for season, i in (("all", np.ones(len(mo), dtype=bool)), ("May-Oct", (mo >= 5) & (mo <= 10))):
        ranges = {"lt_1": pr < 1, **{f"ge_{n}": pr >= n for n in (1, 10, 25, 50)}}
        rain_counts[season] = {
            "samples": int(i.sum()),
            "pr_share": float(pr[i].sum() / pr.sum()),
            **{k: {"days": int((i & mask).sum()), "days_per_year": float((i & mask).sum() / len(YEARS))}
               for k, mask in ranges.items()},
        }

    precip_points = []
    for path in sorted(cache.glob("pt_*.json")):
        p_lat, p_lon = (float(x) for x in path.stem.split("_")[1:])
        series, meta = read_series(path, "daily", 2001, 2020, PRECIP_UNITS, (p_lat, p_lon))
        precip_points.append(dict(meta, z=meta["elevation"], pr=sum(series["precipitation_sum"]) / 20))
    require(len(precip_points) == 8, "expected eight precipitation samples")
    z, p = ([q[k] for q in precip_points] for k in ("z", "pr"))
    slope, intercept = np.polyfit(z, p, 1)
    fit = slope * np.array(z) + intercept
    pl = {"points": precip_points, "slope_per_100m": float(slope * 100), "intercept": float(intercept),
          "r2": float(1 - ((p - fit) ** 2).sum() / ((p - np.mean(p)) ** 2).sum()),
          "valley_pr_1535": float(slope * VALLEY + intercept), "elevation_range": [min(z), max(z)]}

    wind, wind_meta = read_series(geo / "climate_hourly_wind.json", "hourly", 2023, 2025,
                                  WIND_UNITS, DAILY_REQUEST)
    wind_meta["request_elevation"] = VALLEY
    wmo = np.array([int(t[5:7]) for t in wind["time"]])
    speeds = np.asarray(wind["wind_speed_10m"])
    sectors = ((np.asarray(wind["wind_direction_10m"]) + 11.25) % 360 // 22.5).astype(int)
    bins = np.array([1, 6, 12, 20, 30, 200])
    require(speeds.max() < bins[-1], "wind bin overflow")
    rose, calm = {}, {}
    for season, months in {"all": range(1, 13), "DJF": [12, 1, 2], "MAM": [3, 4, 5],
                           "JJA": [6, 7, 8], "SON": [9, 10, 11]}.items():
        i = np.isin(wmo, months)
        rose[season] = [[float((i & (speeds >= lo) & (speeds < hi) & (sectors == s)).sum() / i.sum() * 100)
                         for s in range(16)] for lo, hi in zip(bins[:-1], bins[1:])]
        calm[season] = float((i & (speeds < 1)).sum() / i.sum() * 100)
        require(abs(sum(map(sum, rose[season])) + calm[season] - 100) < 1e-9, f"{season}: wind fractions")

    raster = geo / "rasters.npz"
    meta_path = geo / "dem_meta.json"
    grid = json.loads(meta_path.read_bytes())
    with np.load(raster) as raw:
        dem = raw["dem"]
    ny, nx = dem.shape
    require((grid["ny"], grid["nx"]) == dem.shape and np.isfinite(dem).all(), "DEM shape or missing cells")
    rows = []
    for point in json.loads(points.read_bytes())["points"]:
        if point["group"] not in ("town", "village"):
            continue
        x = round((point["lon"] - grid["lon0"]) / (grid["lon1"] - grid["lon0"]) * (nx - 1))
        y = round((grid["lat1"] - point["lat"]) / (grid["lat1"] - grid["lat0"]) * (ny - 1))
        require(0 <= x < nx and 0 <= y < ny, f"{point['id']}: outside DEM")
        r = temperatures(float(dem[y, x]))
        r.update({k: point[k] for k in ("id", "name", "short", "group", "lat", "lon")})
        r["pr_fit"] = (float(slope * r["elevation"] + intercept)
                       if min(z) <= r["elevation"] <= max(z) else None)
        rows.append(r)
    rows.sort(key=lambda r: r["elevation"])
    require(len({r["id"] for r in rows}) == len(rows) == 14, "expected 14 unique atlas points")
    c = {
        "reference": {"lat": lat, "lon": lon, "elevation": height, "days": len(yr), "models_parameter": "best_match",
                      "units": DAILY_UNITS, "sources": sources},
        "valley_elev": VALLEY, "lapse_correction": base_correction, "lapse_c_per_km": LAPSE * 1000,
        "tmean_all": float(tm.mean() + base_correction), "monthly": monthly, "yearly": yearly,
        "base_temperatures": temperatures(VALLEY), "pr_mean": float(annual_rain.mean()),
        "rain_counts": rain_counts,
        "et0_mean": float(et.sum() / len(YEARS)), "pr_cv": float(annual_rain.std() / annual_rain.mean()),
        "pr_trend_per_decade": float(np.polyfit(YEARS, annual_rain, 1)[0] * 10),
        "wet_season_pr_share": rain_counts["May-Oct"]["pr_share"],
        "jun_sep_pr_share": float(pr[np.isin(mo, [6, 7, 8, 9])].sum() / pr.sum()),
        "extremes": {"tmax": [daily["time"][tmax_i], float(tx[tmax_i] + base_correction)],
                     "tmin": [daily["time"][tmin_i], float(tn[tmin_i] + base_correction)],
                     "pr": [daily["time"][pr_i], float(pr[pr_i])]},
        "wind": wind_meta, "wind_rose": rose, "wind_bins": bins.tolist(), "calm_pct": calm["all"],
        "calm_by_season": calm, "precip_fit": pl, "points": rows,
        "dem": {"min": float(dem.min()), "max": float(dem.max()),
                "sha256": {q.name: hashlib.sha256(q.read_bytes()).hexdigest() for q in (raster, meta_path, points)}},
    }
    return c, daily


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--geo", type=Path, default=GEO)
    parser.add_argument("--points", type=Path, default=POINTS)
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args()
    c, _ = calculate(args.geo, args.points)
    out = args.output or args.geo / "climate_verified.json"
    out.write_text(json.dumps(c, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(f"Verified {c['reference']['days']} days, {c['wind']['rows']} hours, "
          f"{len(c['precip_fit']['points'])} precipitation samples, {len(c['points'])} atlas points: {out}")


if __name__ == "__main__":
    main()
