"""Check the three-phase flow animation on 沙中村旁的河.html.

Two widths (390 and 1200): the figure renders with real size, no horizontal
scroll inside the page or inside the figure, the CSS animations are actually
applied to SVG parts, and the eight anchor numbers plus the two misreading
caveats are in the visible text. No external script, stylesheet or font.
"""

import argparse
from pathlib import Path
from urllib.parse import quote

from playwright.sync_api import sync_playwright

ATLAS = Path(__file__).resolve().parents[2] / '人类阅读/图集'
PAGE = '沙中村旁的河.html'
NUMBERS = ('297.016', '391,642', '150 格', '58 段', '828×778', '27.87×30.69', '855.41', '234.35')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', default=ATLAS.as_uri())
    base = parser.parse_args().base.rstrip('/') + '/'
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel='msedge')
        for width in (390, 1200):
            page = browser.new_page(viewport={'width': width, 'height': 900})
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            response = page.goto(base + quote(PAGE))
            assert response and response.ok, response
            assert not errors, errors

            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), width

            section = page.locator('#flow')
            assert section.is_visible(), width
            svg = page.locator('#flow svg.flow')
            box = svg.bounding_box()
            assert box and box['width'] > 240 and box['height'] > 120, (width, box)
            assert section.evaluate(
                '(e) => e.scrollWidth <= e.clientWidth + 1 && e.scrollHeight <= e.clientHeight + 1'
            ), (width, 'section overflow')

            body = page.inner_text('body')
            for number in NUMBERS:
                assert number in body, (width, '缺数字', number)
            for caveat in ('粒子方向 ≠ 流速', '格网累加值'):
                assert caveat in body, (width, '缺误读提示', caveat)

            for cls, expected in (('.src', 1), ('.cal', 1), ('.mis', 1)):
                assert page.locator('#flow ' + cls).count() >= expected, (width, cls)

            animated = page.evaluate(
                '[...document.querySelectorAll("#flow svg.flow *"),...document.querySelectorAll("#flow .track .fill,'
                '#flow .phases span")].map(e => getComputedStyle(e).animationName).filter(n => n && n !== "none").length'
            )
            assert animated >= 20, (width, '动画未生效', animated)

            assert page.locator('script').count() == 0, width
            assert page.evaluate(
                '[...document.querySelectorAll("link[rel=stylesheet]")]'
                '.filter(l => /^https?:/i.test(l.getAttribute("href") || "")).length'
            ) == 0, (width, '外部样式表')
            assert page.evaluate(
                '(document.documentElement.outerHTML.match(/@import|url\\(\\s*[\'"]?https?:/g) || []).length'
            ) == 0, (width, '外部资源引用')

            print(f'{width}px: 三段动画可见、无横向溢出、动画 {animated} 个元素、数源与两条误读齐')
            page.close()
        browser.close()
    print('PASS: 沙中村旁的河 390/1200 两档、汇水动画可见、无横向溢出')


if __name__ == '__main__':
    main()
