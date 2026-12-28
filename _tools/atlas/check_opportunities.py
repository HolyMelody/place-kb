"""Verify the opportunity page's links, examples and script-free layout."""

import argparse
from decimal import ROUND_CEILING, Decimal as D
from pathlib import Path
from urllib.parse import unquote

from playwright.sync_api import sync_playwright

ATLAS = Path(__file__).resolve().parents[2] / '人类阅读/图集'
PAGE = '宾居种植与卖货机会.html'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', default=ATLAS.as_uri())
    base = parser.parse_args().base.rstrip('/') + '/'
    fee, variable_cost = D('0.38'), D('0.08')
    margin = fee - variable_cost
    fixed, return_fee = D(180), D(70)
    farmer_cap = D('0.55') - D('0.12')
    light, full = D(450), D(800)

    def fee_floor(weight, extra=D(0)):
        return (variable_cost + (fixed + extra) / weight).quantize(D('0.01'), rounding=ROUND_CEILING)

    grade_net = D('0.80') * D('4.80') + D('0.15') * D('2.50') - D('0.40')
    expected = {
        'pool-even': f'{fixed / margin:.0f} 公斤',
        'pool-return': f'亏 {return_fee + fixed - full * margin:.0f} 元',
        'pool-cap': f'{farmer_cap:.2f} 元/公斤',
        'pool-floor-light': f'{fee_floor(light):.2f} 元/公斤',
        'pool-floor-base': f'{fee_floor(full):.2f} 元/公斤',
        'pool-floor-extra': f'{fee_floor(full, return_fee):.2f} 元/公斤',
        'pool-carrier-gain': f'{full * margin - fixed:.0f} 元',
        'pool-farmer-gain': f'{farmer_cap - fee:.2f} 元/公斤',
        'grade-net': f'{grade_net:.3f} 元/公斤',
        'grade-gain': f'{grade_net - D("3.80"):.3f} 元/公斤',
    }
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel='msedge')
        for width in (320, 390, 1200):
            page = browser.new_page(viewport={'width': width, 'height': 850}, java_script_enabled=False)
            assert page.goto(base + PAGE).ok
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), width
            for section in ('known', 'crops', 'routes', 'verify'):
                page.locator(f'.localnav a[href="#{section}"]').click()
                assert page.url.endswith('#' + section) and page.locator('#' + section).is_visible()
            for candidate in ('okra', 'fig', 'pool', 'grading'):
                assert '何时停' in page.locator('#' + candidate).inner_text()
            okra = page.locator('#okra').inner_text()
            assert '县内零星线索' in okra
            assert '未指明乡镇村' in okra
            assert '日均≥15 ℃年均约 255 天' in okra
            assert '≥25 ℃仅约 3.5 天' in okra
            assert '不是播种深度地温' in okra
            assert '不是同一指标' in okra
            assert '叙事线索' in okra
            assert '仍缺记录' in page.locator('header .note').inner_text()
            known = page.locator('#known').inner_text()
            assert '脆蜜金柑' in known
            assert '宾居社区一处 113 亩' in known
            assert '不等于已投产或对外收购' in known
            assert '套种贡菜约 80 亩' in known
            assert '14000 立方米' in known
            assert '沙中是否可套种' in known
            assert '有效供应商不足三家' in known
            assert '299.5 万元' in known
            assert '12 个出料分级口' in known
            fig = page.locator('#fig').inner_text()
            assert '县内已有种植，沙中待核' in fig
            assert '州城镇' in fig and '金牛镇' in fig
            assert '报道未写基地所属乡镇' in fig
            assert '宏源基地所属乡镇待核' in fig
            assert '沙中、宾居仍无正文' in fig
            assert '不是同批实据' in fig
            weather = page.locator('#weather').inner_text()
            assert '0872-7142722' in weather
            assert '42 万元' in weather
            assert '逆温暖层带' in weather
            assert '炮点在哪' in weather
            insurance = page.locator('#insurance').inner_text()
            assert '四标段' in insurance
            assert '720 元/亩' in insurance
            assert '全部布在拉乌乡' in insurance
            assert '都不在这 16 个大宗里' in insurance
            routes_text = page.locator('#routes').inner_text()
            assert '平川镇历史对照' in routes_text
            assert '不能证明宾居或沙中现在仍接单' in routes_text
            delivery = page.locator('#delivery-evidence')
            assert '沙中站点、可收鲜菜、收货时段、收费和赔付仍待核' in delivery.inner_text()
            assert delivery.get_by_role('link').count() == 2
            assert '至少两个独立出货日' in page.locator('#pool').inner_text()
            fee_text = page.locator('#pool-fees').inner_text()
            assert '以下是假设' in fee_text
            assert '暂未证实沙中有配送缺口' in fee_text
            assert '假设' in page.locator('#verify .note').inner_text()
            for element_id, value in expected.items():
                assert page.locator('#' + element_id).inner_text() == value, element_id
            print(f'{width}px: four sections, four candidates, evidence labels and {len(expected)} values passed without scripts')
            page.close()
        page = browser.new_page(java_script_enabled=False)
        for origin, target in [
            ('12-农业手册.html', PAGE + '#crops'), ('沙中到宾居.html#trade', PAGE + '#routes'),
            (PAGE, '宾川病虫草害.html#record'), (PAGE, '沙中田间用水.html'),
            (PAGE, '沙中卖货问价.html'), (PAGE, '卖菜算账.html'),
            (PAGE + '#pool', '沙中一批货实账.html'),
        ]:
            assert page.goto(base + origin).ok
            with page.expect_navigation() as navigation:
                page.locator(f'a[href="{target}"]').first.click()
            assert navigation.value.ok and unquote(page.url).endswith('/' + target), target
        browser.close()
        print('Handbook, market, plant health, irrigation and trading links passed')


if __name__ == '__main__':
    main()
