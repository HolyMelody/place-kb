#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""make-single.py —— 由多页版生成"单篇离线版·单文件版"

做三件事：
  1. 导航去掉 href（改成 <a class="off">文字</a>，当前页留 class="active"），页内跳转不再依赖其它文件；
  2. 在 .wrap 开头插一条离线提示；
  3. 把 <img src="img/x.jpg"> 内联成 data URI（超过 1100px 宽的图等比缩到 1100，JPEG 质量 78）。

为什么：单文件版要能单独转发到手机、微信里双击就看，不依赖同目录的 img/ 与其它 html。
注意：a 标签务必写成 <a class="off">文字</a>，漏写 ">" 会把导航文字吞进属性里（踩过）。

用法（在本机 Git Bash 里）：
  python _tools/make-single.py                 # 默认两页
  python _tools/make-single.py 宾居镇.html
"""
import base64
import io
import os
import re
import sys

try:
    from PIL import Image
except ImportError:
    Image = None

ROOT = r"D:\Place\人类阅读"
DEFAULT = ["宾居镇.html", "办事与出行.html"]
SUFFIX = "·单文件版.html"

EXTRA_CSS = """nav a.off{cursor:default}
nav a.off:hover{background:none;color:#6b6560}
.offline-tip{margin:18px 0 26px;padding:10px 14px;border:1px dashed #c9bfa9;background:#faf7ef;color:#6b6560;font-size:13px;border-radius:6px}
"""

TIP = ('<div class="offline-tip">单篇离线版 · 页内导航已停用 · '
       '本文件可单独转发，不依赖任何其他文件</div>')


def nav_off(text):
    m = re.search(r"<nav>.*?</nav>", text, re.S)
    if not m:
        return text

    def repl(a):
        cls = a.group(1) or ""
        body = a.group(2)
        if "active" in cls:
            return '<a class="active">%s</a>' % body
        return '<a class="off">%s</a>' % body

    block = re.sub(r'<a\s+([^>]*?)>([^<]*)</a>', repl, m.group(0))
    block = re.sub(r'<a\s*>', '<a>', block)
    return text[:m.start()] + block + text[m.end():]


def add_css(text):
    if "nav a.off{" in text:
        return text
    return text.replace("</style>", EXTRA_CSS + "</style>", 1)


def add_tip(text):
    if "offline-tip\">" in text:
        return text
    i = text.find("</nav>")
    if i < 0:
        return text
    j = text.find('<div class="wrap">', i)
    if j < 0:
        return text.replace("</nav>", "</nav>\n" + TIP, 1)
    k = j + len('<div class="wrap">')
    return text[:k] + "\n" + TIP + text[k:]


def encode_img(path):
    raw = open(path, "rb").read()
    if Image is not None and path.lower().endswith((".jpg", ".jpeg")):
        im = Image.open(io.BytesIO(raw))
        if im.width > 1100:
            h = int(im.height * 1100 / im.width)
            im = im.convert("RGB").resize((1100, h), Image.LANCZOS)
            buf = io.BytesIO()
            im.save(buf, "JPEG", quality=78, optimize=True, progressive=True)
            raw = buf.getvalue()
    return "data:image/jpeg;base64," + base64.b64encode(raw).decode("ascii")


def inline_img(text):
    def repl(m):
        src = m.group(2)
        if src.startswith("data:"):
            return m.group(0)
        p = os.path.join(ROOT, src.replace("/", os.sep))
        if not os.path.exists(p):
            print("   ! 图片不存在，保留原样：", src)
            return m.group(0)
        return m.group(1) + 'src="' + encode_img(p) + '"'

    return re.sub(r'(<img[^>]*?)src="([^"]+)"', repl, text)


def build(name):
    src = os.path.join(ROOT, name)
    out = os.path.join(ROOT, name.replace(".html", "") + SUFFIX)
    text = open(src, "rb").read().decode("utf-8")
    text = nav_off(text)
    text = add_css(text)
    text = add_tip(text)
    text = inline_img(text)
    data = text.encode("utf-8")
    if data.startswith(b"\xef\xbb\xbf"):
        data = data[3:]
    with open(out, "wb") as f:
        f.write(data)
    print("   %-28s → %-30s %8.1f KB" % (name, os.path.basename(out), len(data) / 1024.0))


if __name__ == "__main__":
    names = sys.argv[1:] or DEFAULT
    print("生成单文件版：")
    for n in names:
        build(n)
