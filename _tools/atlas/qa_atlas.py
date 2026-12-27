#!/usr/bin/env python3
"""离线检查图集的本地页面、锚点和资源，无须安装额外依赖。"""

import argparse
from collections import Counter
from functools import lru_cache
from html.parser import HTMLParser
from pathlib import Path
import re
from urllib.parse import unquote, urlsplit


ATLAS = Path(__file__).resolve().parents[2] / "人类阅读" / "图集"
CHINESE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff]")
PLACEHOLDERS = ("TODO", "XXX", "待补", "??", "ＮＯＴ", "NOT RUN 占位")
IMAGE_SIZE_KIB = 220


class Page(HTMLParser):
    def __init__(self, path):
        super().__init__(convert_charrefs=True)
        self.tags = Counter()
        self.anchors = set()
        self.refs = []
        self.text = []
        self.invisible = None
        self.feed(path.read_text(encoding="utf-8-sig"))
        self.close()

    def handle_starttag(self, tag, attrs):
        self.tags[tag] += 1
        attrs = dict(attrs)
        if "warn" in (attrs.get("class") or "").split():
            self.tags["warning box"] += 1
        for attr in ("id", "name") if tag == "a" else ("id",):
            anchor = attrs.get(attr)
            if anchor:
                self.anchors.add(anchor)
        for attr in ("href", "src"):
            if attr in attrs or (tag == "img" and attr == "src"):
                self.refs.append((self.getpos()[0], tag, attr, attrs.get(attr) or ""))
        if tag in {"script", "style"}:
            self.invisible = tag

    def handle_endtag(self, tag):
        if tag == self.invisible:
            self.invisible = None

    def handle_data(self, data):
        if self.invisible is None:
            self.text.append(data)


@lru_cache(maxsize=None)
def read_page(path):
    return Page(path)


def check_page(path, atlas):
    page = read_page(path)
    body = "".join(page.text)
    errors = []
    warnings = []
    image_kib = 0.0
    external_count = 0

    for line, tag, attr, url in page.refs:
        image = tag == "img" and attr == "src"
        label = f"第 {line} 行 {tag}[{attr}] {url!r}"
        if not url.strip() and attr == "src":
            errors.append(f"{label} 缺少资源路径")
            continue
        try:
            parts = urlsplit(url.strip())
        except ValueError as exc:
            errors.append(f"{label} 无法解析 URL（{exc}）")
            continue
        if parts.scheme or parts.netloc:
            external_count += 1
            continue

        link_path = unquote(parts.path)
        target = (
            atlas / link_path.lstrip("/") if link_path.startswith("/")
            else (path.parent / link_path if link_path else path)
        ).resolve()
        if target.is_dir() and attr == "href":
            target = target / "index.html"
        if not target.is_file() or target.stat().st_size == 0:
            errors.append(f"{label} 本地文件缺失或为空")
            continue
        if image:
            size = target.stat().st_size / 1024
            image_kib += size
            if size > IMAGE_SIZE_KIB:
                warnings.append(f"{label} 为 {size:.0f} KiB，超过 {IMAGE_SIZE_KIB} KiB")

        fragment = unquote(parts.fragment).split(":~:", 1)[0]
        if fragment and target.suffix.lower() in {".htm", ".html"}:
            anchors = read_page(target).anchors
            if fragment not in anchors and fragment.lower() != "top":
                errors.append(f"{label} 未找到锚点 {fragment!r}")

    placeholders = [word for word in PLACEHOLDERS if word in body]
    if placeholders:
        warnings.append(f"可疑占位文字 {', '.join(placeholders)}")
    return {
        "chinese": len(CHINESE.findall(body)),
        "images": page.tags["img"],
        "image_kib": image_kib,
        "sections": page.tags["h2"],
        "tables": page.tags["table"],
        "warning_boxes": page.tags["warning box"],
        "not_run": body.count("NOT RUN"),
        "external": external_count,
        "errors": errors,
        "warnings": warnings,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--atlas-dir", type=Path, default=ATLAS, help="指定其他图集目录")
    atlas = parser.parse_args(argv).atlas_dir.resolve()
    pages = sorted(atlas.glob("*.html"))
    if not pages:
        print(f"FAIL — 未找到 HTML 页面（{atlas}）")
        return 1

    totals = Counter()
    for path in pages:
        try:
            row = check_page(path, atlas)
        except (OSError, UnicodeError) as exc:
            totals["errors"] += 1
            print(f"{path.name}\n   错误 {exc}")
            continue
        print(path.name)
        print(
            "   汉字 {chinese}  图 {images}  图片合计 {image_kib:.0f} KiB"
            "  小节 {sections}  表 {tables}  警告框 {warning_boxes}  NOT RUN {not_run}".format(**row)
        )
        for level, messages in (("错误", row["errors"]), ("提醒", row["warnings"])):
            for message in messages:
                print(f"   {level} {message}")
        totals.update({key: row[key] for key in ("chinese", "images", "image_kib", "external")})
        totals["errors"] += len(row["errors"])
        totals["warnings"] += len(row["warnings"])

    print(f"页数 {len(pages)} ｜正文汉字 {totals['chinese']} ｜图 {totals['images']}")
    print(
        f"图片与链接完整性 {'FAIL' if totals['errors'] else 'PASS'}"
        f" ｜错误 {totals['errors']} ｜提醒 {totals['warnings']}"
        f" ｜跳过 {totals['external']} 个含协议或主机的 URL"
    )
    return int(bool(totals["errors"]))


if __name__ == "__main__":
    raise SystemExit(main())
