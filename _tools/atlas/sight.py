"""Rebuild western views with py -3 _tools/atlas/sight.py. --extract refreshes DEM crop."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SRC = ROOT/'02-自然/地形水系'
TILE = SRC/'沙中村_西向高程.npz'
REPORT = SRC/'沙中村_西向视线.json'
FULL_HASH = 'd73838b53fb703673b7ded64a5d23c107a19a502b36f027e43eb4046ebd6fe80'
LON,LAT = json.loads((SRC/'沙中村_地形网格.json').read_text(encoding='utf8'))['anchor']
N = 2**22
RAD = math.radians(LAT)
E2 = .00669437999014
W = 1-E2*math.sin(RAD)**2
METRES = 2*math.pi*6378137*math.cos(RAD)/N/math.sqrt(W)*np.array([1,(1-E2)/W])
OFFSET = np.array([25,95])
EYE = 1.6

def pixel(lon,lat):
    return N/2*np.array([lon/180+1,1-math.asinh(math.tan(math.radians(lat)))/math.pi])

BASE = np.floor(pixel(100.386,25.750))+.5+OFFSET
VILLAGE = pixel(LON,LAT)-BASE

def extract():
    source = Path('C:/tmp/geo/dem.npy')
    assert hashlib.sha256(source.read_bytes()).hexdigest()==FULL_HASH
    crop = np.load(source)[95:940,25:850]
    assert np.all(crop>1200)
    np.savez_compressed(TILE,z=crop)

def height(q):
    x,y = q
    i,j = np.floor(q).astype(int)
    if np.any((i<0)|(j<0)|(i>=Z.shape[1]-1)|(j>=Z.shape[0]-1)):
        raise ValueError('ray leaves the retained DEM')
    a,b = x-i,y-j
    return (1-b)*((1-a)*Z[j,i]+a*Z[j,i+1])+b*((1-a)*Z[j+1,i]+a*Z[j+1,i+1])

def ray(p,t,detail=False):
    dx,dy = (t-p)*METRES
    length = math.hypot(dx,dy)
    eye,goal = height(p)+EYE,height(t)
    # Include pixel crossings where bilinear slope changes, plus a 1 m sample grid.
    cuts = [(np.arange(math.ceil(min(a,b)),max(a,b))-a)*length/(b-a)
            for a,b in zip(p,t) if a!=b]
    d = np.unique(np.concatenate([np.arange(1,length),[length-100],*cuts]))
    d = d[(d>0)&(d<length)]
    z = height(p[:,None]+(t-p)[:,None]*(d/length))
    mid = (d>=100)&(d<=length-100)
    gap = z-eye-(goal-eye)*d/length
    angles = np.degrees(np.arctan2(z-eye,d))
    high = np.argmax(np.where(mid,angles,-np.inf))
    top = np.argmax(np.where(mid,gap,-np.inf))
    beta = math.degrees(math.atan2(goal-eye,length))
    info = dict(length=round(length,1),bearing=round(math.degrees(math.atan2(dx,-dy))%360,2),
                eye=round(eye,2),goal=round(goal,2),angle=round(beta,3),
                foreground=round(angles[high],3),at=round(d[high],1),
                excess=round(angles[high]-beta,3),gap=round(gap[top],2),
                gapAt=round(d[top],1),endGap=round(gap[d>length-100].max(),2))
    if detail:
        # Preserve exact maxima on the display profile as well as a regular grid.
        positions = np.unique(np.r_[np.arange(0,length,8),d[high],d[top],length])
        zz = height(p[:,None]+(t-p)[:,None]*(positions/length))
        info['profile'] = np.round(np.column_stack((positions,zz)),2).tolist()
    return info

def scan():
    # Separate distance bands for the same azimuth. No unmeasured sectors filled in.
    d = np.arange(100,6801,5)
    result = []
    for deg in np.arange(240,300.01,.1):
        step = np.array([math.sin(math.radians(deg)),-math.cos(math.radians(deg))])/METRES
        alt = height(VILLAGE[:,None]+step[:,None]*d)
        alpha = np.degrees(np.arctan2(alt-height(VILLAGE)-EYE,d))
        bands = []
        for start,end in [(100,2500),(2500,4500),(4500,6801)]:
            j = np.argmax(np.where((d>=start)&(d<end),alpha,-np.inf))
            bands.append([round(alpha[j],3),int(d[j])])
        result.append(bands)
    return result

def build():
    peaks = json.loads((SRC/'沙中村_山名.json').read_text(encoding='utf8'))
    result = dict(ground=round(height(VILLAGE),2),sky=scan(),peaks=[])
    for node in (10831375766,10831375768):
        peak = next(r for r in peaks if r['id']==node)
        t = pixel(peak['lon'],peak['lat'])-BASE
        center = ray(VILLAGE,t,True)
        scenarios = [center]
        for az in range(0,360,45):
            delta=50*np.array([math.sin(math.radians(az)),-math.cos(math.radians(az))])
            scenarios.append(ray(VILLAGE+delta/METRES,t,True))
        counts = []
        for x in range(-50,51,5):
            for y in range(-50,51,5):
                if x*x+y*y<=2500:
                    r=ray(VILLAGE+np.array([x,y])/METRES,t)
                    counts.append(r['gap']>0)
        peak.update(views=scenarios,blocked=sum(bool(k) for k in counts),total=len(counts))
        print(peak['name'],peak['blocked'],{k:v for k,v in center.items() if k!='profile'})
        result['peaks'].append(peak)
    return result

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--extract',action='store_true')
    if parser.parse_args().extract:
        extract()
    with np.load(TILE) as source:
        Z=source['z'].astype(float)
    assert Z.shape==(845,825) and Z.min()>1200 and Z.max()<3107
    result=build()
    for peak,expected,gap in zip(result['peaks'],[317,282],[175.63,10.03]):
        assert peak['total']==317 and peak['blocked']==expected
        assert abs(peak['views'][0]['gap']-gap)<.03
    REPORT.write_bytes(json.dumps(result,ensure_ascii=False,separators=(',',':')).encode('utf8'))
    template=HERE/'sight.html'
    if template.exists():
        text=template.read_text(encoding='utf8')
        assert text.count('__SIGHT__')==1
        (ROOT/'人类阅读/图集/沙中看山.html').write_bytes(text.replace('__SIGHT__',REPORT.read_text(encoding='utf8')).encode('utf8'))
