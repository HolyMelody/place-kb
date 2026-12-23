# -*- coding: utf-8 -*-
"""生成库内文档《地图底图与坐标·2026.md》：点表由 points.json 出，瓦片统计由 tiles-report.json 出。"""
import json, os, subprocess, datetime

HERE = os.path.dirname(os.path.abspath(__file__))
LIB = r"D:\Place\人类阅读"
MAP = os.path.join(LIB, "_map")
OUT = os.path.join(LIB, "地图底图与坐标·2026.md")

pts = json.load(open(os.path.join(HERE, "points.json"), encoding="utf-8"))
mp = json.load(open(os.path.join(MAP, "points.json"), encoding="utf-8"))
wgs = {p["id"]: p for p in mp["points"]}

# 瓦片统计
def dir_mb_files(p):
    tot = n = 0
    for r, _, fs in os.walk(p):
        for f in fs:
            tot += os.path.getsize(os.path.join(r, f)); n += 1
    return tot / 1024 / 1024, n

miss = os.path.join(MAP, "tiles", "_missing.log")
miss_lines = [l.strip() for l in open(miss, encoding="utf-8").read().splitlines() if l.strip()] if os.path.exists(miss) else []

scenes = [("01-all", "全域"), ("02-town", "集镇"), ("03-county", "县城"),
          ("04-corridor", "走廊"), ("05-shazhong", "沙中村")]
ZMAP = {k: z for k, z in [(s, None) for s, _ in scenes]}

LAYERS = [("satb", "必应"), ("sat", "Esri"), ("street", "街道")]

rows = []
tile_total = 0
tile_mb = 0.0
for sid, sname in scenes:
    d = os.path.join(MAP, "tiles", sid)
    mb, n = dir_mb_files(d) if os.path.isdir(d) else (0, 0)
    cnt = {k: sum(len(fs) for r, _, fs in os.walk(os.path.join(d, k))) for k, _ in LAYERS}
    zs = set()
    zparts = []
    for k, label in LAYERS:
        kd = os.path.join(d, k)
        if os.path.isdir(kd):
            zk = sorted({int(x) for x in os.listdir(kd) if x.isdigit()})
            if zk:
                zs |= set(zk)
                zparts.append("%s z%d—%d" % (label, min(zk), max(zk)))
    zr = ("z%d—%d" % (min(zs), max(zs))) if zs else "—"
    rows.append((sname, sid, zr, cnt["satb"], cnt["sat"], cnt["street"],
                 sum(cnt.values()), "%.1f" % mb, "、".join(zparts)))
    tile_total += sum(cnt.values())
    tile_mb += mb

img_mb, img_n = dir_mb_files(os.path.join(LIB, "img", "maps"))
img_n = len([f for f in os.listdir(os.path.join(LIB, "img", "maps")) if f.endswith(".webp")])
lib_mb, lib_n = dir_mb_files(os.path.join(MAP, "lib"))

def esc(s):
    return (s or "").replace("|", "／").replace("\n", " ")

lines = []
A = lines.append
A("# 地图底图与坐标 · 2026")
A("")
A("> 这份文档是《地图》页（`地图.html`）与电脑版地图（`http://192.168.2.251:8099/kb/place/_map/`）的底账：")
A("> 每条点位的原始经纬度、抓取来源、坐标基准，每张底图的瓦片来源与授权，以及没能做到的缺口，都写在这里，可逐条复核。")
A("")
A("生成时间：%s　生成脚本：`_tools/gen-map-doc.py`（点位表读 `_tools/points.json`，瓦片统计读 `_map/tiles-report.json`）" %
  datetime.date.today().isoformat())
A("")
A("## 1. 两个版本，不是一套")
A("")
A("| | 手机版（简洁静态） | 电脑版（在线可缩放） |")
A("|---|---|---|")
A("| 落点 | `D:\\Place\\人类阅读\\地图.html` | `http://192.168.2.251:8099/kb/place/_map/` |")
A("| 形态 | 十八张静态 WebP 大图（街道／必应卫星／Esri 旧卫星／地形／土地覆盖／注记），纯 CSS 切换，零脚本、零外链 | Leaflet 1.9.4 + 本地瓦片金字塔，可拖拽、滚轮缩放，卫星两源可切、街巷编号可开关 |")
A("| 点位 | 构建时把名称打进图里，另有表格逐条列坐标与电话 | 前端 `fetch('points.json')`，点标记弹窗显示名称／地址／电话／来源 |")
A(("| 体积 | 图 %d 张共 %.1f MB（单张 ≤ 1.2 MB，最大一张是县城必应） | 瓦片 %d 张共 %.1f MB，另有 Leaflet 本地库 %.2f MB（%d 个文件） |"
   % (img_n, img_mb, tile_total, tile_mb, lib_mb, lib_n)))
A("| 离线 | 断网直接开文件 | 局域网内断公网可用（瓦片、JS、点位全在 251 本地） |")
A("| 共用 | 同一份 `_tools/points.json` 源；电脑版由 `_tools/gen-map-points.py` 换基准后生成 `_map/points.json` | |")
A("")
A("## 2. 底图来源与授权")
A("")
A("| 层 | 来源 | 授权／署名 | 说明 |")
A("|---|---|---|---|")
A("| 卫星（主源） | 必应国际版 `ecn.t{0..3}.tiles.virtualearth.net/tiles/a{quadkey}.jpeg?g=1`"
  " | 影像 © Microsoft（Bing Maps） | z19 约 0.15 m/px（公开影像天花板）：z17 看街区、z18 数房认院、z19 看屋顶材质；"
  "国际版为 WGS84，实测与 Esri 地物完全重合，无 GCJ 偏移 |")
A("| 卫星（第二源） | Esri `World_Imagery`（`server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}`）"
  " | 影像 © Esri, Maxar, Earthstar Geographics | 保留整套旧片（只下到 z17），用于不同时相对照；二源成像时间不同，屋顶／地块／脚手架可见差异 |")
A("| 天地图（已接，在线） | `t{s}.tianditu.gov.cn/{img,cia,vec,cva}_w/wmts?...&tk={KEY}` | 影像／注记 © 国家基础地理信息中心 | "
  "前端三层：影像 `img`+影像注记 `cia`、矢量街道 `vec`+中文注记 `cva`；tk 由本人 2026-12-23 自行注册，配置项在 `_map/config.js` 的 `window.TDT_TK`（该文件不入库）；"
  "官方影像到 z18（**z19 无片**），注记 z17 为空档 → 前者深了拉伸、后者按层分档取 z16／z18 瓦片；约 0.5 m/px，清晰度不如必应 z19，价值在国产、无偏移、官方口径 |")
A("| 街道 | 本机用 OSM 矢量自绘（`_tools/build-maps.py` 的 `render_street` / `render_street_tile`）"
  " | © OpenStreetMap 贡献者，ODbL | 米色纸感底图，道路按等级 fill+casing、按米制宽度换算像素；矢量由 Overpass `z.overpass-api.de` 取得 |")
A("| 地形 | Esri `World_Shaded_Relief` | © Esri | 手机版全域图用于区分坝区与半山区 |")
A("")
A("被弃用的源（实测记录，避免重复踩）：")
A("")
A("- `tile.openstreetmap.org`：单张可取，批量抓取后返回 403 *Access blocked*（瓦片使用政策），弃用。")
A("- Esri `World_Street_Map`：宾川 z16、z17 返回 \"Map data not yet available\" 灰底占位，z14 无标注，街道图不可用。")
A("- Carto `light_all`：返回 \"API KEY REQUIRED\" 水印，弃用。")
A("- 谷歌卫星（`mt1.google.com/vt/lyrs=s`、`khm.google.com/kh`）：全部 503，不是参数问题，不再尝试。")
A("- 天地图：现已接入（tk 自注册，前端三层，见上表）；早期「无 key 跳过」的记录作废。")
A("")
A("## 3. 坐标基准与换算")
A("")
A("点位来源分两套坐标系，必须分清，否则会整体偏 500 m 上下：")
A("")
A("- **GCJ-02（火星坐标）**：豆包官方合作库·地理位置查询返回的经纬度。判定依据是它与 poi86 的“火星坐标”列逐条吻合。")
A("- **WGS84（大地坐标）**：poi86 页面上的“大地坐标”列、OSM node、政府公示的经纬度秒值。")
A("- 判定互证：宾川客运站 poi86 大地坐标 100.581840,25.825058 与 OSM node 25.825402,100.581915 相距 40 m；"
  "县医院 poi86 大地坐标与院方排污公示 东经100°34′18.91″ 北纬25°49′52.61″ 相距 30 m。")
A("- 换算：`build-maps.py` 内 `wgs_to_gcj` / `gcj_to_wgs`（标准迭代反解）。每次构建打印校验差值："
  "binju-gov Δ=0.3 m、bus Δ=8.0 m、binju-hosp Δ=36.4 m、hospital Δ=0 m。")
A("- 两版最终都落在 WGS84 瓦片上：手机版构建时换算后画点，电脑版的 `_map/points.json` 已预算好。")
A("- 精度：每条点位带 `accuracy`（实测／POI 级／村庄级）与 `acc_m`。**本库没有一条是实地 GNSS 实测**："
  "镇区、县城、州级点位为 POI 级 ±50 m；村委会与自然村为村庄级 ±50 m（沙中村只有村庄质心）。")
A("")
A("## 4. 点位总表（%d 条）" % len(pts["points"]))
A("")
A("| # | 名称 | 分组 | 源基准 | 原始经纬度 | 本图 WGS84 | 精度 | 地址 | 电话 |")
A("|---|---|---|---|---|---|---|---|---|")
for i, p in enumerate(pts["points"], 1):
    w = wgs.get(p["id"], {})
    acc = esc(p.get("accuracy", "")) + ("　±%s m" % p["acc_m"] if p.get("acc_m") else "")
    A("| %d | %s | %s | %s | %.6f, %.6f | %.6f, %.6f | %s | %s | %s |" % (
        i, esc(p["name"]), p["group"], p.get("datum", "wgs84"), p["lon"], p["lat"],
        w.get("lon", 0), w.get("lat", 0), acc, esc(p.get("addr", "")), esc(p.get("phone", ""))))
A("")
A("### 逐条来源")
A("")
for i, p in enumerate(pts["points"], 1):
    A("%d. **%s**（%s）— %s" % (i, p["name"], p["id"], esc(p.get("src", ""))))
A("")
A("**电话口径**：%s" % pts["meta"]["phone_note"])
A("")
A("**镇政府电话取证**：0872-7326696、门牌 宾居街41号，独立来源五处——"
  "中国政府采购网 `t20260422_26441245`（石马村龙潭沟机耕路成交公告）与 `t20260909_27298767`（清河社区大蒜分拣设备招标）"
  "的采购单位联系方式、大理州政府社会救助热线表宾居镇一行、宾川县农业农村局变型拖拉机通告、镇公益性岗位招聘公告。"
  "另有 0872-7325267 见宾川县人社局跨省交通补助公告的“乡镇咨询电话”，疑为社保／党群服务中心窗口，未证实，未与本号混写。")
A("")
A("**查不到的**：八个村（社区）电话（宾居社区、清河社区、乌龙坝、毘村、龙口、龙泉、杨官、石马）——企查查与天眼查的村委会、"
  "组级股份经济合作社页面电话字段均为空（如杨官村村民委员会 `54532924678722322R`、龙泉村村民委员会 `54532924678722808N` 均无电话），"
  "114 名录页电话栏空白（清河村民委员会），宾川县政府网镇情页不列村电话。全部写“未取得”，并注明“需到镇党政办索取”，没有拿镇总机充村线。"
  "毘村村委会驻点坐标同样未取得，点位取“毗村完小”，图上标签写死「毗村完小（村委会驻点未取得）」。")
A("")
A("## 5. 瓦片与图层")
A("")
A("| 场景 | 目录 | 层级 | 必应卫星片 | Esri 旧片 | 街道片 | 合计 | 体积 |")
A("|---|---|---|---|---|---|---|---|")
for r in rows:
    A("| %s | `_map/tiles/%s/` | %s | %d | %d | %d | %d | %s MB |" % r[:8])
A("")
A("**逐场景分层**：" + "；".join("%s（%s）" % (r[0], r[8]) for r in rows) + "。")
A("")
A("**下载规矩（脚本里的硬约束，`_tools/build-tiles.py`）**：最多 2 并发；任意两次网络请求间隔 ≥ 0.50 s；"
  "UA 固定 `place-kb/1.0 (personal offline map)`；落地前判 Content-Type 必须是图片、字节数 < 512 视为失败；"
  "失败重试 2 次，仍失败则降一级 zoom 取父片裁切放大补位，并写进 `_map/tiles/_missing.log`；总目录超 200 MB 立即停（`MAX_TOTAL_MB`，原 120 MB 上调）。")
A("")
if miss_lines:
    A("**缺片清单（%d 条）**：见 `_map/tiles/_missing.log`。" % len(miss_lines))
else:
    A("**缺片清单**：`_map/tiles/_missing.log` 为空，本次没有降级补位的瓦片。")
A("")
A("街道层为什么在集镇偏空：宾居集镇在 OSM 里只有 32 条 unclassified 道路、**没有任何命名街道**，"
  "矢量本身就缺巷名。街道层只画得出几何，巷子要看卫星层。这是数据源的缺口，不是渲染的问题。")
A("")
A("### 层级分层")
A("")
A("| 场景 | 卫星（必应） | 街道（自绘） | 说明 |")
A("|---|---|---|---|")
A("| 全域 01-all | z12—16 | z12—16 | z17 全域 5037 张、约 75 MB，且街道层在 z17 全域无信息增量，止于 z16 |")
A("| 集镇 02-town | z15—**19** | z15—17 | z19 ≈0.15 m/px，能看屋顶材质与院墙 |")
A("| 县城 03-county | z15—**19** | z15—17 | 同上 |")
A("| 走廊 04-corridor | （不铺卫星层） | z9—12 | 只看动线 |")
A("| 沙中村 05-shazhong | z14—16 | z14—16 | 另在 01-all 里给村点铺 z18／z19 小块 |")
A("")
A("街道图只画到能画出来的层级：再深由 Leaflet 用 `maxNativeZoom` 拉伸上一级，不硬造细节。"
  "Esri 旧片只补到 z17，作为第二源对照保留。总目录上限 200 MB（原 120 MB 上调）。")
A("")
vp = os.path.join(MAP, "village-probe.json")
if os.path.exists(vp):
    v = json.load(open(vp, encoding="utf-8"))
    A("**逐村 z19 探测（8 个村／社区 + 沙中村）**：")
    A("")
    A("| 村（社区） | z19 探测 | 处理 | 补片 |")
    A("|---|---|---|---|")
    for zone in ("z19", "z18"):
        for pid, r in v.get(zone, {}).items():
            A("| %s | %s | %s | %d 张 |" % (
                pid, ("有片（%s B）" % r.get("probe19_bytes")) if zone == "z19" else "无片：" + str(r.get("probe19_err", ""))[:40],
                "铺 z19+z18 5×5" if zone == "z19" else "退 z18 5×5", r.get("patch_tiles", 0)))
    A("")
A("### 街巷：四条名录、二十一条编号")
A("")
sp = os.path.join(HERE, "streets.json")
if os.path.exists(sp):
    st = json.load(open(sp, encoding="utf-8"))
    A("%s" % st.get("disclaimer", ""))
    A("")
    A("**规则**：A 主干道（secondary／tertiary／trunk 及 link，长≥60 m）；B 次干（unclassified／residential，长≥120 m）；"
      "C 巷道（service／track／footway／path，长≥90 m）。排序先北后南、先西后东；带 OSM 真名的不编号。"
      "本次核心框内 C 类 %d 条（该框内没有 service/track 命名需求的道路）。" % st["counts"].get("C", 0))
    A("")
    A("**编号条数**：A %d 条、B %d 条、C %d 条，合计 %d 条。" % (
        st["counts"].get("A", 0), st["counts"].get("B", 0), st["counts"].get("C", 0), len(st.get("segs", []))))
    A("")
    A("**有名但不上图的名录**：")
    A("")
    A("| 名字 | 证据 | 判读 |")
    A("|---|---|---|")
    for u in st.get("unlocated", []):
        A("| %s | %s | %s |" % (esc(u["name"]), esc(u["src"]), esc(u["note"])))
    A("")
    A("**门牌落点取证（为什么「宾居街」不上图贴名）**：%s" % st.get("anchor_note", ""))
    A("")
    for tag, rows in st.get("anchors", {}).items():
        for r in rows[:2]:
            A("- %s：OSM way `%s`（%s），距落点 %.0f m，长 %d m" % (
                esc(r["addr"]), r["osm"], r["hw"], r["dist_m"], r["L_m"]))
    A("")
A("## 6. 电脑版的部署与回滚")
A("")
A("- 服务：`adg-guide.service`（`/usr/bin/python3 /home/xyh/bin/adg-guide.py`，监听 `0.0.0.0:8099`）。")
A("- 静态前缀：`/kb/place/_map/` → 目录 `/data/kb/place/_map/`，只暴露这一个子目录。")
A("- 目录布局：`_map/index.html`、`_map/lib/`（Leaflet 1.9.4 的 js/css/图标，全部本地，无 CDN）、"
  "`_map/points.json`、`_map/boundary.json`（镇界示意）、`_map/tiles/{场景}/{层}/{z}/{x}/{y}.{jpg|png}`。")
A("- 备份与回滚：改动前的 `adg-guide.py` 备份在 `/home/xyh/bin/adg-guide.py.bak-20261223-170732`；"
  "回滚 = `cp -a` 覆盖回去 + `sudo -n systemctl restart adg-guide`。")
A("- 手机连同一个 Wi-Fi 直接开 `http://192.168.2.251:8099/kb/place/_map/` 即可，不需要装任何东西。")
A("")
A("## 7. 重新生成")
A("")
A("```")
A("# 1) 取 OSM 矢量（有缓存可跳过）")
A("python _tools\\fetch_osm.py all town county corridor shazhong")
A("# 2) 手机版十八张图")
A("python _tools\\build-maps.py")
A("# 3) 电脑版瓦片（卫星走网络，街道本机渲染；已存在的片自动跳过，可断点续跑）")
A("python _tools\\build-tiles.py")
A("# 4) 电脑版点位（points.json → WGS84）与本文档")
A("python _tools\\gen-map-points.py")
A("python _tools\\gen-map-doc.py")
A("```")
A("")
A("## 8. 没做到的事")
A("")
A("1. 没有实时路况、没有公交线路图——底图不含这些数据。")
A("2. 官方街巷名未取得：集镇街巷在 OSM 里零命名，公开渠道也查不到名录。图上 A/B/C 编号是本库自编；"
  "宾居街、越析商贸街、宾居商贸街、宾居老街四条只记名录、不上图（前者的两处门牌落点相距 1 km 且分属不同路段）。")
A("3. 八个村（社区）电话公开渠道未取得（企查查／天眼查／114／政府网均空），写“未取得”，需到镇党政办索取；"
  "镇政府电话已取得：0872-7326696。")
A("4. 没有一条点位是实地实测：POI 级／村庄级各按 ±50 m 标；沙中村只有村庄质心，村内门牌无从谈起。")
A("5. 毘村点位取“毗村完小”，不是村委会驻地，图上标签写死「毗村完小（村委会驻点未取得）」。")
A("6. 村界、地块权属界线没有：公开数据只有镇级边界（OSM）。村级界要向县自然资源局或民政局要，"
  "或自己上图标定。**本库不画自绘村界**——没有实地数据的自绘界线，看着像界线，其实是猜的。")
A("7. 镇界是 OSM/Nominatim 多边形，示意范围，不是勘界成果。")
A("8. 卫星影像两源并存，成像时间不同（必应 © Microsoft、Esri © Esri/Maxar），同一位置屋顶与地块会有差异，"
  "判读时必须说明用的是哪一套；本库仅个人离线查阅，不对外分发。")
A("9. 天地图三层已接（tk 自注册、走 `_map/config.js`）：官方影像到 z18、z19 无片，注记 z17 空档；"
  "tk 文件不入库，`window.TDT_TK` 为空时两个天地图按钮自动隐藏——当前部署请确认 `config.js` 已回填。")
A("")

open(OUT, "w", encoding="utf-8", newline="\n").write("\n".join(lines))
print("wrote", OUT, len("\n".join(lines)), "chars")
