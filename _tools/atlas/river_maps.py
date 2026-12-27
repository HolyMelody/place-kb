"""Draw north-up river maps and matching tables from the fixed terrain and place data."""
import json
from html import escape
from pathlib import Path
from river_wulong import DAM, MAOCAOPING, RENCHIHU

ROOT = Path(__file__).resolve().parents[2]
ATLAS = ROOT / '人类阅读/图集'
data = json.loads((ROOT / '02-自然/地形水系/宾居河_汇水复核.json').read_text(encoding='utf-8'))
osm, model = data['osm'], data['model']
places = json.loads((ROOT / '02-自然/地形水系/宾居河_上游地名对照.json').read_text(encoding='utf8'))
assert places['group_areas_km2'][1:] == [t['extended_branch_km2'] for t in model['tributaries']]
MARKERS = {
    '西村': (-14,-20), '甸头': (-15,17), '排营': (13,23),
    '上杨柳村': (-13,-9), '水碓岭': (-13,17), '河底': (-18,-20),
    '下龙潭': (-18,-9), '小龙潭': (-18,20), '乌龙坝村': (12,18),
    '沙中村': (-42,-94), '龙口村委会': (24,-107),
}
branches = model['tributaries']
assert len(branches) == 12


def draw(local):
    left, top, scale, height = (100.450, 25.7148, 17200, 330) if local else (100.255, 25.854, 1780, 550)
    def xy(pt):
        return (pt[0]-left)*scale, (top-pt[1])*scale*1.105
    svg = [f'<svg xmlns="http://www.w3.org/2000/svg" width="660" height="{height}" viewBox="0 0 660 {height}">',
           '<rect width="100%" height="100%" fill="#f6f7ed"/>',
           '<g font-family="Microsoft YaHei,sans-serif" font-size="21" fill="#253e38" stroke-linecap="round" stroke-linejoin="round">']
    def label(x, y, name, anchor="middle", size=21):
        svg.append(f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" text-anchor="{anchor}" stroke="#f6f7ed" stroke-width="6" paint-order="stroke">{name}</text>')
    def line(points, color, width, dash='none'):
        coords = ' '.join('%.1f,%.1f' % xy(p) for p in points)
        svg.append(f'<polyline points="{coords}" fill="none" stroke="{color}" stroke-width="{width}" stroke-dasharray="{dash}"/>')
    def mark(pt, name, dx, dy, side='middle'):
        x,y = xy(pt)
        svg.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="5" fill="#233831" stroke="white" stroke-width="2"/>')
        label(x+dx,y+dy,name,side)
    if not local:
        for polygon in model['catchment_display_outline']['geometry']['coordinates']:
            path = ' '.join('M' + ' L'.join('%.1f %.1f' % xy(p) for p in ring) + ' Z'
                            for ring in polygon)
            svg.append(f'<path class="catchment" d="{path}" fill="#dcead9" stroke="#557c61" '
                       'stroke-width="1.8" fill-rule="evenodd"/>')
    line(model['main_trace']['coordinates'], '#408479', 3, '7 6')
    for t in branches:
        line(t['coordinates'], '#af6433', 3, '6 6')
    for key in ('sangyuan_upstream_way', 'sangyuan_downstream_way'):
        line(osm[key]['coordinates'], '#669fb4', 6)
    line(osm['named_binjuriver']['coordinates'], '#146489', 5)
    offsets = {5:(-16,-31),6:(14,-29),7:(18,-27),8:(0,31),9:(-10,31),10:(7,34),11:(24,-22)} if local else {
        1:(-26,-7),2:(18,-25),3:(20,25),4:(21,-25),12:(14,28)}
    for i,(dx,dy) in offsets.items():
        x,y = xy(branches[i-1]['confluence']['point'])
        svg.append(f'<path d="M{x:.1f} {y:.1f}l{dx} {dy}" stroke="#713f22" stroke-width="1.8"/>'
                   f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4" fill="#713f22"/>'
                   f'<circle cx="{x+dx:.1f}" cy="{y+dy:.1f}" r="14" fill="#88421f"/>'
                   f'<text x="{x+dx:.1f}" y="{y+dy+6:.1f}" fill="white" font-size="17" text-anchor="middle">{i}</text>')
    if local:
        for key,place in osm['representative_points'].items():
            mark(place['representative_point'], key, 0, -14)
        label(75,34,'沙中与龙口 · 局部','start')
        label(332,295,'宾居河向东流 →')
    else:
        mark(model['main_trace']['model_head']['point'], '模型推算的上游端点', 12,-6,'start')
        mark([100.31722,25.77194],'茅草坪水库', 0,-16)
        mark([100.4259845,25.7268897],'河底水库', -10,31,'end')
        mark(osm['confluence'],'入桑园河',-12,-12,'end')
        label(622,147,'桑园河', 'end')
        x,y=xy([100.450,25.7148])
        svg.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="68.3" height="37.7" fill="none" stroke="#254f47" stroke-width="2"/>')
        label(x+34,y-11,'沙中与龙口')
        label(400,510,'框内 5 至 11 号见局部图')
        label(400,471,'浅绿色 · 地形推算的汇水范围',size=20)
    n=500 if local else 5000
    w=n/100300*scale
    svg.append(f'<path d="M21 {height-39}v8h{w:.1f}v-8 M625 76V39l-7 13m7-13 7 13" fill="none" stroke="#253e38" stroke-width="3"/>')
    label(21+w/2,height-48,'500 米' if local else '5 千米',size=18)
    label(625,29,'北')
    label(640,height-10,'© OpenStreetMap contributors · ODbL', 'end',14)
    svg.append('</g></svg>')
    name = 'river-local' if local else 'river-overview'
    (ATLAS / f'img/{name}.svg').write_text('\n'.join(svg)+'\n',encoding='utf-8',newline='\n')


def draw_zones():
    def xy(p):
        return (p[0]-100.26)*2010, (25.85-p[1])*2010*1.105

    svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="660" height="570" viewBox="0 0 660 570">',
           '<rect width="100%" height="100%" fill="#f6f7ed"/>',
           '<g font-family="Microsoft YaHei,sans-serif" fill="#233831" stroke-linejoin="round" stroke-linecap="round">']

    def paths(geometry, fill, stroke, extra):
        for polygon in geometry['coordinates']:
            d = ' '.join('M' + ' L'.join('%.1f %.1f' % xy(p) for p in ring) + ' Z' for ring in polygon)
            svg.append(f'<path {extra} d="{d}" fill="{fill}" stroke="{stroke}" fill-rule="evenodd"/>')

    def line(points, stroke, width):
        coords = ' '.join('%.1f,%.1f' % xy(p) for p in points)
        svg.append(f'<polyline points="{coords}" fill="none" stroke="{stroke}" stroke-width="{width}"/>')

    def label(x, y, name, anchor='middle', size=19):
        svg.append(f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" text-anchor="{anchor}" '
                   f'stroke="#f6f7ed" stroke-width="5" paint-order="stroke">{escape(name)}</text>')

    paths(model['catchment_display_outline']['geometry'], '#e1eadf', '#8ba894', 'class="basin"')
    colors = ['#dce4b9','#d1dfed','#f3d89e','#cbd9c3','#f4dfbf','#e3cddf',
              '#c9deeb','#ebd5bb','#e3cddf','#d5e1c0','#e6d2e0','#f3d89e']
    for i, (zone, color) in enumerate(zip(places['zones'], colors), 1):
        paths(zone, color, '#647e6d', f'data-zone="{i}"')
    line(osm['named_binjuriver']['coordinates'], '#146489', 4)
    for key in ('sangyuan_upstream_way','sangyuan_downstream_way'):
        line(osm[key]['coordinates'], '#669fb4', 4)
    offsets = [(-14,12),(0,-22),(12,-18),(10,-20),(-22,32),(-3,52),
               (10,36),(-21,-31),(-3,-55),(23,-29),(2,46),(0,-23)]
    for i, (b, (dx,dy)) in enumerate(zip(branches, offsets), 1):
        x, y = xy(b['confluence']['point'])
        svg.append(f'<path d="M{x:.1f} {y:.1f}l{dx} {dy}" stroke="#743e25"/>'
                   f'<circle cx="{x+dx:.1f}" cy="{y+dy:.1f}" r="11" fill="#88421f"/>'
                   f'<text x="{x+dx:.1f}" y="{y+dy+5:.1f}" font-size="13" text-anchor="middle" fill="white">{i}</text>')
    for p in places['points']:
        name = p['name']
        if name not in MARKERS:
            continue
        x, y = xy(p['coordinate'])
        dx, dy = MARKERS[name]
        if name in ('沙中村','龙口村委会'):
            svg.append(f'<path d="M{x:.1f} {y:.1f}l{dx} {dy+7}" stroke="#4c6252" stroke-width="1.2" fill="none"/>')
        color = '#8b4132' if len(p['group_samples']) > 1 else '#233831'
        svg.append(f'<circle data-place="{escape(name)}" cx="{x:.1f}" cy="{y:.1f}" r="4" '
                   f'fill="{color}" stroke="#fff" stroke-width="1.2"/>')
        label(x+dx, y+dy, name, 'middle' if name in ('沙中村','龙口村委会') else 'end' if dx < 0 else 'start', 16)
    x, y = xy(DAM)
    svg.append(f'<path d="M{x:.1f} {y:.1f}l-16 -17" stroke="#1c617b" fill="none"/>'
               f'<rect data-dam="wulong" x="{x-5:.1f}" y="{y-5:.1f}" width="10" height="10" '
               f'fill="#1c617b" stroke="white" stroke-width="1.5"/>')
    label(x-19,y-17,'乌龙坝坝址','end',16)
    x, y = xy(MAOCAOPING)
    svg.append(f'<rect data-dam="maocaoping" x="{x-5:.1f}" y="{y-5:.1f}" width="10" height="10" '
               f'fill="#1c617b" stroke="white" stroke-width="1.5"/>')
    label(x+11,y-7,'茅草坪坝址','start',16)
    (x, south), (east, y) = map(xy, RENCHIHU)
    svg.append(f'<rect data-dam="renchihu" x="{x:.1f}" y="{y:.1f}" width="{east-x:.1f}" '
               f'height="{south-y:.1f}" fill="none" stroke="#1c617b" stroke-width="2" stroke-dasharray="4 3"/>')
    label(east+5,south+10,'人池湖坝址范围','start',16)
    label(26,32,'哪些地方的雨水可能汇进哪条沟','start',23)
    svg.append('<path d="M625 85V54l-7 13m7-13 7 13 M26 495v7h100v-7" fill="none" stroke="#253e38" stroke-width="2"/>')
    label(625,45,'北')
    label(76,488,'5 千米',size=16)
    label(26,543,'浅绿为其余汇水地形 · 彩色为 12 处候选沟口的上游分区','start',17)
    label(26,564,'砖红地名点附近有不同汇水去向     © OpenStreetMap contributors · ODbL','start',14)
    svg.append('</g></svg>')
    (ATLAS/'img/river-zones.svg').write_text('\n'.join(svg)+'\n',encoding='utf8',newline='\n')


def place_rows():
    for group in range(13):
        steady = [p for p in places['points'] if list(p['group_samples']) == [str(group)]]
        names = '、'.join(escape(p['name']) for p in steady)
        if group == 0:
            title = '其余汇水区'
        else:
            title = f'<a href="#tributary-{group}">{group} 号</a>'
        area = places['group_areas_km2'][group]
        yield f'<li data-zone-summary="{group}"><b>{title}</b>　{area:.1f} km²<br><small>{names or "快照中未找到可稳定对应的地名点"}</small></li>'



if __name__ == '__main__':
    draw(False)
    draw(True)
    draw_zones()
    page = ATLAS / '沙中村旁的河.html'
    text = page.read_text(encoding='utf-8')
    rows = []
    for i,t in enumerate(branches,1):
        lon,lat = t['confluence']['point']
        area, direction = t['extended_branch_km2'],t['direction_400m_upstream']
        region = ('上游山地' if i<4 else '河底水库附近' if i==4 else '沙中附近' if i<8 else '龙口附近' if i<12 else '集镇东面')
        rows.append(f'<li id="tributary-{i}"><b>{region} · {direction}来水</b>　约 {area:.1f} km²<br><small>{lon:.5f}°E，{lat:.5f}°N</small></li>')
    head,body = text.split('<!-- tributaries -->')
    _,tail = body.split('<!-- /tributaries -->')
    text = head+'<!-- tributaries -->\n'+'\n'.join(rows)+'\n<!-- /tributaries -->'+tail
    head, body = text.split('<!-- place-groups -->')
    _, tail = body.split('<!-- /place-groups -->')
    page.write_text(head+'<!-- place-groups -->\n'+'\n'.join(place_rows())+'\n<!-- /place-groups -->'+tail,
                    encoding='utf8', newline='\n')
