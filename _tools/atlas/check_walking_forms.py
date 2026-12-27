"""Test the offline Shazhong walking handbook from the repository root.

Install Playwright and PyMuPDF with `py -3 -m pip install playwright pymupdf`.
This script uses the installed Microsoft Edge and checks real PDFs in memory.
Run with `py -3 _tools/atlas/check_walking_forms.py`.
"""

from pathlib import Path
from urllib.parse import unquote

import pymupdf
from playwright.sync_api import sync_playwright


ROOT = Path(__file__).resolve().parents[2]
LOCATION = (ROOT / '人类阅读/图集/沙中走访手册.html').as_uri()
FORMS = {
    'ditch': '沟渠通水记录',
    'rain': '雨后积水记录',
    'cold': '地块低温记录',
    'trade': '经营惯例走访',
}
TEST_VALUE = '测试文本：看见一段水迹。\n第二行。'


def print_pdf(page):
    return pymupdf.open(stream=page.pdf(prefer_css_page_size=True), filetype='pdf')


def check_a4(page):
    assert abs(page.rect.width - 595.3) < 2, page.rect
    assert abs(page.rect.height - 841.9) < 2, page.rect


def check_blank_forms(page):
    with print_pdf(page) as pdf:
        assert len(pdf) == len(FORMS), len(pdf)
        for sheet, title in zip(pdf, FORMS.values()):
            check_a4(sheet)
            content = sheet.get_text()
            assert title in content and TEST_VALUE.splitlines()[0] not in content, content


def check_long_print(page):
    # Reproduce a long note entered on a phone-width screen. Compare the entire
    # note after removing only PDF-generated spaces and line breaks.
    page.set_viewport_size({'width': 320, 'height': 780})
    page.goto(LOCATION)
    page.evaluate('window.print = () => {}')
    section = page.locator('#trade')
    chunk = '在村里走访记下这几条线索还需要复查'
    for repetitions in (10, 30, 125, 430):
        record = '长文开头' + chunk * repetitions + '长文结束'
        section.locator('textarea').last.fill(record)
        section.locator('[data-print]').click()
        with print_pdf(page) as pdf:
            assert (len(pdf) == 1 if repetitions <= 30 else len(pdf) > 1), (repetitions, len(pdf))
            for sheet in pdf:
                check_a4(sheet)
            content = ''.join(''.join(sheet.get_text() for sheet in pdf).split())
            assert record in content, (repetitions, len(pdf))


def check_handbook(browser):
    page = browser.new_page(viewport={'width': 320, 'height': 780}, accept_downloads=True)
    errors, requests = [], []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.on('request', lambda request: requests.append(request.url))
    page.goto(LOCATION)

    for width in (320, 390, 768, 1200):
        page.set_viewport_size({'width': width, 'height': 780})
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), width
        assert page.locator('textarea').count() == 28

    # Replace only the native print dialog; PDF generation still uses Edge.
    page.evaluate('window.print = () => {}')
    for anchor, title in FORMS.items():
        page.locator(f'.toc a[href="#{anchor}"]').click()
        assert page.url.endswith('#' + anchor), page.url
        section = page.locator('#' + anchor)
        assert section.locator('h2').inner_text() == title
        assert section.locator('textarea').count() == 7
        section.locator('textarea').first.fill(TEST_VALUE)
        with page.expect_download() as captured:
            section.locator('[data-save]').click()
        download = captured.value
        assert download.suggested_filename == f'沙中-{title}.txt'
        data = download.path().read_text(encoding='utf-8-sig')
        assert TEST_VALUE in data and data.count('（未填写）') == 6
        others = tuple(other for other in FORMS.values() if other != title)
        assert all(other not in data for other in others), data

        section.locator('[data-print]').click()
        assert page.locator('body.print-one').count() == 1
        with print_pdf(page) as pdf:
            assert len(pdf) == 1, (title, len(pdf))
            check_a4(pdf[0])
            content = pdf[0].get_text()
            assert title in content and all(other not in content for other in others), content
            assert all(line in content for line in TEST_VALUE.splitlines()), content
        assert page.locator('body.print-one').count() == 0

    assert requests == [LOCATION], requests
    page.reload()
    assert page.locator('textarea').evaluate_all('els => els.every(e => !e.value)')
    check_blank_forms(page)
    check_long_print(page)

    for link in ('沙中村.html', '沙中认山记录.html'):
        page.goto(LOCATION)
        page.locator(f'a[href="{link}"]').click()
        assert unquote(page.url).endswith('/' + link), page.url
        assert page.locator('h1').count() > 0

    plain = browser.new_page(java_script_enabled=False)
    plain.goto(LOCATION)
    assert not plain.locator('[data-save]').first.is_visible()
    assert plain.locator('noscript p').is_visible()
    assert '脚本关闭。' in plain.locator('noscript p').inner_text()
    check_blank_forms(plain)
    assert not errors, errors


def main():
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel='msedge')
        try:
            check_handbook(browser)
        finally:
            browser.close()
    print('PASS: responsive layout, links, local downloads, A4 printing, '
          'long text preservation, JavaScript-free blank forms, no network')


if __name__ == '__main__':
    main()
