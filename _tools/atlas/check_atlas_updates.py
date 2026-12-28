"""Verify the atlas release notes and links with JavaScript disabled."""

import argparse
from datetime import date
from pathlib import Path
from urllib.parse import unquote, urlsplit

from playwright.sync_api import sync_playwright

ATLAS = Path(__file__).resolve().parents[2] / '人类阅读/图集'
UPDATES = '图集更新记录.html'
ENTRANCES = ('index.html', '宾川的水.html')
WIDTHS = (320, 390, 1200)


def published_date(time):
    value = date.fromisoformat(time.get_attribute('datetime'))
    assert ' '.join(time.inner_text().split()) == f'{value.year} 年 {value.month} 月 {value.day} 日'
    return value


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', default=ATLAS.as_uri())
    base = parser.parse_args().base.rstrip('/') + '/'
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel='msedge')
        page = browser.new_page(java_script_enabled=False)
        for width in WIDTHS:
            page.set_viewport_size({'width': width, 'height': 850})
            for entry in ENTRANCES:
                assert page.goto(base + entry + '#updates').ok, entry
                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), (entry, width)
                note = page.locator('#updates')
                assert note.is_visible(), entry
                stamp = published_date(note.locator('time'))
                with page.expect_navigation() as navigation:
                    note.get_by_role('link', name='查看更新记录').click()
                assert navigation.value.ok, entry
                assert unquote(urlsplit(page.url).path).endswith('/' + UPDATES), page.url
                assert stamp == published_date(page.locator('#latest-date')), entry
                assert page.locator('#latest').is_visible()
                assert page.locator('#history').is_visible()
                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), (UPDATES, width)
        for section in ('#latest', '#history'):
            links = page.locator(section + ' a').evaluate_all('(links) => links.map(a => a.href)')
            assert links, section
            seen = set()
            for href in links:
                key = (unquote(urlsplit(href).path), unquote(urlsplit(href).fragment))
                if key in seen:
                    continue
                seen.add(key)
                response = page.goto(href)
                current = unquote(urlsplit(page.url).path)
                assert current == key[0], (href, page.url)
                # 同文档锚点跳转时 Playwright 返回 None，此时以落地路径为准
                assert response is None or response.ok, href
                fragment = key[1]
                if fragment:
                    assert page.evaluate('(id) => Boolean(document.getElementById(id))', fragment), href
            assert page.goto(base + UPDATES).ok
        history = [published_date(time) for time in page.locator('#history time').all()]
        assert history and [stamp, *history] == sorted([stamp, *history], reverse=True)
        browser.close()
    print(f'PASS: both entrances, consistent date {stamp}, latest and history links, three widths, no scripts')


if __name__ == '__main__':
    main()
