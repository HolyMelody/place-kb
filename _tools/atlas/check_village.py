"""Test the village terrain pages locally or over HTTP using Edge."""
import argparse
import sys
from pathlib import Path
sys.path.insert(0, '_tmp/pwlib')
from playwright.sync_api import sync_playwright

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--base', default=(Path(__file__).resolve().parents[2] / '人类阅读/图集').as_uri())
base = parser.parse_args().base.rstrip('/') + '/'
with sync_playwright() as pw:
    browser = pw.chromium.launch(channel='msedge')
    p = browser.new_page()
    errors = []
    p.on('pageerror',lambda error:errors.append(str(error)))
    for width in (390,1200):
        p.set_viewport_size(dict(width=width,height=950))
        response = p.goto(base+'沙中周围的山.html')
        assert response and response.ok, response
        assert p.evaluate('document.body.scrollWidth<=innerWidth')
        Path('_tmp').mkdir(exist_ok=True)
        p.screenshot(path=f'_tmp/hills{width}.png')
        for i,group in [('list',7),('wind',8)]:
            buttons=p.locator('#'+i+' button')
            assert buttons.count()==group
            for b in buttons.all():
                b.click()
                assert b.get_attribute('aria-pressed')=='true'
        p.locator('#wind button').nth(3).click()
        assert '1707' in p.locator('#profile').text_content()
        p.locator('nav a').last.click()
        p.wait_for_selector('#labels')
        assert '1666' in p.locator('#labels').inner_text()
        assert p.evaluate('document.body.scrollWidth<=innerWidth')
        for key in ['cross','right','plus','minus','topview','pick']:
            p.locator('#'+key).click()
        for k in [.32,.72]:
            p.locator('canvas').click(position={'x':p.evaluate('w')*k,'y':p.evaluate('h')*.5})
        assert 'B' in p.locator('#labels').inner_text()
        p.click('#oblique')
        p.click('#reset')
        assert not errors,errors
        print(width,'OK',flush=True)
    browser.close()
