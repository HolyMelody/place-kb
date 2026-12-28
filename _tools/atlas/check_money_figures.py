"""Check the money-and-paperwork figure page renders at phone and desktop widths.

Two widths (390 and 1200), four figure blocks visible with real size, no
horizontal overflow inside the page or inside any figure, CSS animations
actually applied, and the eight anchor numbers present in the visible text.
"""

import argparse
from pathlib import Path
from urllib.parse import quote

from playwright.sync_api import sync_playwright

ATLAS = Path(__file__).resolve().parents[2] / '人类阅读/图集'
PAGE = '沙中的钱与手续.html'
FIGURES = ('fig1-chart', 'fig2-chart', 'fig3-chart', 'fig4-chart')
NUMBERS = ('317,170', '30,950', '108,400', '23,000', '920', '1,120', '150 平方米', '7 日')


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

            # 页面级：整页不得出现横向滚动
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), width

            body = page.inner_text('body')
            for number in NUMBERS:
                assert number in body, (width, '缺数字', number)

            for figure in FIGURES:
                block = page.locator('#' + figure)
                assert block.is_visible(), (width, figure)
                box = block.bounding_box()
                assert box and box['width'] > 240 and box['height'] > 50, (width, figure, box)
                # 图内不得溢出容器
                assert page.evaluate(
                    '(id) => {const e = document.getElementById(id);'
                    ' return e.scrollWidth <= e.clientWidth + 1 && e.scrollHeight <= e.clientHeight + 1}',
                    figure,
                ), (width, figure, 'overflow')

            # 动画确实生效（减少动效以外的默认状态下）
            animated = page.evaluate(
                '[...document.querySelectorAll(".fill,.stack .seg,.donut .arc,.tl .step .bar")]'
                '.map(e => getComputedStyle(e).animationName).filter(n => n && n !== "none").length'
            )
            assert animated >= 8, (width, '动画未生效', animated)

            # 每张图都要带数源、口径注、容易误读
            for cls, expected in (('.chart .src', 4), ('.cal', 4), ('.mis', 4)):
                count = page.locator(cls).count()
                assert count >= expected, (width, cls, count)

            # 不引外部资源
            assert page.locator('script, link[rel="stylesheet"]').count() == 0, width
            assert page.evaluate(
                '[...document.querySelectorAll("[href],[src]")]'
                '.filter(e => /^https?:/i.test(e.getAttribute("href") || e.getAttribute("src") || "")).length'
            ) == 0, (width, '外部资源')

            print(f'{width}px: 4 figures visible, no overflow, animations on, sources and caveats present')
            page.close()
        browser.close()
    print('PASS: 沙中的钱与手续 390/1200 两档、四组图可见、无横向溢出')


if __name__ == '__main__':
    main()
