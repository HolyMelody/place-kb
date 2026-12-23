# -*- coding: utf-8 -*-
"""ESA 土地覆盖出图：镇上只落色块与比例尺，图例交给 HTML 表格（缩略时也能看清形态）。"""
import json

import numpy as np
from PIL import Image, ImageDraw, ImageFont

DIR = r"C:\tmp\esa"
data = np.load(DIR + r"\cls.npy")
mask = np.load(DIR + r"\mask.npy")
meta = json.load(open(DIR + r"\meta.json", encoding="utf-8"))
a, _, c, _, e, f = meta["transform"]

PAL = {10: (0, 100, 0), 20: (255, 187, 34), 30: (255, 236, 120), 40: (240, 150, 255),
       50: (214, 40, 40), 60: (176, 176, 176), 70: (240, 240, 240), 80: (0, 100, 200),
       90: (0, 150, 160), 95: (0, 207, 117), 100: (250, 230, 160)}

FONT = r"C:\Windows\Fonts\msyh.ttc"


def font(sz):
    try:
        return ImageFont.truetype(FONT, sz)
    except Exception:
        return ImageFont.load_default()


def to_rgb(cls):
    h, w = cls.shape
    out = np.full((h, w, 3), 255, dtype=np.uint8)
    for k, col in PAL.items():
        out[cls == k] = col
    return out


def edge_of(m):
    ed = np.zeros_like(m, dtype=bool)
    ed[1:, :] |= (m[1:, :] != m[:-1, :])
    ed[:, 1:] |= (m[:, 1:] != m[:, :-1])
    ed[0, :] = True
    ed[-1, :] = True
    ed[:, 0] = True
    ed[:, -1] = True
    return ed


def plain(rgb, msk, out_w, scale_km, m_per_px_src):
    rows = np.where(msk.any(axis=1))[0]
    cols = np.where(msk.any(axis=0))[0]
    p = 6
    r0, r1 = max(0, rows[0] - p), min(msk.shape[0], rows[-1] + p)
    c0, c1 = max(0, cols[0] - p), min(msk.shape[1], cols[-1] + p)
    msk = msk[r0:r1, c0:c1]
    rgb = rgb[r0:r1, c0:c1].copy()

    rgb[edge_of(msk)] = (40, 40, 40)
    rgb[msk == 0] = 255
    h, w = msk.shape
    img = Image.fromarray(rgb).resize((out_w, int(round(out_w * h / w))), Image.NEAREST)

    pad = 10
    canvas = Image.new("RGB", (img.width + pad * 2, img.height + pad * 2), (255, 255, 255))
    canvas.paste(img, (pad, pad))

    d = ImageDraw.Draw(canvas)
    fs = font(30)
    px_per_km = 1000.0 / m_per_px_src * (out_w / w)
    bar = max(160.0, px_per_km * scale_km)
    bx, by = pad + 30, canvas.height - pad - 44
    d.rectangle([bx - 22, by - 60, bx + bar + 16, by + 26], fill=(255, 255, 255))
    d.rectangle([bx, by, bx + bar, by + 12], fill=(25, 25, 25), outline=(25, 25, 25))
    d.text((bx, by - 46), "%d km" % scale_km, font=fs, fill=(25, 25, 25))
    return canvas


m_pp = abs(a) * 111320.0
img1 = plain(to_rgb(data), mask, 1600, 5, m_pp)
img1.save(DIR + r"\lc-town.png", optimize=True)
print("town", img1.size)

clat, clon, half = 25.6898, 100.5164, 0.0235
r0 = int((clat + half - f) / e)
r1 = int((clat - half - f) / e)
c0 = int((clon - half - c) / a)
c1 = int((clon + half - c) / a)
r0, r1 = max(0, r0), min(data.shape[0], r1)
c0, c1 = max(0, c0), min(data.shape[1], c1)
img2 = plain(to_rgb(data[r0:r1, c0:c1]), mask[r0:r1, c0:c1], 1200, 2, m_pp)
img2.save(DIR + r"\lc-town-center.png", optimize=True)
print("center", img2.size)
