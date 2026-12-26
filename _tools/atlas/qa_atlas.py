# -*- coding: utf-8 -*-
"""图集质检：汉字数、图数、img 引用是否落地、体积、结构要素、可疑占位符"""
import os, re, sys, html

L = r"D:\Place\人类阅读\图集"
CH = re.compile(r"[\u4e00-\u9fa5]")
BAD = ["TODO", "XXX", "待补", "此处", "示意图（", "??", "ＮＯＴ", "NOT RUN 占位"]

rows = []
for fn in sorted(os.listdir(L)):
    if not fn.endswith(".html"):
        continue
    p = os.path.join(L, fn)
    s = open(p, encoding="utf-8").read()
    body = re.sub(r"<style[\s\S]*?</style>", "", s)
    body = re.sub(r"<script[\s\S]*?</script>", "", body)
    txt = html.unescape(re.sub(r"<[^>]+>", "", body))
    nch = len(CH.findall(txt))
    imgs = re.findall(r'<img[^>]+src="([^"]+)"', s)
    miss, tot, big = [], 0, []
    for src in imgs:
        ip = os.path.join(L, src.replace("/", os.sep))
        if not os.path.exists(ip) or os.path.getsize(ip) == 0:
            miss.append(src)
        else:
            kb = os.path.getsize(ip) / 1024
            tot += kb
            if kb > 220:
                big.append((src, round(kb)))
    feats = {
        "figure": s.count("<figure"),
        "figcaption": s.count("<figcaption"),
        "h2": len(re.findall(r"<h2", s)),
        "table": s.count("<table"),
        "warn": s.count('class="warn"'),
        "box": s.count('class="box"'),
        "NOT RUN": s.count("NOT RUN"),
    }
    links = re.findall(r'href="([^"#]+\.html)"', s)
    broken_links = [l for l in set(links) if not os.path.exists(os.path.join(L, l.replace("/", os.sep)))]
    hits = [b for b in BAD if b in s]
    rows.append((fn, nch, len(imgs), round(tot), miss, big, feats, broken_links, hits))

print("=" * 96)
for fn, nch, ni, tot, miss, big, feats, bl, hits in rows:
    print(fn)
    print(f"   汉字 {nch}  图 {ni}  图片合计 {tot} KB  小节 {feats['h2']}  表 {feats['table']}  警告框 {feats['warn']}  NOT RUN {feats['NOT RUN']}")
    if miss:
        print("   !! 缺图:", miss)
    if big:
        print("   !! 超 220 KB:", big)
    if bl:
        print("   !! 链接不存在:", bl)
    if hits:
        print("   !! 可疑占位:", hits)
print("=" * 96)
total_img = round(sum(r[2] and r[3] or 0 for r in rows))
print("页数", len(rows), "｜正文汉字合计", sum(r[1] for r in rows), "｜图合计", sum(r[2] for r in rows))
ok = all(not r[4] and not r[7] for r in rows)
print("图片与链接完整性：", "PASS" if ok else "FAIL")
