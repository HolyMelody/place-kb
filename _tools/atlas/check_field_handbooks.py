"""Verify the agriculture and emergency handbooks in Microsoft Edge.

Requires Playwright and PyMuPDF, as does check_walking_forms.py.
Run from the repository root: py -3 _tools/atlas/check_field_handbooks.py
"""

from pathlib import Path
from urllib.parse import unquote

import pymupdf
from playwright.sync_api import sync_playwright


ATLAS = Path(__file__).resolve().parents[2] / '人类阅读/图集'
AGRICULTURE = '12-农业手册.html'
EMERGENCY = '13-灾害与应急.html'
WALK = '沙中走访手册.html'
ACTIONS = ('地震', '滑坡', '山洪与内涝', '建筑火灾', '林草火情', '寒潮与干旱')
FIELDS = (
    '村组联络人和电话',
    '需帮忙撤离的家人和接应人',
    '地震后的撤离路线与集合点',
    '山洪或滑坡的撤离路线与集合点',
    '与村组核对日期',
)


def check_layout(page, widths=(320, 390, 768, 1200)):
    for width in widths:
        page.set_viewport_size({'width': width, 'height': 780})
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), (page.url, width)

    page.set_viewport_size({'width': 320, 'height': 780})
    wrappers = page.locator('.table-scroll')
    for wrapper in wrappers.all():
        assert wrapper.get_attribute('tabindex') == '0'
        assert wrapper.get_attribute('role') == 'region'
        assert wrapper.get_attribute('aria-label')
        assert wrapper.locator('table').count() == 1
        wrapper.focus()
        assert wrapper.evaluate('e => document.activeElement === e')
    assert wrappers.count() > 0
    assert wrappers.evaluate_all('nodes => nodes.some(e => e.scrollWidth > e.clientWidth)')
    first_wide = next(wrapper for wrapper in wrappers.all()
                      if wrapper.evaluate('e => e.scrollWidth > e.clientWidth'))
    first_wide.evaluate('e => e.scrollLeft = 80')
    assert first_wide.evaluate('e => e.scrollLeft > 0')


def check_walk_links(page, source, anchors):
    for anchor in anchors:
        page.goto((ATLAS / source).as_uri())
        page.locator(f'a[href="{WALK}#{anchor}"]').first.click()
        assert unquote(page.url).endswith(f'/{WALK}#{anchor}'), page.url
        assert page.locator(f'#{anchor} h2').count() == 1


def check_print(page):
    with pymupdf.open(stream=page.pdf(prefer_css_page_size=True), filetype='pdf') as pdf:
        assert len(pdf) == 1, len(pdf)
        sheet = pdf[0]
        assert abs(sheet.rect.width - 595.3) < 2, sheet.rect
        assert abs(sheet.rect.height - 841.9) < 2, sheet.rect
        plain = ''.join(sheet.get_text().split())
        for section in ('沙中家庭应急卡', '119', '120', *ACTIONS, *FIELDS):
            assert section in plain, (section, plain)
        for hidden in ('数据来源和待核事项', '直接看可打印的家庭应急卡', '本站所有数字', '打印家庭应急卡'):
            assert hidden not in plain, (hidden, plain)
        assert all(box[1] >= 0 and box[3] <= sheet.rect.height for box in sheet.get_text('blocks'))


def main():
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel='msedge')
        try:
            page = browser.new_page()
            errors, bad_responses, requests = [], [], []
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.on('requestfailed', lambda request: bad_responses.append(request.url))
            page.on('request', lambda request: requests.append(request.url))
            page.goto((ATLAS / AGRICULTURE).as_uri())
            check_layout(page)
            assert page.locator('.table-scroll table').count() == page.locator('table').count() == 8
            check_walk_links(page, AGRICULTURE, ('ditch', 'cold'))
            page.goto((ATLAS / EMERGENCY).as_uri())
            check_layout(page)
            assert page.locator('.table-scroll table').count() == page.locator('table').count()
            page.locator('.card-jump').click()
            assert page.url.endswith('#h9')
            print_button = page.get_by_role('button', name='打印家庭应急卡（A4）')
            page.evaluate('() => { window.printCalls = 0; window.print = () => window.printCalls++; }')
            assert page.evaluate('window.printCalls') == 0
            print_button.click()
            page.wait_for_function('window.printCalls === 1', timeout=2500)
            assert page.locator('.actions dt').all_text_contents() == list(ACTIONS)
            assert page.locator('.write-line b').all_text_contents() == list(FIELDS)
            check_print(page)

            plain = browser.new_page(java_script_enabled=False)
            plain.set_viewport_size({'width': 320, 'height': 780})
            plain.goto((ATLAS / EMERGENCY).as_uri())
            assert not plain.locator('#print-card').is_visible()
            check_print(plain)
            assert not errors, errors
            assert not bad_responses, bad_responses
            assert all(url.startswith('file:') for url in requests), requests
        finally:
            browser.close()
    print('PASS: agriculture and emergency layout, keyboard-accessible tables, walking links, '
          'working print button and standalone one-page A4 card with and without JavaScript')


if __name__ == '__main__':
    main()
