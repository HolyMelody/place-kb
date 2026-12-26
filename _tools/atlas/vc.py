import json, numpy as np
M=json.load(open("dem_meta.json",encoding="utf-8")); R=np.load("rasters.npz"); DEM=R["dem"].astype(float)
C=json.load(open("climate.json",encoding="utf-8")); PL=json.load(open("precip_lapse.json",encoding="utf-8"))
D=json.load(open("climate_daily.json",encoding="utf-8"))["daily"]
tmin=np.array(D["temperature_2m_min"],float)+C["lapse_correction"]
tmax=np.array(D["temperature_2m_max"],float)+C["lapse_correction"]
tmean=np.array(D["temperature_2m_mean"],float)+C["lapse_correction"]
pr=np.array(D["precipitation_sum"],float); mo=np.array([int(s[5:7]) for s in D["time"]])
lon0,lon1,lat0,lat1=M["lon0"],M["lon1"],M["lat0"],M["lat1"]
ny,nx=DEM.shape
def elev(lon,lat):
    x=(lon-lon0)/(lon1-lon0)*(nx-1); y=(lat1-lat)/(lat1-lat0)*(ny-1)
    xi,yi=int(round(x)),int(round(y))
    if 0<=yi<ny and 0<=xi<nx: return float(DEM[yi,xi])
    return None
pts=json.load(open(r"D:\Place\人类阅读\_map\points.json",encoding="utf-8"))["points"]
rows=[]
for p in pts:
    if p["group"] not in ("village","town"): continue
    z=elev(p["lon"],p["lat"])
    if z is None: print("OUT",p["name"]); continue
    dz=z-1535.0
    T=C["tmean_all"]-0.0065*dz
    P=PL["valley_pr_1535"]+0.1010*dz
    tn=tmin-0.0065*dz; tx=tmax-0.0065*dz; tm=tmean-0.0065*dz
    f2=(tn<=2).sum()/30; f0=(tn<=0).sum()/30; h30=(tx>=30).sum()/30; g10=(tm>=10).sum()/30
    tmon=[tm[mo==m].mean() for m in range(1,13)]
    rows.append(dict(id=p["id"],name=p["short"] or p["name"],z=round(z),T=round(T,1),P=round(P),f2=round(f2,1),f0=round(f0,1),h30=round(h30,1),g10=round(g10),twarm=round(max(tmon),1),tcold=round(min(tmon),1)))
for r in sorted(rows,key=lambda r:r["z"]): print(r)
json.dump(rows,open("village_climate.json","w",encoding="utf-8"),ensure_ascii=False,indent=1)
