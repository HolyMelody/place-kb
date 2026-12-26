"""Build both offline pages from the versioned grid. Python 3 standard library."""
import json, math
from pathlib import Path

here = Path(__file__).resolve().parent
root = here.parents[1]
src = root / '02-自然/地形水系'
out = root / '人类阅读/图集'
grid = json.loads((src/'沙中村_地形网格.json').read_text(encoding='utf8'))
peaks = json.loads((src/'沙中村_山名.json').read_text(encoding='utf8'))
lon, lat = grid['anchor']
x, y, _ = grid['places'][0]
z = grid['z']

def sample(angle, distance):
    theta = math.radians(angle)
    u = x + distance*math.sin(theta)/grid['metres']
    v = y - distance*math.cos(theta)/grid['metres']
    i,j = math.floor(u), math.floor(v)
    assert 0 <= i < len(z[0])-1 and 0 <= j < len(z)-1
    a,b = u-i,v-j
    return round(sum(w*((1-a)*z[k][i]+a*z[k][i+1]) for k,w in [(j,1-b),(j+1,b)]))

profiles = {name:[sample(i*45,d) for d in range(0,3001,50)]
            for i,name in enumerate('北 东北 东 东南 南 西南 西 西北'.split())}
assert profiles['东南'][::20] == [1666,1660,1624,1707]
assert profiles['西'][::20] == [1666,1765,1965,2154]
for p in peaks:
    dx = (p['lon']-lon)*111.32*math.cos(math.radians(lat))
    dy = (p['lat']-lat)*110.77
    p.update(x=round(dx,3),y=round(dy,3),km=round(math.hypot(dx,dy),1),
             bearing=round(math.degrees(math.atan2(dx,dy)))%360)
    assert p['km'] <= 8
peaks.sort(key=lambda p:p['km'])
assert len(peaks)==7 and len({p['id'] for p in peaks})==7
for template,page,payload in [('shazhong','沙中村',grid),('hills','沙中周围的山',dict(peaks=peaks,profiles=profiles))]:
    html=(here/(template+'.html')).read_text(encoding='utf8')
    assert html.count('__DATA__')==1
    text=html.replace('__DATA__',json.dumps(payload,ensure_ascii=False,separators=(',',':')))
    (out/(page+'.html')).write_bytes(text.replace('\r\n','\n').encode('utf8'))
    print(page,len(text))
