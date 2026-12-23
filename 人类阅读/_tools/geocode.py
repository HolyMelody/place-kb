#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""用 Nominatim 批量地理编码（走本机 7890 代理），结果落 JSON。
用法: python geocode.py out.json "query1" "query2" ...
已查过的 query 直接复用 out.json 里的结果，不重复请求。
"""
import json, os, sys, time, urllib.parse, urllib.request

PROXY = "http://127.0.0.1:7890"
UA = "PlaceLib-local-offline-map/1.0 (contact: 2798425127@qq.com)"


def get(url):
    op = urllib.request.build_opener(
        urllib.request.ProxyHandler({"http": PROXY, "https": PROXY})
    )
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "zh-CN,zh"})
    with op.open(req, timeout=40) as r:
        return json.loads(r.read().decode("utf-8"))


def main():
    out = sys.argv[1]
    queries = sys.argv[2:]
    db = {}
    if os.path.exists(out):
        db = json.load(open(out, encoding="utf-8"))
    for q in queries:
        if q in db and db[q].get("lat"):
            print("skip", q)
            continue
        url = ("https://nominatim.openstreetmap.org/search?q="
               + urllib.parse.quote(q)
               + "&format=json&limit=5&accept-language=zh&addressdetails=1")
        try:
            res = get(url)
        except Exception as e:
            print("ERR", q, e)
            db[q] = {"lat": None, "error": str(e)}
            json.dump(db, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            time.sleep(1.2)
            continue
        if res:
            hits = [{"lat": float(h["lat"]), "lon": float(h["lon"]),
                     "class": h.get("class"), "type": h.get("type"),
                     "name": h.get("name"), "display": h["display_name"]} for h in res]
            db[q] = dict(hits[0])
            db[q]["candidates"] = [dict(h) for h in hits]
            print("OK  ", q, "->", hits[0]["lat"], hits[0]["lon"], "|", hits[0]["type"], "|", hits[0]["display"][:70])
        else:
            db[q] = {"lat": None, "display": None, "note": "no result"}
            print("MISS", q)
        json.dump(db, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        time.sleep(1.2)


if __name__ == "__main__":
    main()
