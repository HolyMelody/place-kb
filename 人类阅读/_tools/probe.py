#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""取图体检：在指定 bbox/zoom 拼一小块底图，落 PNG 供肉眼判断覆盖与清晰度。
用法: python probe.py base z lon0 lat0 lon1 lat1 out.png
"""
import importlib.util, os, sys
from PIL import Image

_spec = importlib.util.spec_from_file_location(
    "build_maps", os.path.join(os.path.dirname(os.path.abspath(__file__)), "build-maps.py"))
B = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(B)

def main():
    base, z, lon0, lat0, lon1, lat1, out = sys.argv[1:8]
    z = int(z); lon0=float(lon0); lat0=float(lat0); lon1=float(lon1); lat1=float(lat1)
    xa, ya = B.px_of(lon0, lat1, z); xb, yb = B.px_of(lon1, lat0, z)
    tx0, ty0 = int(xa//256), int(ya//256); tx1, ty1 = int((xb-0.01)//256), int((yb-0.01)//256)
    im = B.mosaic(base, z, tx0, ty0, tx1, ty1)
    im = im.crop((int(xa-tx0*256), int(ya-ty0*256), int(xa-tx0*256)+int(xb-xa), int(ya-ty0*256)+int(yb-ya)))
    im.save(out)
    print(out, im.size, f"{B.mpp((lat0+lat1)/2, z):.2f} m/px")

if __name__ == "__main__":
    main()
