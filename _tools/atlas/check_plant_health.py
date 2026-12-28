"""Verify plant health guide navigation, mobile layout and printable field sheet."""

import argparse
import re
from pathlib import Path
from urllib.parse import unquote

from playwright.sync_api import sync_playwright


ATLAS = Path(__file__).resolve().parents[2] / "人类阅读/图集"
GUIDE = "宾川病虫草害.html"
SECTIONS = ("look", "weeds", "disease", "insects", "local", "choose", "compare", "spray", "record", "sources")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", default=ATLAS.as_uri())
    base = parser.parse_args().base.rstrip("/") + "/"
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="msedge")
        for width in (320, 390, 1200):
            page = browser.new_page(viewport={"width": width, "height": 900}, java_script_enabled=False)
            assert page.goto(base + GUIDE).ok
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width
            for name in SECTIONS:
                page.locator(f'.localnav a[href="#{name}"]').click()
                assert page.url.endswith("#" + name)
                assert page.locator("#" + name).is_visible()
            assert page.locator("#record .sheet li").count() == 10
            assert page.locator("#local article a").count() == 7
            local_text = page.locator("#local").inner_text()
            assert "宾居镇的生产和技术服务记录" in local_text
            assert "县级检测追查入口" in local_text
            assert "县内历史供应链对照" in local_text
            assert "不能证明宾居或沙中当前可接单" in local_text
            assert page.locator("#compare article").count() == 5
            assert "没有证实它们在沙中发生" in page.locator("#compare .note").inner_text()
            assert page.locator('#spray a[href*="chinapesticide.org.cn"]').is_visible()
            assert page.locator("#spray").get_by_text("保护沟河和饮用水。").is_visible()
            assert page.locator("#sources a").count() >= 6
            print(f"{width}px: guide loads without scripts, all {len(SECTIONS)} section links and field sheet visible")
            page.close()
        page = browser.new_page()
        assert page.goto(base + "12-农业手册.html").ok
        page.locator(f'a[href="{GUIDE}#record"]').click()
        assert unquote(page.url).endswith("/" + GUIDE + "#record")
        page.emulate_media(media="print")
        assert page.locator("#record").is_visible()
        assert page.locator("#spray").is_hidden()
        pdf = page.pdf(format="A4", margin=dict.fromkeys(("top", "bottom", "left", "right"), "13mm"))
        assert len(re.findall(rb"/Type\s*/Page\b", pdf)) == 1
        print("Agriculture handbook link and one-page A4 field sheet passed")
        browser.close()


if __name__ == "__main__":
    main()
