"""py -3 _tools/atlas/shazhong.py after build_data.py. Requires numpy."""
from pathlib import Path
import json, math, re
import numpy as np

root = Path(__file__).resolve().parents[2]
site = root / "人类阅读"
geo = Path("C:/tmp/geo")
meta = json.loads((geo/"dem_meta.json").read_text())
dem = np.load(geo/"dem.npy")
assert dem.shape == (2301,2167)

def pixel(lon,lat):
    return np.array([1+lon/180,1-math.asinh(math.tan(math.radians(lat)))/math.pi])*2**21

# Recover the pixel-centre origin of the z14 crop.
origin = np.floor(pixel(meta["lon0"],meta["lat1"]))+.5
start = np.array([274,89])
step = 9
nx,ny = 169,91
x,y = start-step//2
blocks = dem[y:y+ny*step,x:x+nx*step].reshape(ny,step,nx,step)
grid = np.rint(np.median(blocks,axis=(1,3))).astype(int)
assert 1400 < grid.min() < grid.max() < 3000
scale = 40075016.69*math.cos(math.radians(25.71))/2**22*step
doc = (site/"地图底图与坐标·2026.md").read_text(encoding="utf8")
points = []
for name in ["沙中村","龙口村委会","宾居镇人民政府"]:
    row = next(s for s in doc.splitlines() if re.match(r"^\| \d+ \| "+name+r" \|",s))
    lon,lat = map(float,row.split("|")[6].split(","))
    u,v = (pixel(lon,lat)-origin-start)/step
    assert 0<u<nx-1 and 0<v<ny-1
    points.append([round(u,3),round(v,3),name.replace("人民","")])
    print(name,lon,lat,u,v,"nearest cell",grid[round(v),round(u)])
print("metres per cell",scale,"excluded by median (<1200m)",(blocks<1200).sum())
data = dict(z=grid.tolist(),places=points,metres=round(scale,4))
data["anchor"] = [100.457622,25.710283]
assert np.allclose((pixel(*data["anchor"])-origin-start)/step,points[0][:2],atol=.001)
(root/"02-自然/地形水系/沙中村_地形网格.json").write_text(json.dumps(data,ensure_ascii=False,separators=(",",":")),encoding="utf8")
# Render both pages using exactly the same path as a clean repository checkout.
import runpy
runpy.run_path(str(Path(__file__).with_name("hills.py")))
