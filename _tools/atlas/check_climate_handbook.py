"""Verify climate handbook tables against the original cached climate data in Edge."""

from pathlib import Path

from playwright.sync_api import sync_playwright

from verify_climate import calculate


ATLAS = Path(__file__).resolve().parents[2] / '人类阅读/图集'
HANDBOOK = ATLAS / '08-气候手册.html'


def main():
    summary, _ = calculate()
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel='msedge')
        try:
            page = browser.new_page()
            page.goto(HANDBOOK.as_uri())
            tables = page.locator('table')
            rows = tables.nth(0).locator('tr').all()[1:]
            assert len(rows) == len(summary['points']) == 14
            for row, point in zip(rows, summary['points']):
                rain = point['pr_fit']
                assert row.locator('td').all_text_contents() == [
                    '镇政府（基准）' if point['id'] == 'binju-gov' else point['name'],
                    f"{point['elevation']:.0f}", f"{point['tmean']:.1f}",
                    '超出拟合范围' if rain is None else f"{rain:.0f}",
                    *(f"{point[k]['mean']:.1f}" for k in ('tmin_le_2', 'tmin_le_0', 'tmax_ge_30')),
                    f"{point['tmean_ge_10']['mean']:.0f}",
                ]
            rows = tables.nth(1).locator('tr').all()[1:]
            for row, elevation in zip(rows, ('binju-gov', 'shazhong', 'wulongba'), strict=True):
                point = next(p for p in summary['points'] if p['id'] == elevation)
                gdd = point['gdd10']
                assert row.locator('td').all_text_contents()[1:4] == [
                    f"{point['elevation']:.0f}", f"{gdd['mean']:.0f} ℃·d",
                    f"{gdd['min']:.0f}—{gdd['max']:.0f}",
                ]
            rows = tables.nth(2).locator('tr').all()[1:]
            assert len(rows) == 12
            for month, row in enumerate(rows, 1):
                expected = summary['monthly'][str(month)]
                assert row.locator('td').all_text_contents() == [
                    f'{month} 月',
                    *(f"{expected[k]:.1f}" for k in ('tmean', 'tmax', 'tmin')),
                    *(f"{expected[k]:.0f}" for k in ('pr', 'et0')),
                    f"{expected['wet_days_ge_1']:.1f}", f"{expected['rh_mean_pct']:.0f}",
                ], month
            for width in (320, 390, 768, 1200):
                page.set_viewport_size({'width': width, 'height': 750})
                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), width
            page.set_viewport_size({'width': 320, 'height': 750})
            sections = page.locator('.table-scroll').all()
            assert len(sections) == tables.count()
            for section in sections:
                assert section.get_attribute('role') == 'region'
                assert section.get_attribute('aria-label')
                assert section.get_attribute('tabindex') == '0'
                section.focus()
                assert section.evaluate('e => e === document.activeElement')
            first = sections[0]
            assert first.evaluate('e => e.scrollWidth > e.clientWidth')
            first.evaluate('e => {e.scrollLeft = 80}')
            assert first.evaluate('e => e.scrollLeft > 0')
        finally:
            browser.close()
    print('Climate handbook: 14 points, 3 GDD10 summaries, 12 months and 4 viewport widths passed')


if __name__ == '__main__':
    main()
