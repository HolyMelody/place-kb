# -*- coding: utf-8 -*-
"""取 OSM 底数：地名、道路、水系，落到 C:\tmp\geo\osm\*.json（供图集各部共用）"""
import json, os, subprocess, time

OUT = r"C:\tmp\geo\osm"
os.makedirs(OUT, exist_ok=True)
UA = "Mozilla/5.0 (atlas-research; local)"
EPS = ["https://overpass.kumi.systems/api/interpreter",
       "https://overpass.private.coffee/api/interpreter",
       "https://overpass-api.de/api/interpreter"]
BB = "25.50,100.34,25.80,100.60"


def q(body, cache, force=False):
    p = os.path.join(OUT, cache)
    if os.path.exists(p) and os.path.getsize(p) > 200 and not force:
        return json.load(open(p, encoding="utf-8"))
    for e in EPS:
        r = subprocess.run(["curl", "-s", "-m", "180", "-A", UA, "--data-urlencode", "data=" + body, e],
                           capture_output=True, text=True, encoding="utf-8")
        try:
            d = json.loads(r.stdout)
        except Exception:
            continue
        if d.get("elements"):
            json.dump(d, open(p, "w", encoding="utf-8"), ensure_ascii=False)
            print(cache, "ok", len(d["elements"]), "elements from", e)
            return d
        time.sleep(2)
    raise SystemExit("all mirrors failed for " + cache)


places = q(f'[out:json][timeout:120];(node[place]({BB}););out center tags;', "places.json")
roads = q(f'[out:json][timeout:180];(way[highway]({BB}););out geom tags;', "roads.json")
water = q(f'[out:json][timeout:180];(way[waterway]({BB});way[natural=water]({BB});'
          f'way[landuse=reservoir]({BB});node[man_made=water_works]({BB}););out geom tags;', "water.json")

# 精简：地名表
P = []
for e in places["elements"]:
    t = e.get("tags", {})
    if not t.get("name") or t.get("name") == "村庄":
        continue
    P.append({"name": t["name"], "kind": t.get("place"), "lon": e.get("lon"), "lat": e.get("lat"),
              "alt": t.get("ele")})
P.sort(key=lambda x: x["name"])
json.dump(P, open(os.path.join(OUT, "places_slim.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("地名", len(P))


def ways(d, key, filt=None):
    out = []
    for e in d["elements"]:
        t = e.get("tags", {})
        if "geometry" not in e:
            continue
        if filt and not filt(t):
            continue
        out.append({"name": t.get("name"), "tags": t, "pts": [[round(g["lon"], 5), round(g["lat"], 5)] for g in e["geometry"]]})
    return out


R = ways(roads, "highway")
class_ = {}
for w in R:
    h = w["tags"].get("highway")
    class_[h] = class_.get(h, 0) + 1
print("道路", len(R), class_)
json.dump(R, open(os.path.join(OUT, "roads_slim.json"), "w", encoding="utf-8"), ensure_ascii=False)

W = ways(water, "water")
wt = {}
for w in W:
    k = w["tags"].get("waterway") or ("reservoir" if w["tags"].get("landuse") == "reservoir" else "water")
    wt[k] = wt.get(k, 0) + 1
print("水系", len(W), wt)
json.dump(W, open(os.path.join(OUT, "water_slim.json"), "w", encoding="utf-8"), ensure_ascii=False)
print("done")
