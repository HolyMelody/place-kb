"""Offline warm-season screen for okra in Shazhong from the 1996-2025 daily grid cache.

Reads C:\\tmp\\geo\\clim_cache\\daily_*.json, validates every daily chunk with the
same checks used by verify_climate.py, applies a fixed 0.0065 C/m elevation
correction, and prints a deterministic JSON summary. Air-temperature indices are
a screening aid only: they are not soil temperature at sowing depth and not a
plot measurement.
"""

import argparse
import json
from datetime import date
from pathlib import Path

import numpy as np

from verify_climate import DAILY_REQUEST, DAILY_UNITS, GEO, LAPSE, YEARS, read_series

DEFAULT_CACHE = GEO / "clim_cache"
SITES = (
    ("shazhong_1667m", "沙中代表点", 1667),
    ("town_1535m", "镇政府基准", 1535),
)
THRESHOLDS = (15, 20, 25)
RUN_WINDOW = 5
MIN_YEAR, MAX_YEAR = 1996, 2025

DEFINITIONS = {
    "temperature": "日平均气温（temperature_2m_mean）经格点高程订正到目标海拔；低温与高温极端统计同样使用经同一公式订正的日最低（temperature_2m_min）与日最高（temperature_2m_max）气温。",
    "elevation_correction_c": "（格点高程 - 目标海拔）* 0.0065 ℃/m",
    "threshold_days": "全年日平均气温 >= 阈值 的天数。",
    "gdd_base_threshold": "以该阈值为基温的全年正积温差：sum(max(日均温 - 阈值, 0))，单位 ℃·日。",
    "five_day_run": "当日及之前 4 日的日均温滑动平均 >= 阈值的全年最长连续段；年初不足 5 日按实际天数计；最长段同长时取先出现的一段；首日、末日为达标日，段长为达标天数。",
    "date_stats": "把各年日期按 2001 年（平年）换算为年内第几天后取分位，再换回月-日；最早/最晚取实际月-日。",
    "percentiles": "p10/median/p90 采用 numpy.percentile 默认线性插值，结果保留 1 位小数。",
    "frost_hot": "霜/低温与高温按经同一高程公式订正的日最低/最高气温计；<=2℃ 只是低温代理指标，不能据此判定实际霜期或终霜日；last_spring_tmin_le_2_date 取每年 1—6 月最后一个 <=2℃ 日，只统计出现过的年份，7—12 月不在该窗口内；tmin_le_2_days 为全年逐日计数。",
}

BOUNDARY = [
    "输入为 Open-Meteo 历史再分析格点缓存（1996—2025，共 10958 天），格点高程 2435 m，经纬度见 inputs.files[].location。",
    "目标海拔温度由固定直减率 0.0065 ℃/m 从格点订正得到，不是沙中地块实测，也不是播种深度地温。",
    "≥15 ℃ 日均温起始日期只说明气温条件，不能替代盐城技术资料要求的终霜后地温稳定 15 ℃ 以上；播种前须实测地温。",
    "年际分布用于描述气候波动，不构成当季产量、回款或扩种依据；地块水、排水、品种、播期、采收人手和买家仍待核。",
]


def require(condition, message):
    if not condition:
        raise ValueError(message)


def r1(value):
    return round(float(value), 1)


def summarize(values):
    arr = np.asarray(values, dtype=float)
    return {
        "mean": r1(arr.mean()),
        "p10": r1(np.percentile(arr, 10)),
        "median": r1(np.median(arr)),
        "p90": r1(np.percentile(arr, 90)),
        "min": r1(arr.min()),
        "max": r1(arr.max()),
    }


def mmdd_ordinal(text):
    month, day = (int(part) for part in text.split("-"))
    if month == 2 and day == 29:
        return date(2001, 3, 1).timetuple().tm_yday
    return date(2001, month, day).timetuple().tm_yday


def ordinal_mmdd(value):
    day = int(round(value))
    day = min(365, max(1, day))
    return date(2001, 1, 1).fromordinal(date(2001, 1, 1).toordinal() + day - 1).strftime("%m-%d")


def summarize_dates(values):
    ordered = sorted(values, key=mmdd_ordinal)
    ordinals = np.asarray([mmdd_ordinal(v) for v in ordered], dtype=float)
    return {
        "earliest": ordered[0],
        "p10": ordinal_mmdd(np.percentile(ordinals, 10)),
        "median": ordinal_mmdd(np.percentile(ordinals, 50)),
        "p90": ordinal_mmdd(np.percentile(ordinals, 90)),
        "latest": ordered[-1],
    }


def load_daily(cache):
    daily = {key: [] for key in DAILY_UNITS}
    sources = []
    for first in range(MIN_YEAR, MAX_YEAR + 1, 5):
        path = cache / f"daily_{first}_{first + 4}.json"
        require(path.is_file(), f"missing cache chunk: {path}")
        series, meta = read_series(path, "daily", first, first + 4, DAILY_UNITS, DAILY_REQUEST)
        for key in daily:
            daily[key].extend(series[key])
        sources.append({
            "file": meta["file"],
            "sha256": meta["sha256"],
            "rows": meta["rows"],
            "first": meta["first"],
            "last": meta["last"],
            "location": [meta["latitude"], meta["longitude"], meta["elevation"]],
        })
    locations = {tuple(item["location"]) for item in sources}
    require(len(locations) == 1, "daily chunks returned different grid locations")
    require(len(daily["time"]) == 10958, "unexpected total day count")
    return daily, sources, list(locations)[0]


def longest_run(flags):
    best_len, best_start, best_end = 0, 0, 0
    current_len, current_start = 0, 0
    for index, flag in enumerate(flags):
        if flag:
            if current_len == 0:
                current_start = index
            current_len += 1
            if current_len > best_len:
                best_len, best_start, best_end = current_len, current_start, index
        else:
            current_len = 0
    return best_len, best_start, best_end


def analyze(tm, tn, tx, dates, height, elevation):
    correction = (height - elevation) * LAPSE
    tmean, tmin, tmax = tm + correction, tn + correction, tx + correction
    years = np.asarray([int(day[:4]) for day in dates])
    by_year = {year: np.flatnonzero(years == year) for year in YEARS}

    thresholds = {}
    for threshold in THRESHOLDS:
        day_counts, gdds, run_lengths = [], [], []
        starts, ends = [], []
        for year in YEARS:
            idx = by_year[year]
            values = tmean[idx]
            day_counts.append(float((values >= threshold).sum()))
            gdds.append(float(np.maximum(values - threshold, 0.0).sum()))
            running = []
            running_sum = 0.0
            for i, value in enumerate(values):
                running_sum += float(value)
                if i >= RUN_WINDOW:
                    running_sum -= float(values[i - RUN_WINDOW])
                running.append(running_sum / min(i + 1, RUN_WINDOW))
            length, start, end = longest_run([value >= threshold for value in running])
            run_lengths.append(float(length))
            if length > 0:
                starts.append(dates[idx[start]][5:])
                ends.append(dates[idx[end]][5:])
        thresholds[str(threshold)] = {
            "days": summarize(day_counts),
            "gdd": summarize(gdds),
            "longest_run_days": summarize(run_lengths),
            "run_years_present": len(starts),
            "run_years_total": len(YEARS),
            "run_start": summarize_dates(starts) if starts else None,
            "run_end": summarize_dates(ends) if ends else None,
        }

    le0, le2, ge25, ge30, spring_le2 = [], [], [], [], []
    for year in YEARS:
        idx = by_year[year]
        low, high = tmin[idx], tmax[idx]
        le0.append(float((low <= 0.0).sum()))
        le2.append(float((low <= 2.0).sum()))
        ge25.append(float((high >= 25.0).sum()))
        ge30.append(float((high >= 30.0).sum()))
        spring = [dates[idx[j]][5:] for j, value in enumerate(low)
                  if value <= 2.0 and int(dates[idx[j]][5:7]) <= 6]
        if spring:
            spring_le2.append(spring[-1])

    frost_hot = {
        "tmin_le_0_days": summarize(le0),
        "tmin_le_2_days": summarize(le2),
        "tmax_ge_25_days": summarize(ge25),
        "tmax_ge_30_days": summarize(ge30),
        "last_spring_tmin_le_2_date": {
            "years_present": len(spring_le2),
            "years_total": len(YEARS),
            **summarize_dates(spring_le2),
        } if spring_le2 else {"years_present": 0, "years_total": len(YEARS)},
    }
    return {
        "elevation_m": elevation,
        "correction_c": round(correction, 3),
        "thresholds": thresholds,
        "frost_hot": frost_hot,
    }


def calculate(cache=DEFAULT_CACHE):
    daily, sources, (latitude, longitude, height) = load_daily(cache)
    dates = daily["time"]
    tm = np.asarray(daily["temperature_2m_mean"], dtype=float)
    tn = np.asarray(daily["temperature_2m_min"], dtype=float)
    tx = np.asarray(daily["temperature_2m_max"], dtype=float)
    sites = []
    for site_id, label, elevation in SITES:
        result = analyze(tm, tn, tx, dates, height, elevation)
        sites.append({"id": site_id, "label": label, **result})
    return {
        "title": "沙中黄秋葵暖季气温筛选（1996—2025 年逐日格点 + 高程订正）",
        "definitions": DEFINITIONS,
        "inputs": {
            "cache_directory": str(cache),
            "files": sources,
            "grid_location_lat_lon_elevation_m": [latitude, longitude, height],
            "lapse_c_per_m": LAPSE,
            "years": f"{MIN_YEAR}-{MAX_YEAR}",
            "days": len(dates),
            "first_day": dates[0],
            "last_day": dates[-1],
        },
        "sites": sites,
        "boundary": BOUNDARY,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, default=DEFAULT_CACHE)
    parser.add_argument("--out", type=Path, default=None, help="write JSON to this file instead of stdout")
    args = parser.parse_args()
    payload = json.dumps(calculate(args.cache), ensure_ascii=False, sort_keys=True, indent=2) + "\n"
    if args.out:
        args.out.write_text(payload, encoding="utf-8", newline="\n")
    else:
        print(payload, end="")


if __name__ == "__main__":
    main()
