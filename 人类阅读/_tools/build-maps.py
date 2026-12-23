#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""宾川离线地图构建器（全自制）

两条腿：
  街道图 —— 自绘：Overpass 取 OSM 矢量（路网/水系/居民地/地名），PIL 按米制宽度渲染成纸质风底图；
  卫星图 —— Esri World_Imagery 瓦片，拼接后按 bbox 精确裁切；
  地形晕渲 —— Esri World_Shaded_Relief，看坝区与半山区。
三层共用同一投影与同一标注层（点位来自 points.json，坐标一律现查现记）。

用法：
  python fetch_osm.py            # 先取矢量（有缓存则跳过）
  python build-maps.py           # 全部场景
  python build-maps.py 02 03     # 只做指定场景
"""
import importlib.util, io, json, math, os, sys, time
from concurrent.futures import ThreadPoolExecutor
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = r"D:\Place\人类阅读\img\maps"
CACHE = os.path.join(HERE, "tilecache")
OSMDIR = os.path.join(HERE, "osmdata")
PROXY = "http://127.0.0.1:7890"
UA = "PlaceLib-local-offline-map/1.0 (contact: 2798425127@qq.com)"
TILE = 256

RASTER = {
    "sat": dict(url="https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
                attr="影像 © Esri, Maxar, Earthstar Geographics", maxz=18, veil=0.14),
    # 必应国际版：WGS84、无 GCJ 偏移，实测与 Esri 地物重合但更锐，作主源
    "satb": dict(url="BING", attr="影像 © Microsoft（Bing Maps 国际版）", maxz=18, veil=0.05),
    "relief": dict(url="https://server.arcgisonline.com/ArcGIS/rest/services/World_Shaded_Relief/MapServer/tile/{z}/{y}/{x}",
                   attr="晕渲 © Esri, HERE, Garmin", maxz=13, veil=0.30),
}
BING_T = "https://ecn.t{host}.tiles.virtualearth.net/tiles/a{q}.jpeg?g=1"


def _quadkey(x, y, z):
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

FONT_R = r"C:\Windows\Fonts\msyh.ttc"
FONT_B = r"C:\Windows\Fonts\msyhbd.ttc"
INK = (28, 25, 21)
W_LIM = 2048
H_LIM = 2048
GROUP_COLOR = {"town": (152, 58, 40), "county": (34, 60, 96), "village": (54, 88, 64), "state": (108, 58, 96)}

# —— 街道图配色（同站点米色纸感） ——
C_BG = (251, 249, 243)
C_RES = (243, 237, 224)
C_IND = (236, 231, 223)
C_BLD = (232, 224, 212)
C_BLD_L = (215, 205, 190)
C_WATER = (206, 224, 232)
C_WATER_L = (166, 198, 212)
C_ROAD_FILL = {"motorway": (232, 160, 106), "trunk": (232, 160, 106), "primary": (238, 189, 142),
               "secondary": (243, 210, 172), "tertiary": (247, 227, 202), "unclassified": (255, 255, 255),
               "residential": (255, 255, 255), "living_street": (255, 255, 255), "service": (253, 252, 248),
               "track": (216, 205, 186), "path": (203, 191, 168), "footway": (203, 191, 168),
               "motorway_link": (232, 160, 106), "trunk_link": (232, 160, 106),
               "primary_link": (238, 189, 142), "secondary_link": (243, 210, 172), "tertiary_link": (247, 227, 202)}
C_CASE = (201, 189, 169)
C_CASE_MID = (188, 143, 108)
ROAD_M = {"motorway": 15, "trunk": 13, "primary": 11, "secondary": 9, "tertiary": 7.5,
          "unclassified": 6, "residential": 6, "living_street": 5, "service": 4,
          "track": 3, "path": 2, "footway": 2, "motorway_link": 10, "trunk_link": 9,
          "primary_link": 8, "secondary_link": 7, "tertiary_link": 6}
ROAD_Z = {"motorway": 6, "trunk": 7, "primary": 8, "motorway_link": 8, "trunk_link": 8,
          "secondary": 9, "primary_link": 10, "secondary_link": 10, "tertiary": 11,
          "tertiary_link": 12, "unclassified": 12, "residential": 12, "living_street": 13,
          "service": 14, "track": 13, "path": 14, "footway": 14}
ROAD_RANK = {k: i for i, k in enumerate(["footway", "path", "track", "service", "living_street",
                                         "residential", "unclassified", "tertiary", "tertiary_link",
                                         "secondary", "secondary_link", "primary", "primary_link",
                                         "trunk", "trunk_link", "motorway", "motorway_link"])}


# ---------------------------------------------------------------- 投影（支持小数级 zoom）
def px_of(lon, lat, z):
    s = TILE * (2.0 ** z)
    x = (lon + 180.0) / 360.0 * s
    r = math.radians(lat)
    y = (1.0 - math.log(math.tan(r) + 1.0 / math.cos(r)) / math.pi) / 2.0 * s
    return x, y


def mpp(lat, z):
    return 156543.03392 * math.cos(math.radians(lat)) / (2.0 ** z)


# ---------------------------------------------------------------- 坐标基准
def _out_of_china(lon, lat):
    return not (72.004 <= lon <= 137.8347 and 0.8293 <= lat <= 55.8271)


def _tlat(x, y):
    ret = -100.0 + 2.0 * x + 3.0 * y + 0.2 * y * y + 0.1 * x * y + 0.2 * math.sqrt(abs(x))
    ret += (20.0 * math.sin(6.0 * x * math.pi) + 20.0 * math.sin(2.0 * x * math.pi)) * 2.0 / 3.0
    ret += (20.0 * math.sin(y * math.pi) + 40.0 * math.sin(y / 3.0 * math.pi)) * 2.0 / 3.0
    ret += (160.0 * math.sin(y / 12.0 * math.pi) + 320 * math.sin(y * math.pi / 30.0)) * 2.0 / 3.0
    return ret


def _tlng(x, y):
    ret = 300.0 + x + 2.0 * y + 0.1 * x * x + 0.1 * x * y + 0.1 * math.sqrt(abs(x))
    ret += (20.0 * math.sin(6.0 * x * math.pi) + 20.0 * math.sin(2.0 * x * math.pi)) * 2.0 / 3.0
    ret += (20.0 * math.sin(x * math.pi) + 40.0 * math.sin(x / 3.0 * math.pi)) * 2.0 / 3.0
    ret += (150.0 * math.sin(x / 12.0 * math.pi) + 300.0 * math.sin(x / 30.0 * math.pi)) * 2.0 / 3.0
    return ret


_A = 6378245.0
_EE = 0.00669342162296594323


def wgs_to_gcj(lon, lat):
    if _out_of_china(lon, lat):
        return lon, lat
    dlat = _tlat(lon - 105.0, lat - 35.0)
    dlon = _tlng(lon - 105.0, lat - 35.0)
    rad = math.radians(lat)
    magic = 1 - _EE * math.sin(rad) ** 2
    sq = math.sqrt(magic)
    dlat = (dlat * 180.0) / ((_A * (1 - _EE)) / (magic * sq) * math.pi)
    dlon = (dlon * 180.0) / (_A / sq * math.cos(rad) * math.pi)
    return lon + dlon, lat + dlat


def gcj_to_wgs(lon, lat):
    if _out_of_china(lon, lat):
        return lon, lat
    wlon, wlat = lon, lat
    for _ in range(40):
        glon, glat = wgs_to_gcj(wlon, wlat)
        dlon, dlat = glon - lon, glat - lat
        wlon -= dlon
        wlat -= dlat
        if abs(dlon) < 1e-10 and abs(dlat) < 1e-10:
            break
    return round(wlon, 7), round(wlat, 7)


# ---------------------------------------------------------------- 栅格瓦片
def _get(url, timeout=45):
    import urllib.request
    op = urllib.request.build_opener(urllib.request.ProxyHandler({"http": PROXY, "https": PROXY}))
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with op.open(req, timeout=timeout) as r:
        return r.read()


class ParentTile:
    def __init__(self, im, dx, dy):
        half = im.size[0] // 2
        self.im = im.crop((dx * half, dy * half, dx * half + half, dy * half + half)).resize((TILE, TILE), Image.LANCZOS)


def get_tile(base, z, x, y):
    p = os.path.join(CACHE, base, str(z), str(x), f"{y}.png")
    if os.path.exists(p) and os.path.getsize(p) > 0:
        return Image.open(p).convert("RGB")
    tpl = RASTER[base]["url"]
    if tpl == "BING":
        url = BING_T.format(host=(x + y) % 4, q=_quadkey(x, y, z))
    else:
        url = tpl.format(z=z, x=x, y=y) if "{x}/{y}" in tpl else tpl.format(z=z, y=y, x=x)
    err = None
    for i in range(3):
        try:
            data = _get(url)
            if len(data) < 100:
                raise ValueError("too small")
            os.makedirs(os.path.dirname(p), exist_ok=True)
            open(p, "wb").write(data)
            return Image.open(io.BytesIO(data)).convert("RGB")
        except Exception as e:
            err = e
            time.sleep(0.7 * (i + 1))
    if z > 0:
        try:
            return ParentTile(get_tile(base, z - 1, x // 2, y // 2), x % 2, y % 2).im
        except Exception:
            pass
    print(f"    ! tile {base}/{z}/{x}/{y} {err}")
    return Image.new("RGB", (TILE, TILE), (236, 233, 226))


def mosaic(base, z, x0, y0, x1, y1):
    img = Image.new("RGB", ((x1 - x0 + 1) * TILE, (y1 - y0 + 1) * TILE), (255, 255, 255))
    jobs = [(x, y) for y in range(y0, y1 + 1) for x in range(x0, x1 + 1)]
    with ThreadPoolExecutor(max_workers=6) as ex:
        futs = {ex.submit(get_tile, base, z, x, y): (x, y) for x, y in jobs}
        for f in futs:
            x, y = futs[f]
            try:
                img.paste(f.result(), ((x - x0) * TILE, (y - y0) * TILE))
            except Exception as e:
                print("    ! ", e)
    return img


def raster_layer(base, bbox, W, H, z_f):
    z_r = min(int(math.ceil(z_f - 1e-9)), RASTER[base]["maxz"])
    z_r = max(z_r, int(math.floor(z_f)))
    lon0, lat0, lon1, lat1 = bbox
    xa, ya = px_of(lon0, lat1, z_r)
    xb, yb = px_of(lon1, lat0, z_r)
    tx0, ty0 = int(xa // TILE), int(ya // TILE)
    tx1, ty1 = int((xb - 0.01) // TILE), int((yb - 0.01) // TILE)
    print(f"    raster {base} z{z_r} tiles={(tx1-tx0+1)*(ty1-ty0+1)}")
    mos = mosaic(base, z_r, tx0, ty0, tx1, ty1)
    box = (xa - tx0 * TILE, ya - ty0 * TILE, xb - tx0 * TILE, yb - ty0 * TILE)
    im = mos.crop(tuple(int(round(v)) for v in box))
    if im.size != (W, H):
        im = im.resize((W, H), Image.LANCZOS)
    veil = RASTER[base].get("veil", 0)
    if veil:
        im = Image.blend(im, Image.new("RGB", im.size, (252, 250, 246)), veil)
    return im


# ---------------------------------------------------------------- 矢量街道渲染
def _way_px(way, z, ox, oy):
    pts = []
    for g in way.get("geometry", []):
        x, y = px_of(g["lon"], g["lat"], z)
        pts.append((x - ox, y - oy))
    return pts


def _in_view(pts, W, H, pad=60):
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return not (max(xs) < -pad or min(xs) > W + pad or max(ys) < -pad or min(ys) > H + pad)


def _rot_text(base_img, xy, text, font, fill, angle, stroke=(255, 255, 255), sw=3):
    tmp_w = int(len(text) * font.size * 1.15) + 40
    tmp = Image.new("RGBA", (tmp_w, font.size * 3), (0, 0, 0, 0))
    d = ImageDraw.Draw(tmp)
    d.text((20, font.size * 0.7), text, font=font, fill=fill, stroke_width=sw, stroke_fill=stroke)
    tmp = tmp.rotate(angle, expand=True, resample=Image.BICUBIC)
    base_img.paste(tmp, (int(xy[0] - tmp.width / 2), int(xy[1] - tmp.height / 2)), tmp)


def render_street(area, bbox, W, H, z, scene):
    lon0, lat0, lon1, lat1 = bbox
    ox, oy = px_of(lon0, lat1, z)
    res = mpp((lat0 + lat1) / 2, z)
    data = json.load(open(os.path.join(OSMDIR, area + ".json"), encoding="utf-8"))
    els = data["elements"]
    img = Image.new("RGB", (W, H), C_BG)
    d = ImageDraw.Draw(img, "RGBA")

    def pw(m):
        return max(1.0, m / res)

    # 1 面状：居民地/工业用地
    for e in els:
        t = e.get("tags", {})
        lu = t.get("landuse")
        if lu in ("residential", "industrial", "farmland") and e.get("geometry"):
            pts = _way_px(e, z, ox, oy)
            if len(pts) > 2 and _in_view(pts, W, H):
                d.polygon(pts, fill=C_RES if lu == "residential" else C_IND)
    # 2 建筑
    if any("building" in e.get("tags", {}) for e in els):
        for e in els:
            t = e.get("tags", {})
            if "building" in t and e.get("geometry"):
                pts = _way_px(e, z, ox, oy)
                if len(pts) > 2 and _in_view(pts, W, H):
                    d.polygon(pts, fill=C_BLD, outline=C_BLD_L)
    # 3 水面
    for e in els:
        t = e.get("tags", {})
        if t.get("natural") == "water" and e.get("geometry"):
            pts = _way_px(e, z, ox, oy)
            if len(pts) > 2 and _in_view(pts, W, H):
                d.polygon(pts, fill=C_WATER, outline=C_WATER_L)
    # 4 水系线
    for e in els:
        t = e.get("tags", {})
        wt = t.get("waterway")
        if wt and e.get("geometry"):
            pts = _way_px(e, z, ox, oy)
            if len(pts) > 1 and _in_view(pts, W, H):
                w = 2.6 if wt == "river" else 1.5
                d.line(pts, fill=C_WATER_L, width=max(1, int(round(pw(w)))), joint="curve")

    # 5 道路（先描边，再填色；按等级由低到高，主干压在上层）
    roads = []
    for e in els:
        t = e.get("tags", {})
        hw = t.get("highway")
        if not hw or hw not in ROAD_RANK:
            continue
        if z < ROAD_Z.get(hw, 99):
            continue
        pts = _way_px(e, z, ox, oy)
        if len(pts) < 2 or not _in_view(pts, W, H):
            continue
        roads.append((ROAD_RANK[hw], hw, t, pts))
    roads.sort(key=lambda r: r[0])
    for rank, hw, t, pts in roads:
        w = pw(ROAD_M.get(hw, 5))
        case = pw(ROAD_M.get(hw, 5) + 2.6)
        mid = hw in ("motorway", "trunk", "primary", "motorway_link", "trunk_link")
        col = C_CASE_MID if mid else C_CASE
        if hw in ("track", "path", "footway"):
            d.line(pts, fill=(190, 179, 160), width=max(1, int(round(w))), joint="curve")
        else:
            d.line(pts, fill=col, width=max(2, int(round(case))), joint="curve")
    for rank, hw, t, pts in roads:
        w = pw(ROAD_M.get(hw, 5))
        col = C_ROAD_FILL.get(hw, (255, 255, 255))
        if hw in ("track", "path", "footway"):
            continue
        d.line(pts, fill=col, width=max(1, int(round(w))), joint="curve")

    # 6 地名点（OSM place）——低 zoom 只留城镇级，避免小地名糊成一片
    f_p = {}
    placed = []
    if z < 11.5:
        pl_ok = ("city", "town")
    elif z < 13.2:
        pl_ok = ("city", "town")
    else:
        pl_ok = ("city", "town", "village", "hamlet", "suburb", "neighbourhood", "locality")
    for e in els:
        t = e.get("tags", {})
        pl = t.get("place")
        if not pl or not e.get("lat") or pl not in pl_ok:
            continue
        size = {"city": 30, "town": 27, "village": 23, "hamlet": 20, "suburb": 22,
                "neighbourhood": 20, "locality": 19}.get(pl, 19)
        size = int(round(size * W / 2048.0))
        if size not in f_p:
            f_p[size] = ImageFont.truetype(FONT_B if pl in ("city", "town") else FONT_R, size)
        x, y = px_of(e["lon"], e["lat"], z)
        x, y = x - ox, y - oy
        if -30 < x < W + 30 and -30 < y < H + 30:
            col = (74, 68, 60) if pl in ("city", "town") else (105, 98, 88)
            name_t = t.get("name", "")
            tb = d.textbbox((x + 8, y - size * 0.62), name_t, font=f_p[size])
            bx = (tb[0] - 2, tb[1] - 2, tb[2] + 2, tb[3] + 2)
            if all(not (bx[0] < p[2] and bx[2] > p[0] and bx[1] < p[3] and bx[3] > p[1]) for p in placed):
                d.text((x + 8, y - size * 0.62), name_t, font=f_p[size], fill=col,
                       stroke_width=max(2, size // 9), stroke_fill=(255, 255, 255))
                placed.append(bx)

    # 7 路名（沿路旋转）
    named = [r for r in roads if r[2].get("name") and r[1] not in ("footway", "path", "service", "track")]
    named.sort(key=lambda r: -r[0])
    fonts = {}
    lab_n = 0
    for rank, hw, t, pts in named:
        if z < 11.5 and rank < ROAD_RANK["primary"]:
            continue
        if z < 13 and rank < ROAD_RANK["secondary"]:
            continue
        if lab_n >= (18 if z < 13 else 45):
            break
        segs = list(zip(pts, pts[1:]))
        L = sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in segs)
        big = rank >= ROAD_RANK["secondary"]
        fs = int(round((23 if big else 20) * W / 2048.0))
        if fs not in fonts:
            fonts[fs] = ImageFont.truetype(FONT_R, fs)
        if L < (520 if z < 13 else 240):
            continue
        marks = [0.5] if L < 900 else [0.35, 0.75]
        for frac in marks:
            target = L * frac
            run = 0
            for a, b in segs:
                d_ = math.hypot(b[0] - a[0], b[1] - a[1])
                if run + d_ >= target and d_ > 4:
                    k = (target - run) / d_
                    cx, cy = a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k
                    ang = math.degrees(math.atan2(b[1] - a[1], b[0] - a[0]))
                    if ang > 90:
                        ang -= 180
                    elif ang < -90:
                        ang += 180
                    tw = len(t["name"]) * fs * 1.02 + 8
                    box = (cx - tw / 2, cy - fs, cx + tw / 2, cy + fs)
                    if all(not (box[0] < p[2] and box[2] > p[0] and box[1] < p[3] and box[3] > p[1]) for p in placed) \
                            and 0 < cx < W and 0 < cy < H:
                        _rot_text(img, (cx, cy), t["name"], fonts[fs], (86, 78, 68), ang)
                        placed.append(box)
                        lab_n += 1
                    break
                run += d_
    # 8 街巷编号（集镇层，A/B/C 本库自编；字高随图幅缩放）
    draw_street_codes(d, ox, oy, z, W, H, placed, area, minz=14.6,
                      fs_px=max(16, int(round(30 * W / 2048.0))))
    return img, placed


# ---------------------------------------------------------------- 街巷编号层（A/B/C，本库自编）
_STREETS = None


def load_streets():
    """读 _tools/streets.json；没有就当空层，不影响出图。"""
    global _STREETS
    if _STREETS is None:
        p = os.path.join(HERE, "streets.json")
        _STREETS = json.load(open(p, encoding="utf-8")) if os.path.exists(p) else {"segs": []}
    return _STREETS


def draw_street_codes(d, ox, oy, z, W, H, placed, area, minz, fs_px, mode="poster"):
    """在集镇图上打 A1 / B7 这类编号（编号为本库自编，非官方街巷名）。"""
    if area != "town" or z < minz:
        return
    segs = load_streets().get("segs", [])
    font = ImageFont.truetype(FONT_R, int(fs_px))
    for s in segs:
        code = s.get("code") or ""
        if not code:
            continue
        pts = [px_of(lo, la, z) for lo, la in s["pts"]]
        pts = [(x - ox, y - oy) for x, y in pts]
        seg2 = list(zip(pts, pts[1:]))
        L = sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in seg2)
        if L < fs_px * 3.2:
            continue
        target, run, at = L * 0.5, 0.0, None
        for a, b in seg2:
            d_ = math.hypot(b[0] - a[0], b[1] - a[1])
            if run + d_ >= target and d_ > 2:
                k = (target - run) / d_
                at = (a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k)
                break
            run += d_
        if not at:
            continue
        cx, cy = at
        tw = len(code) * fs_px * 0.62 + fs_px * 0.9
        th = fs_px * 1.55
        box = (cx - tw / 2, cy - th / 2, cx + tw / 2, cy + th / 2)
        if box[0] < 2 or box[1] < 2 or box[2] > W - 2 or box[3] > H - 2:
            continue
        if any(box[0] < p[2] and box[2] > p[0] and box[1] < p[3] and box[3] > p[1] for p in placed):
            continue
        d.rounded_rectangle(box, radius=th * 0.32, fill=(255, 253, 246, 232),
                            outline=(150, 136, 112, 210), width=1)
        tw_, th_ = d.textbbox((0, 0), code, font=font)[2:4]
        d.text((cx - tw_ / 2, cy - th_ / 2 - fs_px * 0.12), code, font=font, fill=(120, 96, 62))
        placed.append(box)


# ---------------------------------------------------------------- 矢量街道渲染（交互瓦片版）
def render_street_tile(area, bbox, z, els, cfg):
    """画一张 256×256 的街道图瓦片，供 Leaflet 使用。字号按瓦片像素定，不做海报级排版。"""
    W = H = TILE
    lon0, lat0, lon1, lat1 = bbox
    ox, oy = px_of(lon0, lat1, z)
    res = mpp((lat0 + lat1) / 2, z)
    img = Image.new("RGB", (W, H), C_BG)
    d = ImageDraw.Draw(img, "RGBA")

    def pw(m):
        return max(1.0, m / res)

    for e in els:
        t = e.get("tags", {})
        lu = t.get("landuse")
        if lu in ("residential", "industrial", "farmland") and e.get("geometry"):
            pts = _way_px(e, z, ox, oy)
            if len(pts) > 2 and _in_view(pts, W, H, 4):
                d.polygon(pts, fill=C_RES if lu == "residential" else C_IND)
    for e in els:
        t = e.get("tags", {})
        if "building" in t and e.get("geometry"):
            pts = _way_px(e, z, ox, oy)
            if len(pts) > 2 and _in_view(pts, W, H, 4):
                d.polygon(pts, fill=C_BLD, outline=C_BLD_L)
    for e in els:
        t = e.get("tags", {})
        if t.get("natural") == "water" and e.get("geometry"):
            pts = _way_px(e, z, ox, oy)
            if len(pts) > 2 and _in_view(pts, W, H, 4):
                d.polygon(pts, fill=C_WATER, outline=C_WATER_L)
    for e in els:
        t = e.get("tags", {})
        if t.get("waterway") and e.get("geometry"):
            pts = _way_px(e, z, ox, oy)
            if len(pts) > 1 and _in_view(pts, W, H, 4):
                d.line(pts, fill=C_WATER_L, width=max(1, int(round(pw(2.0)))), joint="curve")

    roads = []
    for e in els:
        t = e.get("tags", {})
        hw = t.get("highway")
        if not hw or hw not in ROAD_RANK or z < ROAD_Z.get(hw, 99):
            continue
        pts = _way_px(e, z, ox, oy)
        if len(pts) < 2 or not _in_view(pts, W, H, 6):
            continue
        roads.append((ROAD_RANK[hw], hw, t, pts))
    roads.sort(key=lambda r: r[0])
    for rank, hw, t, pts in roads:
        if hw in ("track", "path", "footway"):
            d.line(pts, fill=(196, 186, 168), width=max(1, int(round(pw(ROAD_M.get(hw, 2))))), joint="curve")
            continue
        case = pw(ROAD_M.get(hw, 5) + 2.4)
        col = C_CASE_MID if hw in ("motorway", "trunk", "primary", "motorway_link", "trunk_link") else C_CASE
        d.line(pts, fill=col, width=max(2, int(round(case))), joint="curve")
    for rank, hw, t, pts in roads:
        if hw in ("track", "path", "footway"):
            continue
        d.line(pts, fill=C_ROAD_FILL.get(hw, (255, 255, 255)),
               width=max(1, int(round(pw(ROAD_M.get(hw, 5))))), joint="curve")

    # 地名：瓦片里只给城镇与村，字 11—13 px
    f_small = ImageFont.truetype(FONT_R, 12)
    f_town = ImageFont.truetype(FONT_B, 13)
    for e in els:
        t = e.get("tags", {})
        pl = t.get("place")
        if not pl or not e.get("lat"):
            continue
        if pl not in ("city", "town", "village"):
            continue
        x, y = px_of(e["lon"], e["lat"], z)
        x, y = x - ox, y - oy
        if 0 < x < W and 0 < y < H:
            d.text((x + 3, y - 6), t.get("name", ""), font=(f_town if pl in ("city", "town") else f_small),
                   fill=(74, 68, 60) if pl in ("city", "town") else (105, 98, 88),
                   stroke_width=2, stroke_fill=(255, 255, 255))
    # 路名：只给次干以上，字 10 px
    f_road = ImageFont.truetype(FONT_R, 10)
    for rank, hw, t, pts in roads:
        if rank < ROAD_RANK["tertiary"] or not t.get("name"):
            continue
        segs = list(zip(pts, pts[1:]))
        L = sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in segs)
        if L < 90:
            continue
        target = L * 0.5
        run = 0
        for a, b in segs:
            d_ = math.hypot(b[0] - a[0], b[1] - a[1])
            if run + d_ >= target and d_ > 4:
                k = (target - run) / d_
                cx, cy = a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k
                ang = math.degrees(math.atan2(b[1] - a[1], b[0] - a[0]))
                if ang > 90:
                    ang -= 180
                elif ang < -90:
                    ang += 180
                if 8 < cx < W - 8 and 8 < cy < H - 8:
                    _rot_text(img, (cx, cy), t["name"], f_road, (86, 78, 68), ang, sw=2)
                break
            run += d_
    # 街巷编号（A/B/C 本库自编）
    draw_street_codes(d, ox, oy, z, W, H, [], area, minz=15.0, fs_px=11)
    return img


# ---------------------------------------------------------------- 标注 / 图饰
def fmt_lonlat(lon, lat):
    return f"{abs(lon):.5f}°{'E' if lon>=0 else 'W'}, {abs(lat):.5f}°{'N' if lat>=0 else 'S'}"


def nice_scale(meters_per_px, target_px):
    want = meters_per_px * target_px
    for m in (20, 50, 100, 200, 300, 500, 1000, 2000, 3000, 5000, 10000, 20000, 50000):
        if m >= want:
            return m
    return 100000


def draw_box_text(d, xy, text, font, fill, pad, bg=(255, 255, 255, 240), radius=6, border=None):
    x, y = xy
    l, t, r, b = d.textbbox((x, y), text, font=font)
    box = [x - pad, y - pad + t, x + r - l + pad, y - pad + b]
    d.rounded_rectangle(box, radius=radius, fill=bg, outline=border, width=2 if border else 0)
    d.text((x, y), text, font=font, fill=fill)
    return box


def draw_label(d, x, y, text, font, color, scale, placed, anchor="r"):
    pad = int(4 * scale)
    l, t, r, b = d.textbbox((x, y), text, font=font, stroke_width=int(2.2 * scale))
    w, h = r - l, b - t
    gap = int(16 * scale)
    cand = []
    for k in (1.0, 1.8, 2.9):
        g = gap * k
        cand += [("r", x + g, y - h / 2, k), ("l", x - g - w, y - h / 2, k),
                 ("tr", x + g * .7, y - h - g * .5, k), ("br", x + g * .7, y + g * .5, k),
                 ("tl", x - g * .7 - w, y - h - g * .5, k), ("bl", x - g * .7 - w, y + g * .5, k)]
        cand += [("r", x + g, y - h - g * .3, k), ("r", x + g, y + g * .3, k),
                 ("l", x - g - w, y - h - g * .3, k), ("l", x - g - w, y + g * .3, k)]
    if anchor != "auto":
        cand.sort(key=lambda c: c[0] != anchor)
    chosen = None
    for name, cx, cy, k in cand:
        box = (cx - pad, cy - pad, cx + w + pad, cy + h + pad)
        if box[0] < 6 or box[1] < 6 or box[2] > W_LIM - 6 or box[3] > H_LIM - 6:
            continue
        if all(not (box[0] < p[2] and box[2] > p[0] and box[1] < p[3] and box[3] > p[1]) for p in placed):
            chosen = (name, cx, cy, box, k)
            break
    if chosen is None:
        name, cx, cy, k = cand[0]
        cx = min(max(cx, 8), W_LIM - w - 10)
        cy = min(max(cy, 8), H_LIM - h - 10)
        chosen = (name, cx, cy, (cx - pad, cy - pad, cx + w + pad, cy + h + pad), k)
    name, cx, cy, box, k = chosen
    placed.append(box)
    if name in ("l", "tl", "bl") or k > 1.45:
        ex, ey = (cx + w + 2 * scale, cy + h / 2) if name in ("l", "tl", "bl") else (cx + w * .0, cy + h / 2)
        if name.startswith("r"):
            ex, ey = cx - 2 * scale, cy + h / 2
        d.line([(x, y), (ex, ey)], fill=(255, 255, 255), width=int(3.4 * scale))
        d.line([(x, y), (ex, ey)], fill=color, width=int(1.2 * scale))
    d.text((cx, cy), text, font=font, fill=color, stroke_width=int(2.4 * scale), stroke_fill=(255, 255, 255))
    return box


def draw_point(d, x, y, color, scale):
    r = 7 * scale
    d.ellipse([x - r - 2.6 * scale, y - r - 2.6 * scale, x + r + 2.6 * scale, y + r + 2.6 * scale], fill=(255, 255, 255))
    d.ellipse([x - r, y - r, x + r, y + r], fill=color)


# ---------------------------------------------------------------- 场景
SCENES = [
    dict(id="01", key="binju-all", area="all", title="① 宾居镇全域",
         sub="镇域轮廓 · 8 个村（社区）· 坝区与半山区",
         bbox=(100.3860, 25.5720, 100.5720, 25.7500), target=2048,
         bases=["street", "relief", "satb", "sat"], groups=["town", "village"], boundary=True,
         only=["binju-gov", "binju-hosp", "shazhong", "longkou", "longquan", "yangguan",
               "shimai", "wulongba", "qinghe", "picun"]),
    dict(id="02", key="binju-town", area="town", title="② 宾居集镇",
         sub="镇政府 · 越析广场 · 卫生院 · 派出所",
         bbox=(100.5120, 25.6815, 100.5295, 25.7000), target=2048,
         bases=["street", "satb", "sat"], groups=["town"], boundary=False),
    dict(id="03", key="county-town", area="county", title="③ 宾川县城（金牛镇）",
         sub="客运站 · 县医院 · 政务中心 · 九家办事机构",
         bbox=(100.5590, 25.8050, 100.6010, 25.8380), target=2560,
         bases=["street", "satb", "sat"], groups=["county"], boundary=False),
    dict(id="04", key="corridor", area="corridor", title="④ 出行走廊：宾居—县城—下关",
         sub="越析广场上车 · 9 路进县城 · 小马可达去下关",
         bbox=(100.1550, 25.5350, 100.6300, 25.8700), target=2048,
         bases=["street"], groups=["town", "county", "state"], boundary=True,
         only=["yuexi", "binju-gov", "bus", "hospital", "zhou-rm", "zhou-dfy", "zhou-fy", "zhou-zy"]),
    dict(id="05", key="shazhong", area="shazhong", title="⑤ 沙中村—集镇",
         sub="机耕路 · 瓦溪公路 · 龙口村委会",
         bbox=(100.4490, 25.6740, 100.5200, 25.7140), target=1792,
         bases=["street", "satb", "sat"], groups=["village", "town"], boundary=False),
]


def build(scene, base, points, boundary):
    lon0, lat0, lon1, lat1 = scene["bbox"]
    W = scene["target"] if base in ("street", "satb") else min(scene["target"], 1900)
    zx = math.log2(W * 360.0 / ((lon1 - lon0) * TILE))
    x0, y0 = px_of(lon0, lat1, zx)
    x1, y1 = px_of(lon1, lat0, zx)
    H = int(round((y1 - y0)))
    global W_LIM, H_LIM
    W_LIM, H_LIM = W, H
    z = round(zx, 2)
    print(f"  [{base}] z≈{z} {W}x{H} ({mpp((lat0+lat1)/2, zx):.2f} m/px)")
    if base == "street":
        img, placed0 = render_street(scene["area"], scene["bbox"], W, H, zx, scene)
        attr = "底图自绘 · 数据 © OpenStreetMap contributors（ODbL）"
        zh = f"自绘街道图 · z{z}"
    else:
        img = raster_layer(base, scene["bbox"], W, H, zx)
        placed0 = []
        attr = RASTER[base]["attr"]
        zh = ("卫星图（必应） · z" if base == "satb" else "卫星图 · z" if base == "sat" else "地形晕渲 · z") + f"{z}"
    scale = W / 2048.0
    d = ImageDraw.Draw(img, "RGBA")
    ox, oy = x0, y0

    if scene.get("boundary") and boundary:
        polys = boundary if boundary["type"] == "MultiPolygon" else [boundary["coordinates"]]
        for poly in polys:
            ring = poly[0]
            pts = [(px_of(lo, la, zx)[0] - ox, px_of(lo, la, zx)[1] - oy) for lo, la in ring]
            if len(pts) > 2:
                d.polygon(pts, fill=(140, 90, 60, 30))
                d.line(pts + [pts[0]], fill=(140, 90, 60), width=max(2, int(3.4 * scale)), joint="curve")

    f_b = ImageFont.truetype(FONT_B, int(round(35 * scale)))
    f_n = ImageFont.truetype(FONT_R, int(round(30 * scale)))
    placed = list(placed0)
    sel = [p for p in points if p["group"] in scene["groups"]]
    if scene.get("only"):
        sel = [p for p in sel if p["id"] in scene["only"]]
    sel.sort(key=lambda p: 0 if p["group"] in ("town", "county") else 1)
    drawn = []
    for p in sel:
        x, y = px_of(p["lon"], p["lat"], zx)
        x, y = x - ox, y - oy
        m = int(26 * scale)
        if not (-m <= x <= W + m and -m <= y <= H + m):
            continue
        color = GROUP_COLOR.get(p["group"], INK)
        draw_point(d, x, y, color, scale)
        draw_label(d, x, y, p["name"], f_b if p["group"] in ("town", "county") else f_n, color, scale, placed)
        drawn.append(p["id"])
    print(f"    points {len(drawn)}/{len(sel)}")

    # 比例尺
    bar_m = nice_scale(mpp((lat0 + lat1) / 2, zx), 190 * scale)
    bar_px = bar_m / mpp((lat0 + lat1) / 2, zx)
    bx, by = int(46 * scale), H - int(56 * scale)
    d.rectangle([bx - 14 * scale, by - 36 * scale, bx + bar_px + 16 * scale, by + 28 * scale],
                fill=(255, 255, 255, 232), outline=(186, 178, 166, 255), width=2)
    d.line([bx, by, bx + bar_px, by], fill=INK, width=int(4 * scale))
    d.line([bx, by - 9 * scale, bx, by + 9 * scale], fill=INK, width=int(3 * scale))
    d.line([bx + bar_px, by - 9 * scale, bx + bar_px, by + 9 * scale], fill=INK, width=int(3 * scale))
    f_sm = ImageFont.truetype(FONT_R, int(round(21 * scale)))
    d.text((bx, by - 34 * scale), (f"{bar_m/1000:g} km" if bar_m >= 1000 else f"{bar_m} m"), font=f_sm, fill=INK)

    # 街巷编号图例（只有集镇街道图有这一层）
    if scene["area"] == "town" and base == "street":
        lg = ["街巷编号　A 主干道　B 次干　C 巷道",
              "编号为本库自编，非官方街巷名；官方街巷名录公开渠道未取得",
              "图上不贴路名：镇政府（宾居街41号）与卫生院（宾居街58号）两处门牌相距 1 km 且分属不同路段，",
              "越析商贸街／宾居商贸街／宾居老街只记名录、不上图"]
        f_lg = ImageFont.truetype(FONT_R, int(round(19 * scale)))
        lw = max(d.textbbox((0, 0), s, font=f_lg)[2] for s in lg)
        lh = int(round(27 * scale))
        x0_, y0_ = int(30 * scale), int(by - 40 * scale) - lh * len(lg) - int(16 * scale)
        d.rounded_rectangle([x0_, y0_, x0_ + lw + int(22 * scale), y0_ + lh * len(lg) + int(14 * scale)],
                            radius=int(6 * scale), fill=(255, 255, 255, 236), outline=(186, 178, 166, 255), width=2)
        for i, s in enumerate(lg):
            d.text((x0_ + int(11 * scale), y0_ + int(7 * scale) + i * lh), s, font=f_lg,
                   fill=(86, 78, 68) if i < 2 else (128, 118, 104))

    # 指北针
    nx, ny = W - int(58 * scale), int(76 * scale)
    d.polygon([(nx, ny - 22 * scale), (nx - 12 * scale, ny + 15 * scale), (nx, ny + 7 * scale), (nx + 12 * scale, ny + 15 * scale)],
              fill=(176, 82, 44), outline=(255, 255, 255), width=int(2 * scale))
    d.text((nx - 9 * scale, ny - 56 * scale), "北", font=f_sm, fill=INK, stroke_width=int(2 * scale), stroke_fill=(255, 255, 255))

    # 标题
    f_t = ImageFont.truetype(FONT_B, int(round(31 * scale)))
    f_s = ImageFont.truetype(FONT_R, int(round(20 * scale)))
    head = f"{scene['title']} · {zh}"
    box = draw_box_text(d, (int(30 * scale), int(26 * scale)), head, f_t, INK, int(13 * scale),
                        border=(204, 196, 184, 255))
    d.text((int(42 * scale), box[3] + int(8 * scale)),
           f"{fmt_lonlat(lon0, lat0)} — {fmt_lonlat(lon1, lat1)}　·　{mpp((lat0+lat1)/2, zx):.1f} m/px　·　{time.strftime('%Y-%m-%d')}",
           font=f_s, fill=(72, 66, 60), stroke_width=int(2 * scale), stroke_fill=(255, 255, 255))

    # 署名
    f_a = ImageFont.truetype(FONT_R, int(round(18 * scale)))
    tail = f"{attr}　|　离线自制，非实时底图"
    l, t, r, b = d.textbbox((0, 0), tail, font=f_a)
    d.rectangle([W - (r - l) - int(28 * scale), H - (b - t) - int(26 * scale), W - int(8 * scale), H - int(6 * scale)],
                fill=(255, 255, 255, 232))
    d.text((W - (r - l) - int(18 * scale), H - (b - t) - int(16 * scale)), tail, font=f_a, fill=(92, 86, 80))
    d.rectangle([0, 0, W - 1, H - 1], outline=(198, 190, 178), width=max(2, int(2 * scale)))

    os.makedirs(OUT_DIR, exist_ok=True)
    path = os.path.join(OUT_DIR, f"{scene['key']}-{base}.webp")
    q = 82
    img.save(path, "WEBP", quality=q, method=6)
    kb = os.path.getsize(path) / 1024
    while kb > 690 and q > 56:
        q -= 4
        img.save(path, "WEBP", quality=q, method=6)
        kb = os.path.getsize(path) / 1024
    print(f"    -> {os.path.basename(path)} {W}x{H} {kb:.0f} KB (q{q})")
    return dict(file=os.path.basename(path), w=W, h=H, kb=round(kb), q=q, z=z,
                px=round(mpp((lat0 + lat1) / 2, zx), 2), bbox=list(scene["bbox"]),
                base=base, scene=scene["id"], title=scene["title"], sub=scene["sub"],
                groups=scene["groups"], done=drawn)


def load_points():
    data = json.load(open(os.path.join(HERE, "points.json"), encoding="utf-8"))
    out = []
    for p in data["points"]:
        lon, lat = p["lon"], p["lat"]
        if p.get("datum") == "gcj02":
            lon, lat = gcj_to_wgs(lon, lat)
            p["raw"] = f"{p['lon']},{p['lat']}"
        p["lon"], p["lat"] = lon, lat
        out.append(p)
    return out


def check_datum(points):
    ref = {"binju-gov": (100.518910, 25.696077), "binju-hosp": (100.519060, 25.687030),
           "bus": (100.581840, 25.825058), "hospital": (100.572463, 25.831318)}
    print("基准校验（转换后 vs poi86 大地坐标）:")
    for p in points:
        if p["id"] in ref:
            rl, ra = ref[p["id"]]
            dn = math.hypot((p["lon"] - rl) * 100000, (p["lat"] - ra) * 111300)
            print(f"  {p['id']:<12} -> {p['lon']:.6f},{p['lat']:.6f}  Δ={dn:5.1f} m")


def main():
    only = [a for a in sys.argv[1:] if not a.startswith("-")]
    points = load_points()
    check_datum(points)
    boundary = json.load(open(os.path.join(HERE, "_bj.json"), encoding="utf-8"))[0]["geojson"]
    manifest = []
    for s in SCENES:
        if only and s["id"] not in only and s["key"] not in only:
            continue
        print(f"\n== {s['id']} {s['title']}")
        for b in s["bases"]:
            try:
                manifest.append(build(s, b, points, boundary))
            except Exception as e:
                import traceback
                traceback.print_exc()
    mf = os.path.join(OUT_DIR, "manifest.json")
    old = []
    if os.path.exists(mf):
        try:
            old = json.load(open(mf, encoding="utf-8"))
        except Exception:
            old = []
    merged = {m["file"]: m for m in old}
    for m in manifest:
        merged[m["file"]] = m
    json.dump(sorted(merged.values(), key=lambda x: x["file"]), open(mf, "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    tot = sum(m["kb"] for m in merged.values())
    print(f"\nmanifest: {len(merged)} 张，合计 {tot/1024:.2f} MB")


if __name__ == "__main__":
    main()
