"""Test reader entrances and initial rendering in Edge, locally or over HTTP."""

import argparse
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit

from playwright.sync_api import sync_playwright


ATLAS = Path(__file__).resolve().parents[2] / '人类阅读/图集'
ROUTES = {
    '第一次来宾居': (
        '沙中到宾居.html#road', '沙中的钱与手续.html', '沙中村.html', '沙中村史与地名.html', '沙中周围的山.html',
        '沙中看山.html', '沙中认山记录.html', '01-地形骨架.html',
    ),
    '回乡生活，想做点事': (
        '沙中到宾居.html#return', '07-把图连起来读.html', '09-水与流域手册.html',
        '12-农业手册.html', '宾川病虫草害.html#choose', '宾居冬早小葱.html', '宾居种植与卖货机会.html', '沙中到宾居.html#trade',
        '卖菜算账.html', '沙中走访手册.html#trade',
    ),
    '在村里种地过日子': (
        '沙中到宾居.html#water', '沙中田间用水.html', '02-天气与气候.html', '09-水与流域手册.html',
        '12-农业手册.html#h7', '宾川病虫草害.html', '宾居种植与卖货机会.html#crops', '沙中走访手册.html', '13-灾害与应急.html#h9',
    ),
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', default=ATLAS.as_uri())
    args = parser.parse_args()
    base = args.base.rstrip('/') + '/'
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel='msedge')
        for width in (390, 1200):
            page = browser.new_page(viewport={'width': width, 'height': 900})
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            for title, links in ROUTES.items():
                for link in links:
                    response = page.goto(base + 'index.html')
                    assert response and response.ok, response
                    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
                    section = page.locator('.route').filter(has=page.get_by_role('heading', name=title, exact=True))
                    assert section.get_by_role('link').count() == len(links), title
                    with page.expect_navigation() as navigation:
                        section.locator(f'a[href="{link}"]').click()
                    assert navigation.value and navigation.value.ok, (link, navigation.value)
                    dest = urlsplit(page.url)
                    path, _, fragment = link.partition('#')
                    assert unquote(dest.path).endswith('/' + path) and unquote(dest.fragment) == fragment
                    if fragment:
                        assert page.locator('#' + fragment).is_visible(), link
                    if path in ('沙中到宾居.html', '沙中的钱与手续.html', '沙中村史与地名.html', '卖菜算账.html', '沙中田间用水.html', '宾川病虫草害.html', '宾居冬早小葱.html', '宾居种植与卖货机会.html'):
                        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), width
                    if path == '沙中的钱与手续.html':
                        body = page.inner_text('body')
                        assert '317,170' in body and '30,950' in body, '残疾两项补贴全县对宾居缺失'
                        assert '108,400' in body and '23,000' in body, '临时救助乡镇分布缺失'
                        assert '920' in body and '1,120' in body, '殡葬三情形缺失'
                        assert '7 日' in body and '150 平方米' in body, '宅基地时限与面积缺失'
                    if path == '沙中到宾居.html' and fragment == 'water':
                        body = page.inner_text('body')
                        assert '镇属公司' in body and '村集体' in body, '饮水口径缺失'
                        assert '1262' in body and '应转尽转' in body, '防汛口径缺失'
                        assert '66 份' in body and '12314' in body, '饮水水质口径缺失'
                    if path == '沙中到宾居.html' and fragment == 'trade':
                        body = page.inner_text('body')
                        assert '星期二' in body and '烟火集市' in body, '街天提示缺失'
                        assert '14 元/公斤' in body and '5500 亩' in body, '零售价口径卡缺失'
                    if path == '沙中到宾居.html' and fragment == 'road':
                        body = page.inner_text('body')
                        assert '宾居邮政支局' in body and '12:30' in body, '邮政节点缺失'
                        assert '07:30' in body and '拖拉机站' in body, '9 路官方口径缺失'
                        assert '不接生' in body and '3061772' in body, '卫生院能力边界缺失'
                        assert '完小' in body and '7140828' in body, '教育节点缺失'
                        assert '1.38 万' in body and '8 度' in body, '镇区规划要点缺失'
                        assert '150 平方米' in body and '农村宅基地批准书' in body, '宅基地口径缺失'
                        assert '沙中小组' in body and '龙口村委会' in body, '村组建制层级缺失'
                        assert '龙口完小' in body and '270 余名' in body, '完小线索缺失'
                        assert '150 个' in body and '92%' in body, '物流口径缺失'
                        assert '乡村清洁条例' in body and '一事一议' in body, '保洁费口径缺失'
                        assert '7326783' in body and '7143850' in body, '供电口径缺失'
                        assert '50 亩以下' in body and '发包方备案' in body, '土地流转口径缺失'
                        assert 'C 级或 D 级危房' in body and '建新必须拆旧' in body, '危房改造口径缺失'
                        assert '二倍工资' in body and '7140122' in body, '欠薪维权口径缺失'
                        assert '500 元' in body and '7143128' in body, '医保报销口径缺失'
                        assert '7370398' in body and '先付后补' in body, '殡葬办理口径缺失'
                        assert '405,156' in body and '31,144' in body, '民政兜底发放账缺失'
                        assert '27,648' in body and '7144804' in body, '临时救助上限与救助电话缺失'
                        assert '0.51 元/度' in body and '1561—3600' in body, '居民阶梯与多人口电价缺失'
                        assert '暂停新增接入' in body and '0.3358' in body, '光伏承载力与上网电价缺失'
                        assert '不低于 5000 元/年' in body and '400 万元' in body, '雨露计划口径缺失'
                        assert '住不住校差一倍' in body and '1250' in body, '义务教育两档差额缺失'
                        assert '236 元/月' in body and '1305 元/月' in body, '养老算例缺失'
                        assert '2400 元' in body and '免申即享' in body, '丧葬补助与高龄津贴缺失'
                        assert '8 立方米' in body and '30 立方米' in body, '采伐两个口子缺失'
                        assert '0872-7142169' in body and '无证采伐' in body, '林草局电话与罚则缺失'
                        assert '提前 3 天' in body and '提前 15 天' in body, '检疫申报时限缺失'
                        assert '5 万—10 万元' in body and '10—20 倍' in body, '私屠滥宰罚则缺失'
                        assert '48 小时内' in body and '不予理赔' in body, '无害化与理赔前提缺失'
                        assert '0871-65749549' in body and '121 个品目' in body, '省厅电话与补贴范围缺失'
                        assert '100%' in body and '6%' in body, '宾川核验比例缺失'
                        assert '2 万元' in body and '10 台' in body, '报废补贴上限与台数缺失'
                        assert '3,037' in body and '317,170' in body, '宾川护理补贴账缺失'
                        assert '296' in body and '30,950' in body, '宾居镇账缺失'
                        assert '跨省通办' in body and '居住证' in body, '跨省通办口径缺失'
                        assert '108,400' in body and '34 件' in body, '宾川临时救助账缺失'
                        assert '4,608' in body and '768' in body, '临时救助上限缺失'
                        assert '7,000' in body and '1.52' in body, '龙口实例缺失'
                        assert '920' in body and '360 元/车·次' in body, '殡仪馆价目缺失'
                        assert '1,000 元' in body and '火化补助' in body, '火化补助缺失'
                        assert '2,000 元/人' in body and '没有线上渠道' in body, '特困丧葬费缺失'
                        assert '60 日' in body and '40 元' in body, '身份证法定发放期限与补领工本费缺失'
                        assert '25 km/h' in body and '0872-7140006' in body, '电动自行车界限与车管所电话缺失'
                        assert '0872-7142636' in body and '金城印象天街三楼' in body, '登记窗口缺失'
                        assert '15 个工作日' in body and '房地一体' in body, '继承公告期与房地一体缺失'
                        assert '156 户' in body and '36 起' in body, '金牛镇执法数缺失'
                    if path == '沙中村.html':
                        assert page.locator('#labels').is_visible()
                        assert page.locator('canvas').is_visible()
            for name in ('03-水与流域.html', '09-水与流域手册.html'):
                response = page.goto(base + name)
                assert response and response.ok, (name, response)
                assert page.evaluate('Promise.all([...document.images].map(img => img.decode())).then(() => true)'), name
            response = page.goto(base + quote('沙中村旁的河.html'))
            assert response and response.ok, response
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), width
            assert page.locator('#flow').is_visible() and page.locator('#flow svg.flow').is_visible()
            assert page.locator('#flow svg.flow').bounding_box()['width'] > 240
            river = page.inner_text('body')
            assert '297.016' in river and '391,642' in river, '汇水与累积数字缺失'
            assert '150 格' in river and '58 段' in river, '阈值与河段数缺失'
            assert '828×778' in river and '27.87×30.69' in river, '格网口径缺失'
            assert '粒子方向 ≠ 流速' in river and '格网累加值' in river, '两条误读提示缺失'
            assert not errors, errors
            print(f'{width}px: three reader entrances, {sum(map(len, ROUTES.values()))} links and both water pages passed')
            page.close()
        browser.close()


if __name__ == '__main__':
    main()
