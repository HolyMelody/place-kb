#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Photon 探测：一个目标给多个候选 query，打印落在目标区县内的命中，人工核对后写 points.json。
用法: python photon_probe.py targets.json > probe.txt
targets.json: [{"id":"..","name":"..","queries":[".."],"lat":25.85,"lon":100.58,"county":["宾川县"]}, ...]
"""
import json, sys, time, urllib.parse, urllib.request

PROXY = "http://127.0.0.1:7890"
UA = "PlaceLib-local-offline-map/1.0 (2798425127@qq.com)"
op = urllib.request.build_opener(urllib.request.ProxyHandler({"http": PROXY, "https": PROXY}))


def photon(q, lat, lon):
    u = ("https://photon.komoot.io/api/?q=" + urllib.parse.quote(q)
         + f"&limit=6&lat={lat}&lon={lon}&lang=default")
    req = urllib.request.Request(u, headers={"User-Agent": UA})
    with op.open(req, timeout=40) as r:
        return json.loads(r.read().decode("utf-8")).get("features", [])


def main():
    targets = json.load(open(sys.argv[1], encoding="utf-8"))
    for t in targets:
        print(f"\n### {t['id']} | {t['name']}")
        seen = set()
        for q in t["queries"]:
            try:
                feats = photon(q, t["lat"], t["lon"])
            except Exception as e:
                print(f"  [{q}] ERR {e}")
                time.sleep(1)
                continue
            for f in feats:
                p = f["properties"]
                lon, lat = f["geometry"]["coordinates"][:2]
                county = p.get("county") or ""
                city = p.get("city") or ""
                if t.get("county") and not any(c in county or c in city or c in (p.get("district") or "") for c in t["county"]):
                    continue
                key = (round(lat, 5), round(lon, 5), p.get("name"))
                if key in seen:
                    continue
                seen.add(key)
                print(f"  [{q}] {lat:.6f},{lon:.6f} | {p.get('name')} | type={p.get('type')} osm={p.get('osm_key')}/{p.get('osm_value')} | "
                      f"{p.get('state','')}/{city}/{county}/{p.get('district','')}/{p.get('street','')}{p.get('housenumber','')}")
            time.sleep(0.6)


if __name__ == "__main__":
    main()
