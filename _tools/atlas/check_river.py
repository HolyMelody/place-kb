"""Verify the water feature and its river maps on disk or on the LAN."""
import argparse
import json
from pathlib import Path
from urllib.parse import unquote, urlsplit

from playwright.sync_api import sync_playwright
from river_wulong import DAM, MAOCAOPING, RENCHIHU

ROOT = Path(__file__).resolve().parents[2]
ATLAS = ROOT / '人类阅读/图集'
COUNTY = '宾川的水.html'
RIVER = '沙中村旁的河.html'


def verify(page, base, width, model, access, places):
    branches = model['tributaries']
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
    assert page.locator('[data-basin]').evaluate_all(
        '(cards) => cards.map(card => card.dataset.basin)') == ['桑园河', '平川河', '朵背箐', '清水河']
    page.locator('nav a[href="#town"]').click()
    assert urlsplit(page.url).fragment == 'town'
    assert page.locator('[data-water-place]').evaluate_all(
        '(cards) => cards.map(card => card.dataset.waterPlace)') == ['乌龙坝', '白土坡', '龙泉', '三家村']
    page.locator('#town a[href="沙中村旁的河.html#wulong"]').click()
    assert urlsplit(page.url).fragment == 'wulong'
    page.locator('#wulong a[href="#ref16"]').click()
    assert urlsplit(page.url).fragment == 'ref16'
    assert '2026 年 11 月 26 日' in page.locator('#ref16').inner_text()
    page.locator('#wulong a[href="#tributary-11"]').click()
    assert urlsplit(page.url).fragment == 'tributary-11'
    open_page(COUNTY)
    page.locator('nav a[href="#manage"]').click()
    page.locator('#manage summary').click()
    assert '水权交易 379 单' in page.locator('#manage').inner_text()
    page.locator('#manage a[href="沙中田间用水.html#ask"]').click()
    assert urlsplit(page.url).fragment == 'ask'
    page.locator('section[aria-labelledby="ask"] summary').click()
    assert '不能相加' in page.locator('section[aria-labelledby="ask"]').inner_text()
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    page.locator('a[href="宾川的水.html#manage"]').click()
    assert urlsplit(page.url).fragment == 'manage'
    page.locator('a[href="沙中村旁的河.html#places"]').click()
    assert urlsplit(page.url).fragment == 'places'
    open_page(COUNTY)
    page.locator('a[href="沙中村旁的河.html#access"]').click()
    assert urlsplit(page.url).fragment == 'access'
    assert page.locator('#access h2').is_visible()
    open_page(COUNTY)
    follow(RIVER)
    layout()
    assert page.locator('figure img').count() == 3
    assert page.evaluate("""Promise.all([...document.images].map(i=>i.decode()))
        .then(()=>[...document.images].every(i=>i.naturalWidth===660))""")
    page.locator('nav a[href="#model"]').click()
    assert urlsplit(page.url).fragment == 'model'
    assert page.locator('#model').bounding_box()['y'] < 10
    rows = page.locator('#model .candidates li').all_text_contents()
    assert len(rows) == len(branches) == 12
    for row, t in zip(rows, branches):
        x, y = t['confluence']['point']
        assert f'{x:.5f}°E，{y:.5f}°N' in row and t['direction_400m_upstream'] in row
        assert f"{t['extended_branch_km2']:.1f} km²" in row
    page.locator('nav a[href="#places"]').click()
    assert urlsplit(page.url).fragment == 'places'
    page.locator('#places summary').click()
    layout()
    rows = page.locator('[data-zone-summary]').all()
    assert len(rows) == 13 and sum(places['group_cell_counts']) == model['extension_check']['upstream_cell_count']
    for group, row in enumerate(rows):
        names = [p['name'] for p in places['points'] if list(p['group_samples']) == [str(group)]]
        assert row.get_attribute('data-zone-summary') == str(group)
        assert row.locator('small').inner_text() == ('、'.join(names) or '快照中未找到可稳定对应的地名点')
        assert f"{places['group_areas_km2'][group]:.1f} km²" in row.inner_text()
    rows[11].locator('a').click()
    assert urlsplit(page.url).fragment == 'tributary-11'
    ids = page.locator('#access li').evaluate_all(
        '(rows) => rows.flatMap(li => li.dataset.candidate.split(",").map(Number))')
    assert ids == [r['number'] for r in access['rows']]
    bridge = next(rd for rd in access['rows'][5]['roads']
                  if rd['tags'].get('bridge') == 'yes' and rd['river_crossings_in_radius'])
    cross = bridge['river_crossings_in_radius'][0]
    bridge_text = page.locator(f"a[href='https://www.openstreetmap.org/way/{bridge['way_id']}']").locator('..').inner_text()
    lon, lat = cross['point']
    assert f'{lon:.5f}°E、{lat:.5f}°N' in bridge_text
    assert f"{cross['distance_m']} 米" in bridge_text
    for name in ('03-水与流域.html', '09-水与流域手册.html'):
        open_page(name)
        assert page.locator(f'a[href="{COUNTY}"]').is_visible()
        follow(RIVER)
        layout()
    open_page('img/river-zones.svg')
    for i, geom in enumerate(places['zones'], 1):
        assert page.locator(f'[data-zone="{i}"]').count() == len(geom['coordinates'])
    for p in places['points']:
        dot = page.locator(f'[data-place="{p["name"]}"]')
        if dot.count():
            expected = '#8b4132' if len(p['group_samples']) > 1 else '#233831'
            assert dot.get_attribute('fill') == expected
    assert page.locator('[data-place]').count() == 11
    for label, (lon, lat) in [('wulong', DAM), ('maocaoping', MAOCAOPING)]:
        dam = page.locator(f'[data-dam="{label}"]')
        assert float(dam.get_attribute('x')) == round((lon - 100.26) * 2010 - 5, 1)
        assert float(dam.get_attribute('y')) == round((25.85 - lat) * 2010 * 1.105 - 5, 1)
    bounds = page.locator('[data-dam="renchihu"]')
    (west, south), (east, north) = RENCHIHU
    expected = [(west - 100.26) * 2010, (25.85 - north) * 2010 * 1.105,
                (east - west) * 2010, (north - south) * 2010 * 1.105]
    for key, value in zip(['x', 'y', 'width', 'height'], expected):
        assert float(bounds.get_attribute(key)) == round(value, 1)
    for name in ('overview', 'local'):
        open_page('img/river-' + name + '.svg')
        assert page.locator('svg').is_visible()
        outline = page.locator('path.catchment')
        expected = model['catchment_display_outline']['geometry']['coordinates'] if name == 'overview' else []
        assert outline.count() == len(expected)
        for shape, rings in zip(outline.all(), expected):
            assert shape.get_attribute('fill-rule') == 'evenodd'
            assert shape.get_attribute('d').count(' Z') == len(rings)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', default=ATLAS.as_uri())
    base = parser.parse_args().base.rstrip('/') + '/'
    data = json.loads((ROOT/'02-自然/地形水系/宾居河_汇水复核.json').read_text(encoding='utf8'))
    access = json.loads((ROOT/'02-自然/地形水系/宾居河_村边图上核查.json').read_text(encoding='utf8'))
    places = json.loads((ROOT/'02-自然/地形水系/宾居河_上游地名对照.json').read_text(encoding='utf8'))
    assert places['group_areas_km2'][1:] == [b['extended_branch_km2'] for b in data['model']['tributaries']]
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel='msedge')
        for width in (320, 390, 1200):
            page = browser.new_page(viewport={'width': width, 'height': 900})
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            verify(page, base, width, data['model'], access, places)
            assert not errors, errors
            page.close()
            print(f'{width}px passed: water routes, layout, CSS, maps and 12 model entries')
        browser.close()


if __name__ == '__main__':
    main()
