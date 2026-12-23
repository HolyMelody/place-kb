#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从 Overpass 拉取指定 bbox 内所有带 name 的地物，落 JSON，供本地按名匹配。
用法: python osm_pois.py out.json lat_min lon_min lat_max lon_max
"""
import json, sys, urllib.parse, urllib.request

PROXY = "http://127.0.0.1:7890"
UA = "PlaceLib-local-offline-map/1.0 (contact: 2798425127@qq.com)"
ENDPOINTS = [
    "https://overpass.kumi.systems/api/interpreter",
    "https://overpass-api.de/api/interpreter",
]


def main():
    out, la1, lo1, la2, lo2 = sys.argv[1], *sys.argv[2:6]
    bbox = f"{la1},{lo1},{la2},{lo2}"
    q = f"""[out:json][timeout:180];
(
  node["name"]({bbox});
  way["name"]({bbox});
  relation["name"]({bbox});
);
out center tags;"""
    op = urllib.request.build_opener(
        urllib.request.ProxyHandler({"http": PROXY, "https": PROXY})
    )
    last = None
    for ep in ENDPOINTS:
        try:
            data = urllib.parse.urlencode({"data": q}).encode()
            req = urllib.request.Request(ep, data=data, headers={"User-Agent": UA})
            with op.open(req, timeout=200) as r:
                j = json.loads(r.read().decode("utf-8"))
            els = []
            for e in j.get("elements", []):
                t = e.get("tags", {})
                name = t.get("name")
                if not name:
                    continue
                if "lat" in e:
                    lat, lon = e["lat"], e["lon"]
                elif "center" in e:
                    lat, lon = e["center"]["lat"], e["center"]["lon"]
                else:
                    continue
                els.append({"name": name, "lat": lat, "lon": lon, "type": e["type"],
                            "id": e["id"], "tags": t})
            json.dump({"bbox": bbox, "endpoint": ep, "count": len(els), "elements": els},
                      open(out, "w", encoding="utf-8"), ensure_ascii=False)
            print("OK", ep, len(els))
            return
        except Exception as e:
            last = e
            print("ERR", ep, e)
    raise SystemExit(f"all endpoints failed: {last}")


if __name__ == "__main__":
    main()
