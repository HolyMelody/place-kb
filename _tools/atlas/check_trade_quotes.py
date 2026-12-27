"""Check the offline Shazhong quote sheet in Edge and generate a real A4 PDF.

Run from the repository root with py -3 _tools/atlas/check_trade_quotes.py.
Requires Playwright, PyMuPDF and the installed Microsoft Edge.
"""

from decimal import Decimal
from pathlib import Path
from urllib.parse import unquote, urlsplit

import pymupdf
from playwright.sync_api import sync_playwright


ROOT = Path(__file__).resolve().parents[2]
PAGE = ROOT / '人类阅读/图集/沙中卖货问价.html'
A = Decimal('2.40') * 900 * 2 - 260
B = Decimal('4.60') * 960 - 180


def main():
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel='msedge')
        try:
            page = browser.new_page(java_script_enabled=False)
            requests = []
            page.on('request', lambda req: requests.append(req.url))
            page.goto(PAGE.as_uri())
            for width in (320, 390, 768, 1200):
                page.set_viewport_size({'width': width, 'height': 780})
                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), width
                assert page.get_by_role('heading', name='同批货问两家').is_visible()
                assert page.get_by_role('rowheader').count() == 10
            assert requests == [PAGE.as_uri()], requests

            pdf = page.pdf(prefer_css_page_size=True)
            with pymupdf.open(stream=pdf, filetype='pdf') as doc:
                assert len(doc) == 1, len(doc)
                sheet = doc[0]
                assert abs(sheet.rect.width - 595.3) < 2, sheet.rect
                assert abs(sheet.rect.height - 841.9) < 2, sheet.rect
                content = ' '.join(sheet.get_text().split())
                for item in ('同批货问两家', '甲家', '乙家', '报价日期', '约定回款日',
                             '假设算例，和沙中行情无关', f'{A:,.0f} 元',
                             f'{B:,.0f} 元', f'{B - A:.0f} 元', '磅单编号'):
                    assert item in content, (item, content)

            for link in page.locator('nav a').all():
                destination = urlsplit(link.get_attribute('href'))
                target = PAGE.parent / unquote(destination.path)
                assert target.is_file(), target
                if destination.fragment:
                    assert f'id="{unquote(destination.fragment)}"' in target.read_text(encoding='utf-8')
        finally:
            browser.close()
    print('PASS: 320–1200 px, local links, no scripts or network, one A4 sheet, example amounts')


if __name__ == '__main__':
    main()
