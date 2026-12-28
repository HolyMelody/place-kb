"""Verify the batch ledger offline and over HTTP, with an actual A4 print."""

import argparse
from pathlib import Path
from urllib.parse import unquote

import pymupdf
from playwright.sync_api import sync_playwright

ATLAS = Path(__file__).resolve().parents[2] / '人类阅读/图集'
PAGE = '沙中一批货实账.html'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', default=ATLAS.as_uri())
    base = parser.parse_args().base.rstrip('/') + '/'
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel='msedge')
        page = browser.new_page(java_script_enabled=False)
        for source in ('宾居冬早小葱.html#verify', '宾居种植与卖货机会.html#verify', '沙中卖货问价.html'):
            assert page.goto(base + source).ok, source
            with page.expect_navigation() as navigation:
                page.locator(f'a[href="{PAGE}"]').click()
            assert navigation.value.ok and unquote(page.url).endswith('/' + PAGE), source
        requests = []
        page.on('request', lambda request: requests.append(request.url))
        assert page.reload().ok
        assert len(requests) == 1 and unquote(requests[0]).endswith('/' + PAGE), requests
        for width in (320, 390, 1200):
            page.set_viewport_size({'width': width, 'height': 800})
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), width
            assert page.get_by_role('rowheader').count() == 14
            assert page.locator('#evidence').is_visible()
        with pymupdf.open(stream=page.pdf(prefer_css_page_size=True), filetype='pdf') as doc:
            assert len(doc) == 1, len(doc)
            assert abs(doc[0].rect.width - 595.3) < 2 and abs(doc[0].rect.height - 841.9) < 2
            content = ''.join(doc[0].get_text().split())
            for part in ('批号', '采收净重', '巡田及用水', '途中损耗', '各等级结算净重', '磅单编号',
                         '每笔到账', '对账日', '全成本', '同一批号', '成交和到账凭据', '未经同意'):
                assert part in content, part
        browser.close()
    print('PASS: three entrances, three widths, no scripts or additional requests, 14 fields, one A4 page')


if __name__ == '__main__':
    main()
