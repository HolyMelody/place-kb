"""Draw two north-up SVGs and the matching numbered tributary list from river_terrain.py."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ATLAS = ROOT / '人类阅读/图集'
data = json.loads((ROOT / '02-自然/地形水系/宾居河_汇水复核.json').read_text(encoding='utf-8'))
osm, model = data['osm'], data['model']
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


if __name__ == '__main__':
    draw(False)
    draw(True)
    page = ATLAS / '沙中村旁的河.html'
    text = page.read_text(encoding='utf-8')
    rows = []
    for i,t in enumerate(branches,1):
        lon,lat = t['confluence']['point']
        area, direction = t['catchment_km2'],t['direction_400m_upstream']
        region = ('上游山地' if i<4 else '河底水库附近' if i==4 else '沙中附近' if i<8 else '龙口附近' if i<12 else '集镇东面')
        rows.append(f'<li><b>{region} · {direction}来水</b>　约 {area:.1f} km²<br><small>{lon:.5f}°E，{lat:.5f}°N</small></li>')
    head,body = text.split('<!-- tributaries -->')
    _,tail = body.split('<!-- /tributaries -->')
    page.write_text(head+'<!-- tributaries -->\n'+'\n'.join(rows)+'\n<!-- /tributaries -->'+tail, encoding='utf-8',newline='\n')
