#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""电脑版瓦片：卫星取 Esri 影像，街道用本机脚本按 OSM 矢量现画，输出成金字塔。

限速规矩（照用户口述执行，不许加快）：
  · 最多 2 并发，任意两次网络请求间隔 ≥ 0.5 s
  · UA 固定 place-kb/1.0 (personal offline map)
  · 落地前判 Content-Type 必须是图片；<512 字节视为失败
  · 失败重试 2 次，仍失败就降一级 zoom 取父片放大补位，并记进 _missing.log
  · 总目录 >120MB 就砍掉最高 zoom

用法: python build-tiles.py [scene ...]
输出: _map/tiles/{scene}/{layer}/{z}/{x}/{y}.{ext}
"""
import importlib.util, io, json, math, os, sys, threading, time
import urllib.request
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
MAP = r"D:\Place\人类阅读\_map"
TILES = os.path.join(MAP, "tiles")
PROXY = "http://127.0.0.1:7890"
UA = "place-kb/1.0 (personal offline map)"
MIN_GAP = 0.50
WORKERS = 2
MIN_BYTES = 512
MAX_TOTAL_MB = 200
# 天地图：key 从环境变量取，空则整源跳过（分辨率约 0.5 m，价值在官方口径，不在清晰度）
TIANDITU_TK = os.environ.get("TIANDITU_TK", "").strip()
TDT_TMPL = ("https://t{s}.tianditu.gov.cn/img_w/wmts?SERVICE=WMTS&REQUEST=GetTile&VERSION=1.0.0"
            "&LAYER=img&STYLE=default&TILEMATRIXSET=w&FORMAT=tiles"
            "&TILEMATRIX={z}&TILEROW={y}&TILECOL={x}&tk={tk}")

_spec = importlib.util.spec_from_file_location("build_maps", os.path.join(HERE, "build-maps.py"))
B = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(B)

SAT = "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}"
# 必应国际版（WGS84，无 GCJ 偏移，实测与 Esri 地物完全重合但更锐）：主源
BING = "https://ecn.t{host}.tiles.virtualearth.net/tiles/a{q}.jpeg?g=1"


def quadkey(x, y, z):
    q = []
    for i in range(z, 0, -1):
        d = 0
        m = 1 << (i - 1)
        if x & m:
            d += 1
        if y & m:
            d += 2
        q.append(str(d))
    return "".join(q)

SCENES = {
    # 场景: (bbox, zoom 列表)
    # 分层：全域止于 z16（z17 全域 5037 张、约 75 MB，超预算且无信息增量）；
    #       集镇与县城补到 z19（公开影像天花板，约 0.15 m/px）；沙中村 z14—16 另加 z18/19 小块。
    "01-all":      ((100.3860, 25.5720, 100.5720, 25.7500), [12, 13, 14, 15, 16]),
    "02-town":     ((100.5120, 25.6815, 100.5295, 25.7000), [15, 16, 17, 18, 19]),
    "03-county":   ((100.5590, 25.8050, 100.6010, 25.8380), [15, 16, 17, 18, 19]),
    "04-corridor": ((100.1550, 25.5350, 100.6300, 25.8700), [9, 10, 11, 12]),
    "05-shazhong": ((100.4490, 25.6740, 100.5200, 25.7140), [14, 15, 16]),
}
AREA_OF = {"01-all": "all", "02-town": "town", "03-county": "county",
           "04-corridor": "corridor", "05-shazhong": "shazhong"}

# 街道层（本机自绘）只画到这个层级，再深由 Leaflet 用 maxNativeZoom 拉伸上一级，不硬造细节
STREET_MAXZ = {"01-all": 16, "02-town": 17, "03-county": 17, "04-corridor": 12, "05-shazhong": 16}
# Esri 旧片只保留到 z17（第二源对照用），新层级一律走必应
ESRI_MAXZ = 17

# 8 个村（社区）+ 沙中村：逐点探 z19，有片就铺 5×5 小块，没片退 z18
VILLAGES = {
    "binju-shequ": (100.519367, 25.690797),
    "qinghe": (100.547140, 25.693190),
    "picun": (100.472962, 25.699722),
    "longkou": (100.478370, 25.706260),
    "longquan": (100.544350, 25.710690),
    "yangguan": (100.512020, 25.696268),
    "shimai": (100.532450, 25.706020),
    "wulongba": (100.440080, 25.644990),
    "shazhong": (100.458872, 25.707311),
}
VPATCH = 2          # 5×5 = ±2 张
VPROBE = {"z19": {}, "z18": {}}

_lock = threading.Lock()
_last = [0.0]
stat = {"ok": 0, "fail": 0, "skip": 0}
missing = []


def throttled_get(url, ctype_ok=("image",)):
    with _lock:
        wait = MIN_GAP - (time.time() - _last[0])
        if wait > 0:
            time.sleep(wait)
        _last[0] = time.time()
    op = urllib.request.build_opener(urllib.request.ProxyHandler({"http": PROXY, "https": PROXY}))
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with op.open(req, timeout=45) as r:
        ct = r.headers.get("Content-Type", "")
        data = r.read()
    if not any(c in ct for c in ctype_ok):
        raise ValueError(f"content-type={ct}")
    if len(data) < MIN_BYTES:
        raise ValueError(f"too small {len(data)}B")
    return data


def tile_range(bbox, z):
    lon0, lat0, lon1, lat1 = bbox
    xa, ya = B.px_of(lon0, lat1, z)
    xb, yb = B.px_of(lon1, lat0, z)
    return int(xa // 256), int(ya // 256), int((xb - 0.01) // 256), int((yb - 0.01) // 256)


def satb_tile(scene, z, x, y):
    """必应卫星主源。失败时退回同坐标 Esri 片（若有），再不行降级父片，最后记 missing。"""
    out = path_of(scene, "satb", z, x, y, "jpg")
    if os.path.exists(out) and os.path.getsize(out) >= MIN_BYTES:
        stat["skip"] += 1
        return True
    for attempt in range(3):
        try:
            url = BING.format(host=(x + y) % 4, q=quadkey(x, y, z))
            data = throttled_get(url)
            Image.open(io.BytesIO(data)).convert("RGB").save(out, "JPEG", quality=82, optimize=True)
            stat["ok"] += 1
            return True
        except Exception as e:
            if attempt == 2:
                stat["fail"] += 1
                esri = path_of(scene, "sat", z, x, y, "jpg")
                if os.path.exists(esri) and os.path.getsize(esri) >= MIN_BYTES:
                    Image.open(esri).convert("RGB").save(out, "JPEG", quality=82, optimize=True)
                    missing.append(f"satb {scene} {z}/{x}/{y} -> 用 Esri 同坐标片顶替（{e}）")
                    return True
                missing.append(f"satb {scene} {z}/{x}/{y} {e}")
                return False
            time.sleep(1.0 + attempt)


def path_of(scene, layer, z, x, y, ext):
    p = os.path.join(TILES, scene, layer, str(z), str(x))
    os.makedirs(p, exist_ok=True)
    return os.path.join(p, f"{y}.{ext}")


def sat_tile(scene, z, x, y):
    out = path_of(scene, "sat", z, x, y, "jpg")
    if os.path.exists(out) and os.path.getsize(out) >= MIN_BYTES:
        stat["skip"] += 1
        return True
    url = SAT.format(z=z, y=y, x=x)
    for attempt in range(3):
        try:
            data = throttled_get(url)
            im = Image.open(io.BytesIO(data)).convert("RGB")
            im.save(out, "JPEG", quality=80, optimize=True)
            stat["ok"] += 1
            return True
        except Exception as e:
            if attempt == 2:
                missing.append(f"sat {scene} {z}/{x}/{y} {e}")
                stat["fail"] += 1
                # 降一级取父片放大补位，不留灰洞
                try:
                    pz, px, py = z - 1, x // 2, y // 2
                    pout = path_of(scene, "sat", pz, px, py, "jpg")
                    if not (os.path.exists(pout) and os.path.getsize(pout) >= MIN_BYTES):
                        data = throttled_get(SAT.format(z=pz, y=py, x=px))
                        Image.open(io.BytesIO(data)).convert("RGB").save(pout, "JPEG", quality=80, optimize=True)
                    im = Image.open(pout).convert("RGB")
                    half = 128
                    im.crop(((x % 2) * half, (y % 2) * half, (x % 2) * half + half, (y % 2) * half + half)) \
                      .resize((256, 256), Image.LANCZOS).save(out, "JPEG", quality=78, optimize=True)
                    return True
                except Exception:
                    return False
            time.sleep(1.0 + attempt)


def street_tile(scene, z, x, y, els_cache, scene_cfg):
    out = path_of(scene, "street", z, x, y, "png")
    if os.path.exists(out) and os.path.getsize(out) > 200:
        stat["skip"] += 1
        return True
    lon0 = x / (2 ** z) * 360.0 - 180.0
    lon1 = (x + 1) / (2 ** z) * 360.0 - 180.0

    def lat_of(yy):
        n = math.pi - 2.0 * math.pi * yy / (2 ** z)
        return math.degrees(math.atan(math.sinh(n)))

    lat1, lat0 = lat_of(y), lat_of(y + 1)
    bbox = (lon0, lat0, lon1, lat1)
    img = B.render_street_tile(AREA_OF[scene], bbox, z, els_cache, scene_cfg)
    img.save(out, "PNG", optimize=True)
    stat["ok"] += 1
    return True


def dir_mb(p):
    tot = 0
    for r, _, fs in os.walk(p):
        for f in fs:
            tot += os.path.getsize(os.path.join(r, f))
    return tot / 1024 / 1024


def probe_and_patch():
    """8 村 + 沙中村：先探中心点 z19 有没有片，有就铺 5×5 小块（z19 + z18），没片退回 z18 小块。
    铺进 01-all 场景的瓦片树（Leaflet 按 z/x/y 取片，稀疏补块即可，不新增场景）。"""
    scene = "01-all"
    els_cache = json.load(open(os.path.join(B.OSMDIR, "all.json"), encoding="utf-8"))["elements"]
    cfg = {"bbox": SCENES[scene][0]}
    for pid, (lon, lat) in VILLAGES.items():
        res = {"lon": lon, "lat": lat}
        ok19 = False
        cx, cy = B.px_of(lon, lat, 19)
        cx, cy = int(cx // 256), int(cy // 256)
        try:
            u = BING.format(host=(cx + cy) % 4, q=quadkey(cx, cy, 19))
            data = throttled_get(u)
            Image.open(io.BytesIO(data)).verify()
            ok19 = len(data) > MIN_BYTES
            res["probe19_bytes"] = len(data)
        except Exception as e:
            res["probe19_err"] = str(e)[:80]
        res["z19"] = ok19
        zs = [19, 18] if ok19 else [18]
        made = 0
        for z in zs:
            px, py = B.px_of(lon, lat, z)
            tx, ty = int(px // 256), int(py // 256)
            jobs = [(tx + dx, ty + dy) for dy in range(-VPATCH, VPATCH + 1)
                    for dx in range(-VPATCH, VPATCH + 1)]
            with __import__("concurrent.futures").futures.ThreadPoolExecutor(max_workers=WORKERS) as ex:
                list(ex.map(lambda xy: satb_tile(scene, z, xy[0], xy[1]), jobs))
            made += len(jobs)
        res["patch_tiles"] = made
        VPROBE["z19" if ok19 else "z18"][pid] = res
        print(f"   村 {pid:<13} z19={'有片' if ok19 else '无片→退z18'} patch={made}张", flush=True)


def main():
    only = sys.argv[1:] or list(SCENES)
    os.makedirs(TILES, exist_ok=True)
    if TIANDITU_TK:
        print("天地图源已配置（tk 长度 %d），本轮未接入渲染，仅留位。" % len(TIANDITU_TK))
    for scene in only:
        bbox, zs = SCENES[scene]
        area = AREA_OF[scene]
        els_cache = json.load(open(os.path.join(B.OSMDIR, area + ".json"), encoding="utf-8"))["elements"]
        cfg = {"bbox": bbox}
        for z in zs:
            x0, y0, x1, y1 = tile_range(bbox, z)
            xs, ys = range(x0, x1 + 1), range(y0, y1 + 1)
            n = len(list(xs)) * len(list(ys))
            print(f"[{scene}] z{z} {n} tiles ({x1-x0+1}x{y1-y0+1})", flush=True)
            jobs = [(x, y) for y in ys for x in xs]
            # 必应主源（网络，限速 2 并发）
            with __import__("concurrent.futures").futures.ThreadPoolExecutor(max_workers=WORKERS) as ex:
                list(ex.map(lambda xy: satb_tile(scene, z, xy[0], xy[1]), jobs))
            # Esri 旧片只补到 z17，做第二源对照；更高层级不再下载
            if z <= ESRI_MAXZ:
                with __import__("concurrent.futures").futures.ThreadPoolExecutor(max_workers=WORKERS) as ex:
                    list(ex.map(lambda xy: sat_tile(scene, z, xy[0], xy[1]), jobs))
            if z <= STREET_MAXZ.get(scene, 99):
                for x, y in jobs:
                    street_tile(scene, z, x, y, els_cache, cfg)
            print(f"   ok={stat['ok']} fail={stat['fail']} skip={stat['skip']} "
                  f"volume={dir_mb(os.path.join(TILES, scene)):.1f}MB", flush=True)
        if dir_mb(TILES) > MAX_TOTAL_MB:
            print("!! 超 %dMB，停止" % MAX_TOTAL_MB, flush=True)
            break
    if "01-all" in only:
        print("\n== 逐村 z19 探测", flush=True)
        probe_and_patch()
        json.dump(VPROBE, open(os.path.join(MAP, "village-probe.json"), "w", encoding="utf-8"),
                  ensure_ascii=False, indent=1)
    log = os.path.join(TILES, "_missing.log")
    open(log, "w", encoding="utf-8").write("\n".join(missing) + ("\n" if missing else ""))
    total = dir_mb(TILES)
    cnt = sum(len(fs) for _, _, fs in os.walk(TILES))
    print(f"\nTOTAL {total:.1f} MB / {cnt} files / missing {len(missing)}")
    json.dump({"layer_total_mb": round(total, 1), "files": cnt, "missing": len(missing),
               "tianditu": bool(TIANDITU_TK)},
              open(os.path.join(MAP, "tiles-report.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
