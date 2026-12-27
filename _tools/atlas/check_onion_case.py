"""Verify the onion case's ledger, links, and script-free layout in Edge."""

import argparse
from decimal import Decimal as D
from pathlib import Path
from urllib.parse import unquote

from playwright.sync_api import sync_playwright


ATLAS = Path(__file__).resolve().parents[2] / '人类阅读/图集'
PAGE = '宾居冬早小葱.html'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', default=ATLAS.as_uri())
    base = parser.parse_args().base.rstrip('/') + '/'
    harvested, accepted, price, fee, cost, received, treatment = map(D, (1000, 850, 3, 100, 2200, 1500, 90))
    due = accepted * price - fee
    expected = {
        'saleable': f'{accepted / harvested:.0%}',
        'due': f'{due:,.0f} 元',
        'outstanding': f'{due - received:,.0f} 元',
        'cash': f'{received - cost:,.0f} 元'.replace('-', '−'),
        'profit': f'{due - cost:,.0f} 元',
        'even-price': f'{(cost + fee) / accepted:.2f} 元/公斤',
        'extra-kg': f'{treatment / price:.0f} 公斤',
    }
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel='msedge')
        for width in (320, 390, 1200):
            page = browser.new_page(viewport={'width': width, 'height': 850}, java_script_enabled=False)
            assert page.goto(base + PAGE).ok
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), width
            for name in ('route', 'field', 'ledger', 'verify'):
                page.locator(f'.localnav a[href="#{name}"]').click()
                assert page.url.endswith('#' + name) and page.locator('#' + name).is_visible()
            assert '假设' in page.locator('#ledger .note').inner_text()
            assert '还少一批' in page.locator('header .note').inner_text()
            for element_id, value in expected.items():
                assert page.locator('#' + element_id).inner_text() == value, element_id
            print(f'{width}px: four sections, seven calculated values and evidence limits checked without scripts')
            page.close()
        page = browser.new_page()
        for origin, target in [('宾川病虫草害.html', PAGE + '#ledger'), ('12-农业手册.html', PAGE)]:
            assert page.goto(base + origin).ok
            with page.expect_navigation() as navigation:
                page.locator(f'a[href="{target}"]').click()
            assert navigation.value.ok and unquote(page.url).endswith('/' + target)
        browser.close()
        print('Plant health and agriculture handbook links passed')


if __name__ == '__main__':
    main()
