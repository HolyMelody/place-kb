"""Verify the water feature and its river maps on disk or on the LAN."""
import argparse
import json
from pathlib import Path
from urllib.parse import unquote, urlsplit

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
ATLAS = ROOT / '人类阅读/图集'
COUNTY = '宾川的水.html'
RIVER = '沙中村旁的河.html'


def verify(page, base, width, branches):
    def open_page(name):
        response = page.goto(base + name)
        assert response and response.ok, (name, response)

    def follow(link):
        page.locator(f'a[href="{link}"]').first.click()
        page.wait_for_load_state()
        dest = urlsplit(page.url)
        assert unquote(dest.path).endswith('/' + link), dest

    def layout():
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), (width, page.url)
        assert page.evaluate("getComputedStyle(document.body).getPropertyValue('--river').trim()") == '#1c617b'
        assert page.evaluate("""[...document.querySelectorAll('a[href^="#"]')].every(
            a => document.getElementById(a.hash.slice(1)))""")

    open_page('index.html')
    assert page.locator('#water').is_visible()
    follow(COUNTY)
    layout()
    assert page.locator('.metrics dt').count() == 4
    follow(RIVER)
    layout()
    assert page.locator('figure img').count() == 2
    assert page.evaluate("""Promise.all([...document.images].map(i=>i.decode()))
        .then(()=>[...document.images].every(i=>i.naturalWidth===660))""")
    page.locator('nav a[href="#model"]').click()
    assert urlsplit(page.url).fragment == 'model'
    assert page.locator('#model').bounding_box()['y'] < 10
    rows = page.locator('.candidates li').all_text_contents()
    assert len(rows) == len(branches) == 12
    for row, t in zip(rows, branches):
        x, y = t['confluence']['point']
        assert f'{x:.5f}°E，{y:.5f}°N' in row and t['direction_400m_upstream'] in row
        assert f"{t['catchment_km2']:.1f} km²" in row
    for name in ('03-水与流域.html', '09-水与流域手册.html'):
        open_page(name)
        assert page.locator(f'a[href="{COUNTY}"]').is_visible()
        follow(RIVER)
        layout()
    for name in ('overview', 'local'):
        open_page('img/river-' + name + '.svg')
        assert page.locator('svg').is_visible()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', default=ATLAS.as_uri())
    base = parser.parse_args().base.rstrip('/') + '/'
    data = json.loads((ROOT/'02-自然/地形水系/宾居河_汇水复核.json').read_text(encoding='utf8'))
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel='msedge')
        for width in (320, 390, 1200):
            page = browser.new_page(viewport={'width': width, 'height': 900})
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            verify(page, base, width, data['model']['tributaries'])
            assert not errors, errors
            page.close()
            print(f'{width}px passed: water routes, layout, CSS, maps and 12 model entries')
        browser.close()


if __name__ == '__main__':
    main()
