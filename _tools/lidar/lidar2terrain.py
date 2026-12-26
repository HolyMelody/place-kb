#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
lidar2terrain.py —— 点云（LAS/LAZ/COPC）→ DTM / DSM / CHM / 坡度 / 剖面 / 质量报告
只依赖 laspy + numpy + scipy（+ matplotlib 出图），不需要 PDAL / GDAL / QGIS。

用法：
  python lidar2terrain.py 输入.laz --out out --res auto
  python lidar2terrain.py 输入.laz --out out --res 1.0 --profile 100,200,900,700

产出（--out 目录下）：
  dtm.asc / dsm.asc / chm.asc    ESRI ASCII 栅格，GDAL / QGIS / CloudCompare 都能直接开
  slope.png / dtm_chm.png        预览图
  profile.csv / profile.png      地形剖面（若给了 --profile）
  report.json                    全部参数、数字、告警

设计原则：任何"看起来正常但数错"的地方都要报警而不是猜。
  - 坐标系单位不是米（英尺/度）→ 报警并换算或中止
  - 垂直基准与水平基准不是同一套（复合坐标系）→ 报警并写进报告
  - 无分类码或地面点比例异常 → 报警，可用 --ground pmf 走简化版形态学滤波
  - 空洞超过阈值 → 不补齐，留空值并在报告里计数
"""
from __future__ import annotations
import argparse, json, math, os, sys, time
import numpy as np

T0 = time.time()
WARN: list[str] = []
STEP: dict[str, float] = {}


def tick(k, t0):
    STEP[k] = round(time.time() - t0, 2)
    return time.time()


# ---------------------------------------------------------------- 坐标系
def read_crs(las) -> tuple[str, float, str]:
    """返回 (wkt, 单位换算到米的系数, 垂直基准说明)。单位系数只处理常见情形，其余中止。"""
    import re
    wkt = ""
    for v in las.header.vlrs:
        if type(v).__name__ == "WktCoordinateSystemVlr":
            wkt = v.string
            break
    factor, vdatum = 1.0, "未知（未见复合坐标系定义）"
    if not wkt:
        WARN.append("文件没有 WKT 坐标系（VLR 为空）：无法确认水平/垂直基准与单位，后续按米处理，务必人工核对。")
        return wkt, factor, vdatum

    def g(pat, s, d=""):
        m = re.search(pat, s)
        return m.group(1) if m else d

    def last(pat, s, d=""):
        all_ = re.findall(pat, s)
        return all_[-1] if all_ else d

    head, tail = (wkt.split("VERT_CS[", 1)[0], "VERT_CS[" + wkt.split("VERT_CS[", 1)[1]) if "VERT_CS[" in wkt else (wkt, "")
    h_datum = g(r'DATUM\["([^"]+)"', head, "未知基准")
    h_unit = last(r'UNIT\["([^"]+)"', head, "未知单位")
    h_epsg = last(r'AUTHORITY\["EPSG","(\d+)"\]', head, "")
    h_proj = g(r'PROJCS\["([^"]+)"', head, "未命名投影")
    h_label = "水平：" + h_datum + "／" + h_proj
    if h_epsg:
        h_label += "（EPSG:" + h_epsg + "）"
    h_label += "，单位 " + h_unit
    parts = [h_label]

    if tail:
        v_name = g(r'VERT_CS\["([^"]+)"', tail, "垂直坐标系未命名")
        v_datum = g(r'VERT_DATUM\["([^"]+)"', tail, "")
        v_unit = last(r'UNIT\["([^"]+)"', tail, "")
        v_epsg = last(r'AUTHORITY\["EPSG","(\d+)"\]', tail, "")
        parts.append(f"垂直：{v_name}" + (f"（{v_datum}" + (f"，EPSG:{v_epsg}" if v_epsg else "") + "）" if v_datum or v_epsg else "") + (f"，单位 {v_unit}" if v_unit else ""))
        vdatum = "｜".join(parts)
        WARN.append("复合坐标系（水平+垂直分开定义）：高程基准与平面基准不是一套，报告里单独列出，换算/接边前必须核对。")
    else:
        vdatum = "｜".join(parts) + "｜垂直基准：WKT 未声明"

    if 'UNIT["US survey foot"' in wkt or "ftUS" in wkt:
        factor = 0.30480060960121924
        WARN.append("坐标系单位是美制测量英尺（ftUS）：已乘 0.3048006096 换算为米，栅格与面积按米输出。")
    elif 'UNIT["foot"' in wkt or 'UNIT["Foot"' in wkt:
        factor = 0.3048
        WARN.append("坐标系单位是英尺：已乘 0.3048 换算为米。")
    elif "GEOGCS" in wkt and "PROJCS" not in wkt:
        WARN.append("只有地理坐标系（经纬度）：不能直接栅格化算坡度/面积，请先投影到米制投影带（如 EPSG:32647 / 4547）。")
        raise SystemExit("中止：地理坐标系不做平面计算，先重投影。")
    return wkt, factor, vdatum


# ---------------------------------------------------------------- 地面点
def pmf_ground(X, Y, Z, res, n_iter=6, init_win=1.0) -> np.ndarray:
    """简化版渐进形态学滤波（PMF）：网格最小值面 + 逐级开运算 + 高差阈值。
    比 PDAL 的 SMRF / CSF 弱，但对缓坡林区够用；陡崖与建筑旁易多分，报告里标为近似。"""
    from scipy import ndimage
    x0, y0 = X.min(), Y.min()
    nx = int((X.max() - x0) / res) + 1
    ny = int((Y.max() - y0) / res) + 1
    ix = ((X - x0) / res).astype(np.int64)
    iy = ((Y - y0) / res).astype(np.int64)
    flat = iy * nx + ix
    minz = np.full(nx * ny, np.inf, np.float32)   # 坑：必须用 inf 初始化，用 nan 会让 np.minimum.at 全程 nan
    np.minimum.at(minz, flat, Z.astype(np.float32))
    zs = minz.reshape(ny, nx)
    surf = np.where(np.isfinite(zs), zs, np.nan)
    surface = np.copy(surf)
    win = init_win
    for _ in range(n_iter):
        k = max(1, int(round(win / res)))
        opened = ndimage.grey_opening(np.nan_to_num(surface, nan=np.nanmedian(surface)), size=(2 * k + 1, 2 * k + 1))
        dh = 0.3 + 0.02 * k * res        # 高差阈值随窗口线性放宽
        keep = (np.nan_to_num(surface, nan=np.inf) - opened) <= dh
        surface = np.where(keep, surface, opened)
        win *= 1.6
    ground_surface = surface[iy, ix]
    return np.abs(Z - ground_surface) <= 0.5        # 与地表贴合 0.5 m 内算地面点


# ---------------------------------------------------------------- 主流程
def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("input")
    ap.add_argument("--out", default="out")
    ap.add_argument("--res", default="auto", help="栅格尺寸（米）；auto=按点密度推荐")
    ap.add_argument("--ground", default="auto", choices=["auto", "class", "pmf"], help="地面点来源")
    ap.add_argument("--profile", default="", help="剖面线 x1,y1,x2,y2（米，源坐标）")
    a = ap.parse_args(argv)

    import laspy
    os.makedirs(a.out, exist_ok=True)
    t = time.time()
    las = laspy.read(a.input)
    n = len(las.points)
    tick("read", t)

    wkt, factor, vdatum = read_crs(las)
    X = np.asarray(las.x, np.float64) * factor
    Y = np.asarray(las.y, np.float64) * factor
    Z = np.asarray(las.z, np.float64) * factor
    ext_x, ext_y = X.max() - X.min(), Y.max() - Y.min()
    area_km2 = ext_x * ext_y / 1e6
    dens = n / (ext_x * ext_y)

    cls = np.asarray(las.classification) if "classification" in las.point_format.dimension_names else np.zeros(n, np.uint8)

    # ---- 地面点
    t = time.time()
    if a.ground == "pmf" or (a.ground == "auto" and (cls == 2).sum() < 0.05 * n):
        WARN.append("分类码里地面点不足 5%（或 --ground pmf）：改用简化 PMF 形态学滤波自分类，属近似，精度低于专业库。")
        gmask = pmf_ground(X, Y, Z, max(0.5, min(2.0, 1.0 / math.sqrt(max(dens, 1e-6)))))
        ground_src = "pmf(简化形态学)"
    else:
        gmask = cls == 2
        ground_src = "LAS 分类码 2"
    tick("ground", t)

    # ---- 去噪（统计离群，抽样估计阈值）
    t = time.time()
    from scipy.spatial import cKDTree
    m = min(n, 400_000)
    sel = np.random.default_rng(0).choice(n, m, replace=False)
    P = np.c_[X[sel], Y[sel], Z[sel]]
    d, _ = cKDTree(P).query(P, k=9)
    d = d[:, 1:].mean(1)
    noise_thr = float(d.mean() + 2 * d.std())
    noise_ratio = float((d > noise_thr).mean())
    tick("denoise", t)

    # ---- 分辨率：按地面点密度推荐
    gd = gmask.sum() / (ext_x * ext_y)          # 地面点密度 pts/m²
    res_auto = max(0.5, math.sqrt(6.0 / max(gd, 1e-9)))   # 每格 ~6 个地面点
    res = res_auto if a.res == "auto" else float(a.res)
    if a.res != "auto" and res < res_auto * 0.8:
        WARN.append(f"指定 {res:g} m 小于按密度推荐值 {res_auto:.2f} m：每格地面点不足 6 个，DTM 会出现空洞或噪点插值。")

    # ---- 栅格化
    t = time.time()
    x0, y0 = X.min(), Y.min()
    nx = int(ext_x / res) + 1
    ny = int(ext_y / res) + 1
    ix = ((X - x0) / res).astype(np.int64)
    iy = ((Y - y0) / res).astype(np.int64)
    flat = iy * nx + ix
    gD = np.full(nx * ny, np.inf, np.float32)
    gA = np.full(nx * ny, -np.inf, np.float32)
    np.minimum.at(gD, flat[gmask], Z[gmask].astype(np.float32))
    np.maximum.at(gA, flat, Z.astype(np.float32))
    DTM = np.where(np.isfinite(gD), gD, np.nan).reshape(ny, nx)
    DSM = np.where(np.isfinite(gA), gA, np.nan).reshape(ny, nx)

    # ---- 补洞：只补 <=10 m 的洞，远处留空（糊出来的地形比空洞更坏）
    from scipy import ndimage
    holes = ~np.isfinite(DTM)
    filled = 0
    if holes.any():
        dist, (jy, jx) = ndimage.distance_transform_edt(holes, return_indices=True)
        ok = holes & (dist * res <= 10.0)
        DTM[ok] = DTM[jy[ok], jx[ok]]
        filled = int(ok.sum())
    nan_pct = float(np.isnan(DTM).mean() * 100)
    if nan_pct > 15:
        WARN.append(f"DTM 空值 {nan_pct:.1f}%：地面点太稀，建议加大 --res 或换更大范围数据。")
    tick("grid", t)

    # ---- 坡度（Horn 3×3，与 GDAL gdaldem 同法）
    t = time.time()
    ok = np.isfinite(DTM)
    z = np.where(ok, DTM, np.nanmedian(DTM))
    p = np.pad(z, 1, mode="edge")
    a_, b_, c_ = p[:-2, :-2], p[:-2, 1:-1], p[:-2, 2:]
    d_, e_, f_ = p[1:-1, :-2], p[1:-1, 1:-1], p[1:-1, 2:]
    g_, h_, i_ = p[2:, :-2], p[2:, 1:-1], p[2:, 2:]
    dzdx = ((c_ + 2 * f_ + i_) - (a_ + 2 * d_ + g_)) / (8 * res)
    dzdy = ((g_ + 2 * h_ + i_) - (a_ + 2 * b_ + c_)) / (8 * res)
    slope = np.degrees(np.arctan(np.hypot(dzdx, dzdy)))
    slope[~ok] = np.nan
    v = slope[np.isfinite(slope)]
    bins = [0, 5, 15, 25, 35, 91]
    hist = [float((x) * 100.0 / v.size) for x in np.histogram(v, bins)[0]]
    tick("slope", t)

    CHM = np.clip(DSM - DTM, 0, None)

    # ---- 质量评估
    t = time.time()
    resid = Z[gmask] - DTM[iy[gmask], ix[gmask]]
    resid = resid[np.isfinite(resid)]
    rmse = float(np.sqrt(np.mean(resid ** 2)))
    counts = np.bincount(flat[gmask], minlength=nx * ny).reshape(ny, nx)
    cnt_ok = counts[counts > 0]
    quality = {
        "地面点_每格_中位": float(np.median(cnt_ok)),
        "地面点_每格_5分位": float(np.percentile(cnt_ok, 5)),
        "地面点_占比": float(gmask.mean()),
        "DTM_空值率_%": nan_pct,
        "DTM_补洞格数": filled,
        "残差_RMSE_m": rmse,
        "残差_bias_m": float(np.mean(resid)),
        "残差_P95_m": float(np.percentile(np.abs(resid), 95)),
        "自洽性说明": "残差是地面点到自身 DTM 的距离，属自洽性，不构成测绘精度；精度需独立检查点。",
    }
    tick("quality", t)

    # ---- 写栅格（ESRI ASCII，GDAL/QGIS 直接可读）
    def write_asc(path, grid):
        gy, gx = grid.shape
        with open(path, "w", encoding="ascii") as f:
            f.write(f"ncols {gx}\nnrows {gy}\nxllcorner {x0:.3f}\nyllcorner {y0:.3f}\ncellsize {res:.4f}\nNODATA_value -9999\n")
            g = np.where(np.isfinite(grid), grid, -9999)
            for row in g[::-1]:
                f.write(" ".join(f"{val:.3f}" for val in row))
                f.write("\n")

    write_asc(os.path.join(a.out, "dtm.asc"), DTM)
    write_asc(os.path.join(a.out, "dsm.asc"), DSM)
    write_asc(os.path.join(a.out, "chm.asc"), CHM)

    # ---- 剖面
    prof_rows = []
    if a.profile:
        x1, y1, x2, y2 = [float(s) for s in a.profile.split(",")]
        L = math.hypot(x2 - x1, y2 - y1)
        steps = int(L / res) + 1
        ts = np.linspace(0, 1, steps)
        px = x1 + (x2 - x1) * ts
        py = y1 + (y2 - y1) * ts
        pj = ((py - y0) / res).astype(int).clip(0, ny - 1)
        pi = ((px - x0) / res).astype(int).clip(0, nx - 1)
        pd = DTM[pj, pi]
        pc = CHM[pj, pi]
        prof_rows = list(zip((ts * L).round(2).tolist(), pd.round(2).tolist(), pc.round(2).tolist()))
        with open(os.path.join(a.out, "profile.csv"), "w", encoding="utf-8") as f:
            f.write("distance_m,dtm_m,chm_m\n")
            for r in prof_rows:
                f.write("%s,%s,%s\n" % r)

    # ---- 出图
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        from matplotlib.colors import LightSource
        # 中文字体：不设就会整张图的中文变方框（Windows 上默认 DejaVu 无中文字形）
        from matplotlib import font_manager
        have = {f.name for f in font_manager.fontManager.ttflist}
        for name in ("Microsoft YaHei", "SimHei", "Noto Sans CJK SC", "Source Han Sans SC", "SimSun"):
            if name in have:
                plt.rcParams["font.sans-serif"] = [name, "DejaVu Sans"]
                break
        plt.rcParams["axes.unicode_minus"] = False
        ls = LightSource(azdeg=315, altdeg=45)
        fig, ax = plt.subplots(1, 2, figsize=(12, 6), dpi=150)
        rgb = ls.shade(np.nan_to_num(DTM, nan=np.nanmean(DTM)), cmap=plt.cm.terrain, vert_exag=2, blend_mode="soft")
        ax[0].imshow(rgb); ax[0].set_title("DTM %.2f m + 晕渲" % res)
        im = ax[1].imshow(np.clip(CHM, 0, 40), cmap="viridis"); ax[1].set_title("CHM = DSM - DTM (m, 上限 40)")
        plt.colorbar(im, ax=ax[1], shrink=.8)
        for t_ in ax:
            t_.set_xticks([]); t_.set_yticks([])
        plt.tight_layout(); plt.savefig(os.path.join(a.out, "dtm_chm.png")); plt.close()

        fig, ax = plt.subplots(figsize=(6, 5), dpi=150)
        ax.imshow(slope, cmap="YlOrRd", vmax=45); ax.set_title("坡度（Horn 3x3，°）")
        ax.set_xticks([]); ax.set_yticks([])
        plt.tight_layout(); plt.savefig(os.path.join(a.out, "slope.png")); plt.close()

        if prof_rows:
            arr = np.array(prof_rows)
            fig, ax = plt.subplots(figsize=(9, 3.2), dpi=150)
            ax.plot(arr[:, 0], arr[:, 1], color="#4a3c30", lw=1.2, label="DTM")
            ax.set_xlabel("沿剖面距离 (m)"); ax.set_ylabel("高程 (m)")
            ax2 = ax.twinx(); ax2.fill_between(arr[:, 0], 0, np.nan_to_num(arr[:, 2]), color="#3d7a4a", alpha=.25, label="CHM")
            ax2.set_ylabel("冠层高度 (m)")
            ax.set_title("地形剖面 + 冠层")
            plt.tight_layout(); plt.savefig(os.path.join(a.out, "profile.png")); plt.close()
    except Exception as e:      # 出图失败不影响数字交付
        WARN.append("出图失败（数字与栅格已写出）：%s" % e)

    report = {
        "输入": os.path.basename(a.input),
        "点数": int(n),
        "范围_米": [round(float(X.min()), 2), round(float(X.max()), 2), round(float(Y.min()), 2), round(float(Y.max()), 2)],
        "覆盖_km2": round(area_km2, 4),
        "点密度_pts_per_m2": round(dens, 2),
        "坐标单位换算系数": factor,
        "坐标系_WKT": wkt[:300],
        "垂直基准": vdatum,
        "地面点来源": ground_src,
        "推荐栅格_m": round(res_auto, 2),
        "实际栅格_m": round(res, 2),
        "栅格_行列": [int(ny), int(nx)],
        "高程范围_m": [round(float(np.nanmin(DTM)), 1), round(float(np.nanmax(DTM)), 1)],
        "坡度": {"中位": round(float(np.median(v)), 2), "均值": round(float(v.mean()), 2),
                 "P95": round(float(np.percentile(v, 95)), 2),
                 "分级_0_5_15_25_35": [round(h, 2) for h in hist]},
        "去噪阈值_m": round(noise_thr, 3), "去噪抽样噪点占比": round(noise_ratio, 4),
        "质量": quality,
        "耗时_秒": STEP,
        "告警": WARN,
    }
    with open(os.path.join(a.out, "report.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=1)

    print(json.dumps({k: report[k] for k in ("点数", "覆盖_km2", "点密度_pts_per_m2", "推荐栅格_m", "实际栅格_m", "坡度", "耗时_秒")},
                     ensure_ascii=False, indent=1))
    for w in WARN:
        print("[WARN]", w)
    print("[OUT]", os.path.abspath(a.out))


if __name__ == "__main__":
    main()
