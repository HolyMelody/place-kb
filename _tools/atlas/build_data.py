# -*- coding: utf-8 -*-
"""宾居镇域 DEM 拼接（terrarium z14）+ 天气/空气质量/地震取数"""
import urllib.request, math, io, json, os
import numpy as np
from PIL import Image

OUT = r"C:\tmp\geo"
os.makedirs(OUT, exist_ok=True)

LON0, LON1, LAT0, LAT1 = 100.386, 100.572, 25.572, 25.750
Z = 14


def lon2x(lon, z=Z):
    return (lon + 180) / 360 * 2 ** z


def lat2y(lat, z=Z):
    r = math.radians(lat)
    return (1 - math.log(math.tan(r) + 1 / math.cos(r)) / math.pi) / 2 * 2 ** z


x0, x1 = int(lon2x(LON0)), int(lon2x(LON1))
y0, y1 = int(lat2y(LAT1)), int(lat2y(LAT0))
nx, ny = x1 - x0 + 1, y1 - y0 + 1
print("tiles", nx, "x", ny, "=", nx * ny)

mosaic = np.zeros((ny * 256, nx * 256), dtype=np.float32)
for j, ty in enumerate(range(y0, y1 + 1)):
    for i, tx in enumerate(range(x0, x1 + 1)):
        url = f"https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{Z}/{tx}/{ty}.png"
        for attempt in range(3):
            try:
                d = urllib.request.urlopen(url, timeout=30).read()
                break
            except Exception as e:
                if attempt == 2:
                    raise
        im = np.array(Image.open(io.BytesIO(d)).convert("RGB")).astype(np.float32)
        h = im[:, :, 0] * 256 + im[:, :, 1] + im[:, :, 2] / 256 - 32768
        mosaic[j * 256:(j + 1) * 256, i * 256:(i + 1) * 256] = h

# 裁到 bbox
px_x0 = int((lon2x(LON0) - x0) * 256)
px_x1 = int((lon2x(LON1) - x0) * 256)
px_y0 = int((lat2y(LAT1) - y0) * 256)
px_y1 = int((lat2y(LAT0) - y0) * 256)
dem = mosaic[px_y0:px_y1, px_x0:px_x1]
print("dem", dem.shape, float(dem.min()), float(dem.max()))

# 每像素经纬度步长
mx = (LON1 - LON0) / dem.shape[1]
my = (LAT1 - LAT0) / dem.shape[0]
# 米/像素（中纬度近似）
latm = (LAT0 + LAT1) / 2
sx = mx * 111320 * math.cos(math.radians(latm))
sy = my * 110540
print("m/px", round(sx, 2), round(sy, 2))

np.save(os.path.join(OUT, "dem.npy"), dem.astype(np.float32))
json.dump({"lon0": LON0, "lon1": LON1, "lat0": LAT0, "lat1": LAT1,
           "nx": int(dem.shape[1]), "ny": int(dem.shape[0]),
           "sx": sx, "sy": sy, "zmin": float(dem.min()), "zmax": float(dem.max())},
          open(os.path.join(OUT, "dem_meta.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)

# ================= 天气 =================
LAT, LON = 25.6908, 100.5208
q = (f"https://api.open-meteo.com/v1/forecast?latitude={LAT}&longitude={LON}"
     "&current=temperature_2m,relative_humidity_2m,apparent_temperature,precipitation,"
     "weather_code,cloud_cover,pressure_msl,wind_speed_10m,wind_direction_10m,wind_gusts_10m,"
     "is_day,visibility"
     "&hourly=temperature_2m,precipitation,precipitation_probability,wind_speed_10m,"
     "wind_direction_10m,cloud_cover,relative_humidity_2m,shortwave_radiation,"
     "soil_moisture_0_to_1cm"
     "&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_sum,"
     "precipitation_probability_max,wind_speed_10m_max,wind_gusts_10m_max,sunrise,sunset,"
     "daylight_duration,uv_index_max,shortwave_radiation_sum"
     "&timezone=Asia%2FShanghai&forecast_days=10&past_days=3")
try:
    w = json.load(urllib.request.urlopen(q, timeout=40))
    json.dump(w, open(os.path.join(OUT, "weather.json"), "w", encoding="utf-8"), ensure_ascii=False)
    print("weather ok", w["current"]["temperature_2m"], w["elevation"])
except Exception as e:
    print("weather FAIL", type(e).__name__, e)

aq = (f"https://air-quality-api.open-meteo.com/v1/air-quality?latitude={LAT}&longitude={LON}"
      "&current=pm10,pm2_5,us_aqi,carbon_monoxide,nitrogen_dioxide,ozone,dust,uv_index"
      "&hourly=pm2_5,us_aqi&timezone=Asia%2FShanghai&forecast_days=3")
try:
    a = json.load(urllib.request.urlopen(aq, timeout=40))
    json.dump(a, open(os.path.join(OUT, "air.json"), "w", encoding="utf-8"), ensure_ascii=False)
    print("air ok", a["current"])
except Exception as e:
    print("air FAIL", type(e).__name__, e)

# ================= 地震（USGS） =================
eq = ("https://earthquake.usgs.gov/fdsnws/event/1/query?format=geojson"
      "&starttime=2023-01-01&minlatitude=24.8&maxlatitude=26.7&minlongitude=99.2&maxlongitude=101.6"
      "&minmagnitude=1.5&orderby=time&limit=400")
try:
    e = json.load(urllib.request.urlopen(eq, timeout=60))
    json.dump(e, open(os.path.join(OUT, "quake.json"), "w", encoding="utf-8"), ensure_ascii=False)
    print("quake ok", len(e["features"]))
except Exception as ex:
    print("quake FAIL", type(ex).__name__, ex)
