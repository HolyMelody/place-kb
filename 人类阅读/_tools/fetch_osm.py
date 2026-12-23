#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""抓 OSM 矢量要素（路网/水系/居民地/地名点），落 _tools/osmdata/{area}.json，供自绘街道图。
用法: python fetch_osm.py [area ...]      不带参数=全部
"""
import json, os, sys, time, urllib.parse, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "osmdata")
PROXY = "http://127.0.0.1:7890"
UA = "PlaceLib-local-offline-map/1.0 (contact: 2798425127@qq.com)"
MIRRORS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
    "https://z.overpass-api.de/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
]

AREAS = {
    # name: (lat_min, lon_min, lat_max, lon_max, 是否要建筑)
    "all":      (25.5520, 100.3650, 25.7680, 100.5950, False),
    "town":     (25.6790, 100.5030, 25.7060, 100.5370, True),
    "county":   (25.7970, 100.5500, 25.8460, 100.6120, True),
    "shazhong": (25.6800, 100.4380, 25.7210, 100.5340, True),
    "corridor": (25.5150, 100.1300, 25.8850, 100.6500, False),
}


def query(bbox, buildings):
    s, w, n, e = bbox
    b = f"{s},{w},{n},{e}"
    parts = [
        f'way["highway"]({b});',
        f'way["waterway"]({b});',
        f'way["natural"="water"]({b});',
        f'way["landuse"~"^(reservoir|residential|industrial|farmland)$"]({b});',
        f'node["place"~"^(city|town|village|hamlet|suburb|neighbourhood|locality)$"]({b});',
    ]
    if buildings:
        parts.append(f'way["building"]({b});')
    body = "\n  ".join(parts)
    return f"[out:json][timeout:180];\n(\n  {body}\n);\nout geom;"


def fetch(area):
    bbox, bld = AREAS[area][:4], AREAS[area][4]
    q = query(bbox, bld)
    last = None
    for attempt in range(6):
        for m in MIRRORS:
            try:
                data = urllib.parse.urlencode({"data": q}).encode()
                op = urllib.request.build_opener(urllib.request.ProxyHandler({"http": PROXY, "https": PROXY}))
                req = urllib.request.Request(m, data=data, headers={"User-Agent": UA})
                with op.open(req, timeout=200) as r:
                    raw = r.read().decode("utf-8", "replace")
                if not raw.lstrip().startswith("{"):
                    last = f"{m}: non-json ({len(raw)}B)"
                    continue
                j = json.loads(raw)
                els = j.get("elements", [])
                if not els:
                    last = f"{m}: 0 elements"
                    continue
                os.makedirs(OUT, exist_ok=True)
                json.dump({"area": area, "bbox": bbox, "element_count": len(els), "elements": els},
                          open(os.path.join(OUT, area + ".json"), "w", encoding="utf-8"), ensure_ascii=False)
                print(f"  {area}: {len(els)} elements from {m}")
                return True
            except Exception as e:
                last = f"{m}: {e}"
                continue
        print(f"  retry {area} ({attempt+1}) last={last}")
        time.sleep(3 + attempt * 3)
    print(f"  FAIL {area}: {last}")
    return False


def main():
    args = sys.argv[1:] or list(AREAS)
    for a in args:
        print(f"== {a}")
        p = os.path.join(OUT, a + ".json")
        if os.path.exists(p) and os.path.getsize(p) > 1000:
            print("  cached")
            continue
        fetch(a)
        time.sleep(2)


if __name__ == "__main__":
    main()
