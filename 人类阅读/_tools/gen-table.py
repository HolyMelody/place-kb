#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 points.json 渲染成 地图.html 里的点位表，写进 <!--TROWS--> … <!--/TROWS-->。
坐标一律取转换后的 WGS84 值，避免页面里出现手抄的坐标。
"""
import importlib.util, json, os, re

HERE = os.path.dirname(os.path.abspath(__file__))
HTML = r"D:\Place\人类阅读\地图.html"

_spec = importlib.util.spec_from_file_location("build_maps", os.path.join(HERE, "build-maps.py"))
B = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(B)

ORDER = ["binju-gov", "yuexi", "binju-hosp", "binju-police",
         "shazhong", "longkou", "qinghe", "longquan", "yangguan", "shimai", "picun", "wulongba",
         "bus", "hospital", "govhall", "civil", "yibao", "rsj", "tax", "police", "traffic", "cheguan",
         "zhou-rm", "zhou-dfy", "zhou-fy", "zhou-zy"]


def main():
    pts = {p["id"]: p for p in B.load_points()}
    rows = []
    for pid in ORDER:
        p = pts[pid]
        note = p["addr"]
        acc = p.get("accuracy") or "—"
        accm = p.get("acc_m")
        acc_s = f'{acc} ±{accm} m' if accm else acc
        rows.append(
            f'<tr><td>{p["name"]}</td>'
            f'<td class="n">{p["lon"]:.5f}, {p["lat"]:.5f}</td>'
            f'<td class="n">{p["phone"]}</td>'
            f'<td class="n">{acc_s}</td>'
            f'<td class="n">{note}</td></tr>')
    block = "\n".join(rows)
    html = open(HTML, encoding="utf-8").read()
    new = re.sub(r"<!--TROWS-->.*?<!--/TROWS-->",
                 "<!--TROWS-->\n" + block + "\n<!--/TROWS-->", html, flags=re.S)
    open(HTML, "w", encoding="utf-8", newline="\n").write(new)
    print(f"rows={len(rows)} -> {HTML}")


if __name__ == "__main__":
    main()
