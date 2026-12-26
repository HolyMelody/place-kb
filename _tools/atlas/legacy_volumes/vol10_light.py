# -*- coding: utf-8 -*-
"""
室内采光时数（几何上限）：南窗 + 挑檐，按太阳位置逐时判定直射是否进入室内地面。
口径：
  - 纬度 25.6908、经度 100.5208、时区 +8（镇址像素）
  - 窗洞：窗台 0.90 m、窗顶 2.40 m（窗高 1.50 m）、窗宽 1.20 m；房间进深 4.00 m
  - 挑檐：出檐 0.60 m（南向）；另有"无挑檐"一列作对照
  - 判定：太阳在地平线上、位于窗面法线前方（|方位差|<90°）、
          且直射光线穿过窗顶后落到室内地面的水平距离 D = 窗顶高 / tan(高度角) ≤ 房间进深
          → 记为"直射进入室内"；窗台高度决定光线是否打到地面而非被窗台以下墙挡住
          （窗台 0.90 m：只有当 D' = (窗顶-窗台)/tanα ≥ 地面可及区起点时才打在地面，本脚本按"进入室内"计）
  - 挑檐遮挡：出檐 0.60 m，阴影垂深 = 0.60 * tan(高度角)；≥ 窗高 1.50 m 时整窗被遮 → 该时不计
  - 晴空 = 纯几何；校准 = 晴空 × 0.7193（沿用第十册时数折算系数，县站 2719 h ÷ 模型均值 3780 h）
不包含：玻璃透射率、室内反射、室内遮挡、室内照度（勒克斯）、采光系数。
"""
import json, math, os

LAT, LON, TZ = 25.6908, 100.5208, 8.0
SILL, HEAD, ROOM = 0.90, 2.40, 4.00
EAVE = 0.60
F_CAL = 0.7193
STEP_MIN = 10

def sun_pos(doy, hour_local):
    """NOAA 简化太阳位置；返回 (高度角°, 方位角°(北0,顺时针))"""
    g = 2 * math.pi / 365.0 * (doy - 1 + (hour_local - 12) / 24.0)
    decl = (0.006918 - 0.399912 * math.cos(g) + 0.070257 * math.sin(g)
            - 0.006758 * math.cos(2 * g) + 0.000907 * math.sin(2 * g)
            - 0.002697 * math.cos(3 * g) + 0.00148 * math.sin(3 * g))
    eot = 229.18 * (0.000075 + 0.001868 * math.cos(g) - 0.032077 * math.sin(g)
                    - 0.014615 * math.cos(2 * g) - 0.040849 * math.sin(2 * g))
    solar_time = hour_local + (4 * (LON - 15 * TZ) + eot) / 60.0
    ha = math.radians(15.0 * (solar_time - 12.0))
    la = math.radians(LAT)
    cosz = math.sin(la) * math.sin(decl) + math.cos(la) * math.cos(decl) * math.cos(ha)
    cosz = max(-1.0, min(1.0, cosz))
    alt = math.asin(cosz)
    # 方位角
    sin_az = -math.cos(decl) * math.sin(ha)
    cos_az = (math.sin(decl) * math.cos(la) - math.cos(decl) * math.sin(la) * math.cos(ha))
    az = math.degrees(math.atan2(sin_az, cos_az)) % 360.0
    return math.degrees(alt), az

def month_hours(mon, use_eave, window_az=180.0):
    days = (31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)[mon - 1]
    doy_mid = sum((31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)[:mon - 1]) + days / 2.0
    h = 0.0
    t = 0.0
    while t < 24:
        alt, az = sun_pos(doy_mid, t)
        if alt > 0:
            d_az = abs(((az - window_az + 180) % 360) - 180)
            if d_az < 90:
                D = HEAD / math.tan(math.radians(alt))
                ok = D <= ROOM
                if ok and use_eave:
                    shadow = EAVE * math.tan(math.radians(alt))
                    if shadow >= (HEAD - SILL):
                        ok = False
                if ok:
                    h += STEP_MIN / 60.0
        t += STEP_MIN / 60.0
    return h * days

res = {"meta": {"lat": LAT, "lon": LON, "sill": SILL, "head": HEAD, "room": ROOM,
                "eave": EAVE, "f_cal": F_CAL, "step_min": STEP_MIN,
                "note": "南窗（方位 180°）、无玻璃、无室内遮挡的几何上限；晴空与校准两套；不计玻璃与勒克斯"},
       "months": {}}
tot_free = tot_eave = tot_free_cal = tot_eave_cal = 0.0
for m in range(1, 13):
    free = month_hours(m, False)
    eave = month_hours(m, True)
    res["months"][m] = {"no_eave_sky": round(free, 1), "no_eave_cal": round(free * F_CAL, 1),
                        "eave06_sky": round(eave, 1), "eave06_cal": round(eave * F_CAL, 1)}
    tot_free += free; tot_eave += eave
    tot_free_cal += free * F_CAL; tot_eave_cal += eave * F_CAL

res["annual"] = {"no_eave_sky": round(tot_free, 1), "no_eave_cal": round(tot_free_cal, 1),
                 "eave06_sky": round(tot_eave, 1), "eave06_cal": round(tot_eave_cal, 1),
                 "eave_loss_pct": round((1 - tot_eave / tot_free) * 100, 1)}

os.makedirs(r"C:\tmp\geo\vol10", exist_ok=True)
out = r"C:\tmp\geo\vol10\light10.json"
json.dump(res, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(json.dumps(res, ensure_ascii=False, indent=1))
print("saved", out)
