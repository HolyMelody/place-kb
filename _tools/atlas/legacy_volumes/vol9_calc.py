# -*- coding: utf-8 -*-
"""第九册计算件 v2：只读 vol3 缓存；新增流路距离、汇流次序、内涝连通片、村庄评分、月水账"""
import json, os, math
import numpy as np
from scipy.ndimage import distance_transform_edt, label
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import dijkstra

V = r"C:\tmp\geo\vol3"
OUT = os.path.join("C:\\tmp\\geo", "vol9")
os.makedirs(OUT, exist_ok=True)
M = json.load(open(os.path.join(V, "risk30_meta.json"), encoding="utf-8"))
S = json.load(open(os.path.join(V, "stats30.json"), encoding="utf-8"))
D = np.load(os.path.join(V, "watershed30.npz"))
dem = D["dem"].astype(float); acc = D["acc_area"].astype(float)
stream = D["stream"].astype(bool); basin = D["basin"].astype(bool)
slope = D["slope"].astype(float); stem = D["stem"]
risk = np.load(os.path.join(V, "water_risk30.npy"))
NY, NX = dem.shape
SX, SY = M["sx_m"], M["sy_m"]; LON0, LAT0, LAT1 = M["lon0"], M["lat0"], M["lat1"]
MLON = 111320 * math.cos(math.radians(25.7)); MLAT = 110574
CELL = SX * SY / 1e6
OUTLET = (S["outlet"]["lon"], S["outlet"]["lat"])

def ij(lon, lat):
    return (max(0, min(NY - 1, int((LAT1 - lat) / (SY / MLAT)))),
            max(0, min(NX - 1, int((lon - LON0) / (SX / MLON)))))

def lonlat(i, j):
    return (LON0 + (j + 0.5) * SX / MLON, LAT1 - (i + 0.5) * SY / MLAT)

# ---------- 1. 河网图上的“到出口流程长度” ----------
si, sj = np.where(stream)
idx = -np.ones(dem.shape, np.int32)
idx[si, sj] = np.arange(si.size)
rows, cols, wts = [], [], []
for dy in (-1, 0, 1):
    for dx in (-1, 0, 1):
        if dy == 0 and dx == 0:
            continue
        i2, j2 = si + dy, sj + dx
        ok = (i2 >= 0) & (i2 < NY) & (j2 >= 0) & (j2 < NX)
        i2, j2 = i2[ok], j2[ok]
        tgt = idx[i2, j2]
        m = tgt >= 0
        rows.append(idx[si[ok][m], sj[ok][m]]); cols.append(tgt[m])
        wts.append(np.full(m.sum(), math.hypot(dy * SY, dx * SX) / 1000.0))
rows = np.concatenate(rows); cols = np.concatenate(cols); wts = np.concatenate(wts)
G = coo_matrix((wts, (rows, cols)), shape=(si.size, si.size)).tocsr()
oi, oj = ij(*OUTLET)
# 出口格：离 outlet 最近的河网格
d2o = (si - oi) ** 2 + (sj - oj) ** 2
src = int(np.argmin(d2o))
print(f"outlet cell {lonlat(si[src], sj[src])} z={dem[si[src], sj[src]]:.0f} 网格出口距离 {math.sqrt(d2o[src])*SX/1000:.2f} km")
dist_out = dijkstra(G, indices=src, directed=False)
print(f"河网 {si.size} 格，连通到出口 {np.isfinite(dist_out).sum()} 格，最远 {np.nanmax(dist_out[np.isfinite(dist_out)]):.2f} km")

# ---------- 2. 子流域按汇入次序 ----------
subs = S["subbasins"]
for s_ in subs:
    k = int(np.argmin((si - ij(s_["out_lon"], s_["out_lat"])[0]) ** 2 + (sj - ij(s_["out_lon"], s_["out_lat"])[1]) ** 2))
    s_["flow_to_outlet_km"] = round(float(dist_out[k]), 2) if np.isfinite(dist_out[k]) else None
    s_["mouth_elev"] = round(float(dem[si[k], sj[k]]), 0)
    s_["slope_pct"] = (round((s_["mouth_elev"] - 1475) / (s_["flow_to_outlet_km"] * 10), 2)
                       if s_["flow_to_outlet_km"] else None)
by_area = sorted(subs, key=lambda s_: -s_["area_km2"])
print("\n面积前十的子流域（出口/流程长度/落差比降）：")
for s_ in by_area[:10]:
    print(f"  #{s_['id']:2d} 面积{s_['area_km2']:6.2f} 坡{s_['mean_slope']:4.1f}° 出口{s_['out_lon']},{s_['out_lat']} "
          f"z{s_['mouth_elev']:.0f} 流程{s_['flow_to_outlet_km']}km 比降{s_['slope_pct']}‰")
by_ord = sorted([s_ for s_ in subs if s_["flow_to_outlet_km"] is not None], key=lambda s_: s_["flow_to_outlet_km"])
print("\n最先汇入出口的八个子流域：")
for s_ in by_ord[:8]:
    print(f"  #{s_['id']:2d} 流程{s_['flow_to_outlet_km']:5.2f}km 面积{s_['area_km2']:6.2f} z{s_['mouth_elev']:.0f} 出口{s_['out_lon']},{s_['out_lat']}")

# ---------- 3. 村庄读数与评分 ----------
VIL = [("宾居社区", 100.518292, 25.693932), ("清河社区", 100.546138, 25.696403),
       ("杨官村委会", 100.510923, 25.699385), ("石马村委会", 100.531408, 25.709198),
       ("龙泉村委会", 100.543334, 25.713899), ("龙口村委会", 100.477173, 25.709282),
       ("毗村（完小）", 100.471748, 25.702726), ("乌龙坝村委会", 100.440081, 25.644993),
       ("沙中村", 100.457622, 25.710283), ("干海子", 100.492559, 25.67644)]
d_stream = distance_transform_edt(~stream, sampling=(SY, SX)) / 1000.0
stem_mask = np.zeros(dem.shape, bool); stem_mask.flat[stem] = True
d_stem = distance_transform_edt(~stem_mask, sampling=(SY, SX)) / 1000.0
rows = []
for nm, lon, lat in VIL:
    i, j = ij(lon, lat)
    rad = int(400 / SX)
    i0, i1 = max(0, i - rad), min(NY, i + rad + 1); j0, j1 = max(0, j - rad), min(NX, j + rad + 1)
    a5 = acc[i0:i1, j0:j1]
    rows.append(dict(name=nm, lon=round(lon, 4), lat=round(lat, 4),
                     elev=round(float(dem[i, j]), 0), slope=round(float(np.median(slope[i0:i1, j0:j1])), 1),
                     d_stream_km=round(float(d_stream[i, j]), 2), d_stem_km=round(float(d_stem[i, j]), 2),
                     acc_400m_km2=round(float(a5.max()), 2), risk_here=int(risk[i, j]),
                     risk_400m=int(risk[i0:i1, j0:j1].max()),
                     low_share_400m_pct=round(float((risk[i0:i1, j0:j1] >= 2).mean() * 100), 1),
                     in_basin=bool(basin[i, j])))
for r in rows:
    # 评分：上游汇流 A/B/C、距河 1/2/3、高程 1/2/3
    a = r["acc_400m_km2"]
    r["s_acc"] = 1 if a >= 100 else (2 if a >= 10 else 3)
    dd = r["d_stream_km"]
    r["s_dist"] = 1 if dd < 0.2 else (2 if dd < 0.5 else 3)
    z = r["elev"]
    r["s_elev"] = 1 if z < 1560 else (2 if z < 1700 else 3)
    r["score"] = r["s_acc"] + r["s_dist"] + r["s_elev"]
    r["rank"] = "先淹" if r["score"] <= 4 else ("次之" if r["score"] <= 6 else "安全")
for r in sorted(rows, key=lambda r: r["score"]):
    print(f"{r['name']:10s} 分{r['score']}(汇{r['s_acc']}/距{r['s_dist']}/高{r['s_elev']}) {r['rank']} "
          f"z={r['elev']:5.0f} 距河{r['d_stream_km']:4.2f} 上游{r['acc_400m_km2']:7.2f} 低洼占比{r['low_share_400m_pct']:5.1f}%")

# 子流域出口最近村
for s_ in subs:
    nv = min(rows, key=lambda r: math.hypot((r["lon"] - s_["out_lon"]) * MLON / 1000,
                                            (r["lat"] - s_["out_lat"]) * MLAT / 1000))
    s_["near_village"] = nv["name"]
    s_["near_km"] = round(math.hypot((nv["lon"] - s_["out_lon"]) * MLON / 1000,
                                     (nv["lat"] - s_["out_lat"]) * MLAT / 1000), 2)

# ---------- 4. 内涝/低洼连通片 ----------
m2 = (risk >= 2) & basin
labi, n = label(m2)
sizes = np.bincount(labi.ravel()); sizes[0] = 0
patches = []
for pid in np.argsort(-sizes)[:40]:
    ar = sizes[pid] * CELL
    if ar < 0.1:
        continue
    ii, jj = np.where(labi == pid)
    lon, lat = lonlat(ii.mean(), jj.mean())
    nv = min(rows, key=lambda r: math.hypot((r["lon"] - lon) * MLON / 1000, (r["lat"] - lat) * MLAT / 1000))
    patches.append(dict(area_km2=round(ar, 2), lon=round(lon, 4), lat=round(lat, 4),
                        z_mean=round(float(dem[ii, jj].mean()), 0), z_min=round(float(dem[ii, jj].min()), 0),
                        slope_mean=round(float(slope[ii, jj].mean()), 1),
                        d_stream_km=round(float(d_stream[ii, jj].mean()), 2),
                        near_village=nv["name"],
                        near_km=round(math.hypot((nv["lon"] - lon) * MLON / 1000, (nv["lat"] - lat) * MLAT / 1000), 2)))
patches.sort(key=lambda p: -p["area_km2"])
print(f"\n低洼片(risk≥2, ≥0.1km²)：{len(patches)} 片，合计 {sum(p['area_km2'] for p in patches):.2f} km²")
for p in patches[:10]:
    print(f"  {p['area_km2']:6.2f}km² z{p['z_mean']:.0f}(min{p['z_min']:.0f}) 坡{p['slope_mean']:4.1f}° "
          f"距河{p['d_stream_km']:4.2f} 近{p['near_village']}({p['near_km']}km) @{p['lon']},{p['lat']}")

# ---------- 5. 分级面积：流域口径 vs 图幅口径 ----------
lv_b = {int(k): round(int(((risk == int(k)) & basin).sum()) * CELL, 2) for k in (0, 1, 2, 3)}
lv_g = {int(k): round(int((risk == int(k)).sum()) * CELL, 2) for k in (0, 1, 2, 3)}
tb = sum(lv_b.values()); tg = sum(lv_g.values())
print(f"\n流域口径 {lv_b} 合计{tb:.2f}；≥2 级 {lv_b[2]+lv_b[3]:.2f} = {(lv_b[2]+lv_b[3])/tb*100:.1f}%")
print(f"图幅口径 {lv_g} 合计{tg:.2f}；≥2 级 {lv_g[2]+lv_g[3]:.2f} = {(lv_g[2]+lv_g[3])/tg*100:.1f}%")

# ---------- 6. 坝区低洼与最低点 ----------
dam = basin & (dem < 1700) & (slope < 5)
low = basin & (dem < 1520)
ii = np.unravel_index(np.argmin(np.where(basin, dem, 1e9)), dem.shape)
print(f"\n坝区(高程<1700 & 坡<5°) {dam.sum()*CELL:.2f} km²；<1520 m {low.sum()*CELL:.2f} km²")
print(f"流域最低点 {lonlat(*ii)} z={dem[ii]:.0f}（出口附近）")
for zc in (1480, 1500, 1520, 1550, 1600, 1700):
    print(f"  高程<{zc} m 在坝区内的面积 {(basin & (dem < zc) & (slope < 5)).sum()*CELL:6.2f} km²")

# ---------- 7. 月水账 ----------
C = json.load(open(r"C:\tmp\geo\climate.json", encoding="utf-8"))
mo = C["monthly"]
print("\n月值字段:", list(mo["7"].keys()))
mon = []
for k in map(str, range(1, 13)):
    d = mo[k]
    mon.append(dict(m=int(k), pr=round(d.get("pr", d.get("pr_mean", 0)), 1),
                    et0=round(d.get("et0", 0), 1),
                    rdays=round(d.get("pr_days", d.get("rdays", d.get("wet_days", 0))), 1),
                    tmax=round(d.get("tmax", 0), 1)))
cum = 0
for m_ in mon:
    bal = m_["pr"] - m_["et0"]; cum += bal
    print(f"  {m_['m']:2d}月 P{m_['pr']:5.1f} ET0{m_['et0']:5.1f} 差{bal:+6.1f} 累计{cum:+7.1f} 详情{mo[str(m_['m'])]}")
print("年 P", round(sum(m_["pr"] for m_ in mon), 1), "ET0", round(sum(m_["et0"] for m_ in mon), 1))

# ---------- 8. 暴雨产流（84.8 mm，流域面积） ----------
A = S["basin_area_km2"]
print("\n84.8mm 落在 435.58 km² 上 = %.0f 万 m³；R=0.3/0.5/0.7 -> %.0f / %.0f / %.0f 万 m³"
      % (A * 1e6 * 0.0848 / 1e4, A * 1e6 * 0.0848 * 0.3 / 1e4, A * 1e6 * 0.0848 * 0.5 / 1e4, A * 1e6 * 0.0848 * 0.7 / 1e4))

facts = dict(meta=M, stats=dict(
    basin_km2=S["basin_area_km2"], basin_touch_edge=S["basin_touch_edge"], outlet=S["outlet"],
    hyps=S["hyps"], strahler_max=S["strahler_max"], stream_threshold_km2=S["stream_threshold_km2"],
    stream_cells=int(stream.sum()), dam_area_km2=S["dam_area_km2"], dam_share_pct=S["dam_share_pct"],
    band_area_km2=S["band_area_km2"], osm_agreement=S["osm_agreement"],
    stem=dict(len_km=S["stem"]["len_km"], drop_m=S["stem"]["drop_m"], elev_max=S["stem"]["elev_max"],
              elev_min=S["stem"]["elev_min"], dam_len_km=S["stem"]["dam_len_km"],
              dam_drop_m=S["stem"]["dam_drop_m"], dam_slope_pct=S["stem"]["dam_slope_pct"],
              mountain_slope_pct=S["stem"]["mountain_slope_pct"]),
    depressions=S["depressions"]),
    network=dict(cells=int(si.size), reachable=int(np.isfinite(dist_out).sum()),
                 max_flow_km=round(float(np.nanmax(dist_out[np.isfinite(dist_out)])), 2)),
    subbasins=subs, villages=rows, patches=patches,
    risk_basin=lv_b, risk_grid=lv_g, risk_basin_ge2_km2=round(lv_b[2] + lv_b[3], 2),
    risk_basin_ge2_pct=round((lv_b[2] + lv_b[3]) / tb * 100, 1),
    risk_grid_ge2_km2=round(lv_g[2] + lv_g[3], 2),
    risk_grid_ge2_pct=round((lv_g[2] + lv_g[3]) / tg * 100, 1),
    dam_flat_km2=round(float(dam.sum()) * CELL, 2), below1520_km2=round(float(low.sum()) * CELL, 2),
    lowest_point=dict(lon=round(lonlat(*ii)[0], 4), lat=round(lonlat(*ii)[1], 4), z=round(float(dem[ii]), 0)),
    monthly=mon,
    runoff_wan_m3={f"R{k}": round(A * 1e6 * 0.0848 * k / 1e4) for k in (0.3, 0.5, 0.7)})
json.dump(facts, open(os.path.join(OUT, "facts9.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("\nsaved facts9.json")
