# -*- coding: utf-8 -*-
"""把 _tools/points.json 转成电脑版前端用的 _map/points.json（统一 WGS84）。

两版共用同一份源：手机版的标注由 gen-table.py / build-maps.py 读同一份 points.json 得到，
这里只做坐标基准换算，不改动任何原始值，源里的 datum 与 src 原样保留在输出里以便追溯。
"""
import importlib.util, json, os

HERE = os.path.dirname(os.path.abspath(__file__))
MAP = r"D:\Place\人类阅读\_map"

spec = importlib.util.spec_from_file_location("build_maps", os.path.join(HERE, "build-maps.py"))
B = importlib.util.module_from_spec(spec)
spec.loader.exec_module(B)

src = json.load(open(os.path.join(HERE, "points.json"), encoding="utf-8"))
out = []
for p in src["points"]:
    lon, lat = p["lon"], p["lat"]
    if p.get("datum") == "gcj02":
        lon, lat = B.gcj_to_wgs(lon, lat)
    out.append({
        "id": p["id"], "name": p["name"], "short": p["short"],
        "lon": round(lon, 6), "lat": round(lat, 6),
        "group": p["group"], "addr": p.get("addr", ""), "phone": p.get("phone", "未取得"),
        "accuracy": p.get("accuracy", ""), "acc_m": p.get("acc_m"), "acc_note": p.get("acc_note", ""),
        "phone_note": p.get("phone_note", ""),
        "datum_src": p.get("datum", "wgs84"), "src": p.get("src", ""),
    })

doc = {
    "meta": {
        "built": src["meta"]["built"],
        "crs": "EPSG:4326 / WGS84（全部点已换算到与瓦片同一坐标系）",
        "convert_note": "源条目 datum=gcj02 的按标准迭代反解换成 WGS84；datum=wgs84 的原样保留。",
        "accuracy": src["meta"].get("accuracy_note", ""),
        "phone_note": src["meta"]["phone_note"],
        "count": len(out),
    },
    "points": out,
}
p = os.path.join(MAP, "points.json")
json.dump(doc, open(p, "w", encoding="utf-8", newline="\n"), ensure_ascii=False, indent=1)
print("wrote", p, len(out), "points")

# 镇界也带一份，前端叠加用（源：_tools/_bj.json，Nominatim polygon_geojson）
bj = os.path.join(HERE, "_bj.json")
if os.path.exists(bj):
    gj = json.load(open(bj, encoding="utf-8"))
    # _bj.json 可能是 Geometry / 单个 Feature / FeatureCollection，统一成 FeatureCollection
    if isinstance(gj, list):
        gj = {"type": "FeatureCollection", "features": gj}
    elif gj.get("type") == "Feature":
        gj = {"type": "FeatureCollection", "features": [gj]}
    elif gj.get("type") not in (None, "FeatureCollection"):
        gj = {"type": "FeatureCollection",
              "features": [{"type": "Feature", "properties": {}, "geometry": gj}]}
    gj["_note"] = "宾居镇行政范围示意（Nominatim/OSM polygon_geojson，非勘界成果），坐标 WGS84"
    json.dump(gj, open(os.path.join(MAP, "boundary.json"), "w", encoding="utf-8", newline="\n"),
              ensure_ascii=False)
    print("wrote boundary.json")

# 街巷编号层：源在 _tools/streets.json（gen-streets.py 生成），前端 overlay 与出图共用同一份
import shutil
sp = os.path.join(HERE, "streets.json")
if os.path.exists(sp):
    shutil.copyfile(sp, os.path.join(MAP, "streets.json"))
    print("wrote streets.json")
