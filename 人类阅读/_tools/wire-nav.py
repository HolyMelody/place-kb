#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把「地图」接进人类阅读层：导航加一项、首页加一个入口、办事页的免责段改口径、并做单文件版一致性检查。
可重复执行（幂等）：已经加过的不会再重复加。
"""
import os, re, sys

ROOT = r"D:\Place\人类阅读"
NAV_LINK = '<a href="地图.html">地图</a>'
SKIP = {"地图.html"}
NAV_ANCHOR = '<a href="办事与出行.html">{active}</a>'


def add_nav(path):
    html = open(path, encoding="utf-8").read()
    if NAV_LINK in html:
        return "已存在"
    m = re.search(r'<a href="办事与出行\.html"( class="active")?>办事与出行</a>', html)
    if not m:
        return "无导航锚点"
    html = html[:m.end()] + "\n    " + NAV_LINK + html[m.end():]
    open(path, "w", encoding="utf-8", newline="\n").write(html)
    return "已加"


def add_index_entry(path):
    html = open(path, encoding="utf-8").read()
    if 'class="geo-go" style="margin-top:10px" href="地图.html"' in html:
        return "已存在"
    anchor = '<a class="geo-go" href="宾居镇.html">查看宾居镇天气与地理 · 8 个村级单位详解 →</a>'
    if anchor not in html:
        return "无锚点"
    add = ('\n    <a class="geo-go" style="margin-top:10px" href="地图.html">'
           '打开自制地图 · 街道／卫星／地形三层底图 →</a>')
    html = html.replace(anchor, anchor + add, 1)
    open(path, "w", encoding="utf-8", newline="\n").write(html)
    return "已加"


def fix_disclaimer(path):
    html = open(path, encoding="utf-8").read()
    old = '<p>两幅地图为按公开经纬度与公路里程绘制的<strong>示意图</strong>，非等比例、非导航数据，不能替代地图软件。行政边界、路网走向、门牌位置以现场与官方地图为准。</p>'
    new = ('<p>本页两幅图为按公开经纬度绘制的<strong>示意图</strong>，非等比例；<strong>等比例的正规底图见同目录《地图》页</strong>'
           '（2026-12-23 自制：街道自绘、卫星与地形取自 Esri 公开瓦片，点位坐标逐条记录了来源与坐标基准）。'
           '无论哪一版，都不是导航数据，行政边界、路网走向、门牌位置以现场与官方地图为准。</p>')
    if new in html:
        return "已改"
    if old not in html:
        return "未找到原句"
    open(path, "w", encoding="utf-8", newline="\n").write(html.replace(old, new, 1))
    return "已改"


def main():
    pages = [f for f in os.listdir(ROOT) if f.endswith(".html")]
    for f in sorted(pages):
        if f in SKIP or "单文件版" in f:
            continue
        p = os.path.join(ROOT, f)
        print(f"{f:<20} nav={add_nav(p)}")
    print(f"index.html           entry={add_index_entry(os.path.join(ROOT, 'index.html'))}")
    print(f"办事与出行.html      disclaimer={fix_disclaimer(os.path.join(ROOT, '办事与出行.html'))}")
    for f in sorted(pages):
        if "单文件版" in f:
            h = open(os.path.join(ROOT, f), encoding="utf-8").read()
            print(f"{f:<20} 内含地球图: {'是' if 'img/maps/' in h else '否'}；外链 http(s): "
                  f"{'有' if re.search(r'(src|href)=\"https?://', h) else '无'}")


if __name__ == "__main__":
    main()
