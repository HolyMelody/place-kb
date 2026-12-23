# -*- coding: utf-8 -*-
"""集镇街巷层：把 OSM 里「有几何没名字」的道路编成 A/B/C 编号，并把能反推出真名的街写进来。

产出 _tools/streets.json，供 build-maps.py（海报与瓦片）和电脑版前端（overlay）共用。

编号规矩（本库自编，非官方街巷名）：
  A = 主干道（secondary / tertiary / trunk / primary 及其 link）
  B = 次干（unclassified / residential / living_street，长 ≥120 m）
  C = 巷道（service / track / footway / path / pedestrian）
排序：先北后南、先西后东；已带 OSM name 的路不编号（直接沿用真名）。
真名只认拿得到证据的：宾居街——镇政府（宾居街41号）与中心卫生院（宾居街58号）两处门牌
落点相距 1.0 km 却同经度 100.519，把这条南北向主街反推为「宾居街」，置信度写 infer。
其余从企业登记地址/融媒体报道拿到的街名（越析商贸街、宾居商贸街、宾居老街、夜市街）
没有几何证据，只进 unlocated 名录，不上图、不硬贴。
"""
import json, math, os

HERE = os.path.dirname(os.path.abspath(__file__))
TOWN = (100.5120, 25.6815, 100.5295, 25.7000)      # 与 build-maps.py SCENES[1] 一致
OUT = os.path.join(HERE, "streets.json")
CORE_PAD = 0.0012                                  # 只给集镇核心一圈编号

CLS = {
    "A": ("primary", "secondary", "tertiary", "trunk", "primary_link", "secondary_link", "tertiary_link"),
    "B": ("unclassified", "residential", "living_street"),
    "C": ("service", "track", "footway", "path", "pedestrian", "steps"),
}
MIN_LEN = {"A": 60, "B": 120, "C": 90}

# 门牌反推用的两个落点（WGS84，见 gen-map-doc.py 的基准校验表）
ANCHORS = {
    "gov": (100.518910, 25.696077),    # 宾居街41号 镇政府
    "hosp": (100.519060, 25.687030),   # 宾居街58号 中心卫生院
}


def m_xy(lon, lat, lat0=None):
    lat0 = lat0 if lat0 is not None else lat
    return lon * 111320.0 * math.cos(math.radians(lat0)), lat * 110574.0


def seg_dist(p, a, b, lat0):
    """点到线段的距离（米），输入都是 lon/lat。"""
    px, py = m_xy(p[0], p[1], lat0)
    ax, ay = m_xy(a[0], a[1], lat0)
    bx, by = m_xy(b[0], b[1], lat0)
    dx, dy = bx - ax, by - ay
    L2 = dx * dx + dy * dy
    t = 0.0 if L2 == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / L2))
    qx, qy = ax + t * dx, ay + t * dy
    return math.hypot(px - qx, py - qy)


def way_dist(pts, p, lat0):
    return min((seg_dist(p, a, b, lat0) for a, b in zip(pts, pts[1:])), default=1e9)


def way_len(pts, lat0):
    return sum(math.hypot(*[(m_xy(b[0], b[1], lat0)[0] - m_xy(a[0], a[1], lat0)[0]),
                            (m_xy(b[0], b[1], lat0)[1] - m_xy(a[0], a[1], lat0)[1])])
               for a, b in zip(pts, pts[1:]))


def in_box(pts, box, pad=0.0):
    w, s, e, n = box
    return any(w - pad <= lo <= e + pad and s - pad <= la <= n + pad for lo, la in pts)


def _clip_seg(a, b, box):
    """Liang–Barsky：把一段裁到矩形内，返回 (p, q) 或 None。"""
    w, s, e, n = box
    x0, y0 = a
    dx, dy = b[0] - x0, b[1] - y0
    t0, t1 = 0.0, 1.0
    for p, q in ((-dx, x0 - w), (dx, e - x0), (-dy, y0 - s), (dy, n - y0)):
        if p == 0:
            if q < 0:
                return None
        else:
            t = q / p
            if p < 0:
                if t > t1: return None
                if t > t0: t0 = t
            else:
                if t < t0: return None
                if t < t1: t1 = t
    return ((x0 + t0 * dx, y0 + t0 * dy), (x0 + t1 * dx, y0 + t1 * dy))


def clip_pts(pts, box):
    """把折线裁进矩形，返回最长的那一段（不够两点的丢掉）。"""
    parts, cur = [], []
    for a, b in zip(pts, pts[1:]):
        sg = _clip_seg(a, b, box)
        if sg is None:
            if len(cur) >= 2:
                parts.append(cur)
            cur = []
            continue
        p, q = sg
        if not cur:
            cur = [p, q]
        elif abs(cur[-1][0] - p[0]) < 1e-9 and abs(cur[-1][1] - p[1]) < 1e-9:
            cur.append(q)
        else:
            if len(cur) >= 2:
                parts.append(cur)
            cur = [p, q]
    if len(cur) >= 2:
        parts.append(cur)
    if not parts:
        return None
    return max(parts, key=len)


def main():
    els = json.load(open(os.path.join(HERE, "osmdata", "town.json"), encoding="utf-8"))["elements"]
    lat0 = (TOWN[1] + TOWN[3]) / 2
    core = (TOWN[0] + CORE_PAD, TOWN[1] + CORE_PAD, TOWN[2] - CORE_PAD, TOWN[3] - CORE_PAD)

    roads = []
    for e in els:
        t = e.get("tags", {})
        hw = t.get("highway")
        if not hw:
            continue
        pts = [(g["lon"], g["lat"]) for g in e.get("geometry", [])]
        if len(pts) < 2:
            continue
        cls = next((c for c, hws in CLS.items() if hw in hws), None)
        if cls is None:
            continue
        roads.append(dict(id=e["id"], hw=hw, name=(t.get("name") or "").strip(),
                          cls=cls, pts=pts, L=way_len(pts, lat0)))

    # ①bis 长过境路裁到集镇一圈，避免编号落到几公里外
    cut = (core[0] - 0.004, core[1] - 0.004, core[2] + 0.004, core[3] + 0.004)
    kept = []
    for r in roads:
        c = clip_pts(r["pts"], cut)
        if c is None:
            continue
        c = [(round(x, 6), round(y, 6)) for x, y in c]
        L = way_len(c, lat0)
        if L < 20:
            continue
        kept.append(dict(r, pts=c, L=L))
    roads = kept

    # ① 门牌落点取证：两处「宾居街」门牌各自贴在哪条路上（只作证据，不往图上贴名）
    #    两段相距 1.0 km、中间无门牌，连线也压不上同一条 way，硬贴名字会造假，故只进 anchor 表。
    named = []
    anchors = {}
    for tag, p in ANCHORS.items():
        cand = sorted(((way_dist(r["pts"], p, lat0), r) for r in roads), key=lambda x: x[0])[:3]
        anchors[tag] = [dict(addr=("宾居街41号 镇政府" if tag == "gov" else "宾居街58号 中心卫生院"),
                             osm=r["id"], hw=r["hw"], name=r["name"], dist_m=round(d, 1),
                             L_m=round(r["L"])) for d, r in cand]

    # ② 未命名道路按等级编号（只编集镇核心圈）
    segs = []
    for cls in ("A", "B", "C"):
        todo = [r for r in roads if r["cls"] == cls and not r["name"]
                and r["L"] >= MIN_LEN[cls] and in_box(r["pts"], core)]
        # 先北后南、先西后东
        todo.sort(key=lambda r: (-max(p[1] for p in r["pts"]), min(p[0] for p in r["pts"])))
        for i, r in enumerate(todo, 1):
            r["code"] = "%s%d" % (cls, i)
            segs.append(dict(code=r["code"], cls=cls, hw=r["hw"], L=round(r["L"]),
                             osm=r["id"], pts=[[round(x, 6), round(y, 6)] for x, y in r["pts"]]))
    for r in named:
        segs.append(dict(code="", cls="A", hw=r["hw"], L=round(r["L"]), osm=r["id"],
                         name=r["name"], conf=r["conf"], why=r["why"],
                         pts=[[round(x, 6), round(y, 6)] for x, y in r["pts"]]))
    # ③ 有 OSM 真名、但不进编号层的（出行走廊用）
    osm_named = sorted({r["name"] for r in roads if r["name"] and r["cls"] in ("A", "B")})

    # ④ 有名无图的名录：公开登记地址/报道里出现过，但没有几何证据
    unlocated = [
        dict(name="越析商贸街", src="企查查/天眼查多家商户登记地址（医药门市部、杨氏兽药、艺剪发屋、朵美美容院18号）、"
                                   "韵达宾居分部派送范围", note="集镇主商业街，与「宾居商贸街」疑为同一条或首尾相接，未取得官方名录"),
        dict(name="宾居商贸街", src="启信宝·宾川县聚生堂大药房注册地址「宾居镇宾居商贸街102号」",
             note="与越析商贸街写法并存，门牌号段不同，无法判断是否同一路"),
        dict(name="宾居老街", src="宾川县融媒体《宾居老街：越析诏旧地》（2023-08-15）",
             note="报道用语，指传统村落核心的老街，疑与宾居街重合"),
        dict(name="夜市街", src="宾川县融媒体《宾居镇整治「三大市场」》（2022-04-26）「夜市街主街面」",
             note="管理俗称，非门牌路名"),
    ]

    doc = dict(
        built="2026-12-23",
        crs="WGS84 (EPSG:4326)",
        disclaimer="A/B/C 编号为本库自编，非官方街巷名；官方街巷名录公开渠道未取得。",
        rule=dict(A="主干道 secondary/tertiary/trunk 及 link", B="次干 unclassified/residential，长≥120 m",
                  C="巷道 service/track/footway/path，长≥90 m", order="先北后南、先西后东；带 OSM 真名的不编号"),
        core=list(core),
        counts=dict(A=sum(1 for s in segs if s["cls"] == "A" and s["code"]),
                    B=sum(1 for s in segs if s["cls"] == "B"),
                    C=sum(1 for s in segs if s["cls"] == "C"),
                    named=len(named)),
        anchor_note=("两处「宾居街」门牌（镇政府41号、中心卫生院58号）相距约 1.0 km，各自落在不同的 OSM way 上，"
                     "中间没有门牌证据，也不存在一条能把两点连起来的同名 way，所以「宾居街」只记名录、不上图贴名。"),
        anchors=anchors,
        named=[dict(name=r["name"], osm=r["id"], conf=r["conf"], why=r["why"], L=round(r["L"])) for r in named],
        osm_named=osm_named,
        unlocated=unlocated,
        segs=segs,
    )
    json.dump(doc, open(OUT, "w", encoding="utf-8", newline="\n"), ensure_ascii=False, indent=1)
    print("wrote", OUT)
    print("counts:", doc["counts"], "| segs:", len(segs), "| osm_named:", osm_named)
    for r in named:
        print("  名 %s  way %s  L=%.0fm  %s" % (r["name"], r["id"], r["L"], r["why"]))


if __name__ == "__main__":
    main()
