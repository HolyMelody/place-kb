# 图集生产线（宾居地形图集）

## 沙中村离线专题

从仓库根目录运行 `py -3 _tools/atlas/hills.py`。只用标准库，从 02-自然/地形水系 下的沙中村_地形网格.json 和沙中村_山名.json 生成沙中村、沙中周围的山两页。模板在本目录的 shazhong.html、hills.html。八向剖面与方位图取样范围不同。山名数据的出处、许可与待核事项见同目录下的沙中村_山名核对.md。不要直接改生成页。

仅当要更新栅格时，备好 C:\tmp\geo 原始 DEM 与元数据，安装 numpy，运行 `py -3 _tools/atlas/shazhong.py`。这会覆盖网格并调用 hills.py。该脚本校验固定版本读数，换数据时先核查地名点与图幅、异常值和正文，再更新断言。Playwright Python 与 Edge 装好后运行 `py -3 _tools/atlas/check_village.py` 测试两种屏宽。

## 全镇图集

局域网入口为[宾居镇图集](http://192.168.2.251:8099/kb/place/人类阅读/图集/index.html)。请保留链接中的 `index.html`。源文件在 `D:\Place\人类阅读\图集\`。
本目录保留计算、生成、发布和测试脚本。全镇重建仍需要库外中间数据。旧计算快照的适用范围见 [legacy_volumes/README.md](legacy_volumes/README.md)。

## 跑一遍的顺序

数据与栅格（只需在换数据源时重跑，约 5–8 分钟）：

```
python build_data.py      # terrarium z14 高程 → dem.npy/dem_meta.json；顺带取天气/空气/地震
python terrain2.py        # 8.6 m 形态量（坡度/坡向/起伏/粗糙/曲率）+ 40 m 网格（遮挡/辐射/等时圈）
python terrain3.py        # 多尺度 TPI、微洼地
```

气候（换格点或换年份时重跑）：

```
python build_climate.py   # Open-Meteo archive 1996—2025 逐日（分段抓取 + 本地缓存 clim_cache/）
python clim_stats.py      # 气候态 → climate.json（含风玫瑰、霜、极端）
python precip_lapse.py    # 8 个格点的降水—高程回归 → precip_lapse.json
python vc.py              # 各点位气候档案 → village_climate.json（附册用）
```

出图（可单独重跑）：

```
python figs1.py   # 第一部 地形骨架 10 图
python figs2.py   # 第二部 天气与气候 10 图
python figs3_calc.py && python figs3.py   # 第三部 水与流域（先算后画）
python figs4.py   # 第四部 光与热
python figs5.py   # 第五部 路与视野
python figs6.py   # 第六部 地质与震动
python figs7.py   # 第七部 综合读法
```

同时更新 05–07 时按 5 → 6 → 7 执行。`figs7.py` 读取 `C:\tmp\geo\vol5` 与 `vol6` 中的粗网格和统计缓存。核对本批输出图与正文的色标、分母和引用，再从 `C:\tmp\geo\figs` 更新图集 `img` 内对应的 WebP。第 11 册也引用 `r3-dengshiquan.webp`。

在仓库根目录自检并发布。Windows 使用 `py -3`，部分出图依赖已安装在 `C:\tmp\geo\atlas-venv`。只有本地验证通过的提交才进入发布。

```
py -3 _tools/atlas/qa_atlas.py
py -3 _tools/atlas/check_village.py
py -3 _tools/atlas/check_map_volumes.py
py -3 _tools/atlas/check_reader_routes.py
py -3 _tools/atlas/check_atlas_updates.py
py -3 _tools/atlas/check_batch_ledger.py
py -3 _tools/atlas/check_river.py
py -3 _tools/atlas/check_field_handbooks.py
py -3 _tools/atlas/check_walking_forms.py
py -3 _tools/atlas/check_weather.py
py -3 _tools/atlas/verify_climate.py
py -3 _tools/atlas/check_climate_handbook.py
py -3 _tools/atlas/verify_residential_sun.py
py -3 _tools/atlas/check_plot_water.py
py -3 _tools/atlas/check_sale.py
py -3 _tools/atlas/check_plant_health.py
py -3 _tools/atlas/check_onion_case.py
py -3 _tools/atlas/publish_atlas.py <现行线上提交>
py -3 _tools/atlas/publish_atlas.py <待发布提交> --publish-from <现行线上提交>
```

## 图集更新记录

每次发布读者可见的内容时，按北京时间填本批日期，同时更新首页和《宾川的水》的 `#updates` 和《图集更新记录》的 `#latest-date`。日内多批按页面顺序区分。把上一批摘要移入 `#history` 顶部，在 `#latest` 列实际改动、可复查的页面锚点和仍待核的事实。天气数据刷新沿用天气页自己的时间。内部提交和验证日志写在 [progress.md](../../progress.md)。

`check_atlas_updates.py` 支持 `--base URL`。发布前跑本地文件，发布后跑线上，核三处日期、两处入口、改动及历史链接和手机排版。若上一批的页面锚点变化，同步修正记录里的链接。

## 宾川的水

宾居河地形复算见 [汇水复核](../../02-自然/地形水系/宾居河_汇水复核.md)。使用保留的地形缓存时先运行 `& C:/tmp/geo/atlas-venv/Scripts/python.exe _tools/atlas/river_terrain.py`，接着运行 `& C:/tmp/geo/atlas-venv/Scripts/python.exe _tools/atlas/river_places.py` 核对 12 支汇水分区及地名样点，再用 `py -3 _tools/atlas/river_maps.py` 读取版本库中的 JSON，重绘三张 SVG 并同步河流专题的候选点、地名分区列表。若候选数或顺序变化，先复核编号、文字、图上标注与偏移量。检查图面和 `git diff`。

`check_river.py` 支持 `--base URL`，以 Edge 验证首页、两册到专题的入口、手机和桌面版布局、CSS、SVG 及清单与 JSON 的对应。静态发布白名单包含图集根目录 CSS 和 img 下的 SVG。数据来源见 [年度水量](../../02-自然/地形水系/宾川县_年度用水证据.md)、[工程来水](../../02-自然/地形水系/宾居河_工程来水证据.md)。

村边桥位筛查使用 [固定的 OSM 道路与水道快照](../../02-自然/地形水系/宾居河_村边图上核查.md)。用带 Shapely 的 Python 运行 `& C:/tmp/geo/atlas-venv/Scripts/python.exe _tools/atlas/river_crossings.py --out _tmp/river_crossings_rebuild.json`，再用 `Get-FileHash` 比较重建文件和仓库里的 `02-自然/地形水系/宾居河_村边图上核查.json`。脚本校验快照指纹。结果用于筛查图上交会，桥涵位置、连接关系和实际水向仍须用工程图或现场记录确认。

## 依赖

发布工具先核对现行版本，再按 Git 中的内容发布差异，最后逐一核查线上文件。动态天气 `_wx/now.json` 由服务器定时任务更新，静态发布不会覆盖。浏览器自检使用 Python Playwright 与 Microsoft Edge。`check_reader_routes.py`、`check_map_volumes.py`、`check_village.py` 均可用 `--base URL` 测线上导航、册页图件及沙中地图交互。

`URL` 用图集目录地址。用 `check_weather.py --local-with-live-feed URL` 将服务器当前的天气数据交给本地页面验证，再用 `check_weather.py --live-base URL` 验证已发布的页面。服务器天气生成脚本备份为 `wx_now_server.py`。服务器每 20 分钟更新一次，本地只查数据不运行生成脚本。

`verify_climate.py` 从现有缓存复算，默认生成 `C:\tmp\geo\climate_verified.json`。主格点有 1996—2025 年逐日资料和 2023—2025 年逐时风资料。正文引用的 5—10 月降水占比为 89.7%。气候手册校验使用同一套缓存。住宅日照校验从镇址太阳几何和月辐射参考数据复算。田间用水、卖菜算账各自是一份自包含 HTML，保存后可以离线打开。

`okra_season.py` 复用同一套逐日缓存和校验，按 1667 m（沙中代表点）与 1535 m（镇政府基准）复算暖季气温指标；运行 `py -3 _tools/atlas/okra_season.py --out _tools/atlas/okra_season_result.json`。结果是格点气温加高程订正的筛查，不是地温或地块实测。5 日滑动窗口在年初可少于 5 日（按实际天数），最长段同长时取先出现的一段；低温与高温极端统计同样使用经同一高程公式订正的日最低、日最高气温；≤2 ℃ 仅为低温代理指标，`last_spring_tmin_le_2_date` 只统计 1—6 月窗口，不能据此判定实际霜期。

Python 3 + numpy / matplotlib / Pillow。中文字体用系统自带 Microsoft YaHei（`mapkit.py` 里设）。
工作目录默认 `C:\tmp\geo`（脚本里写死 `G = r"C:\tmp\geo"`），换机器时改这一行。

## 三条口径（改任何一条都要连带改页面）

1. 高程是 terrarium z14 公开瓦片，8.6 m 栅格，只算形状不算绝对高程。
2. 气候是再分析格点（9 km，格点高程 2435 m），气温按 6.5 ℃/km 下放到 1535 m，订正 +5.85 ℃。
3. 降水坝区口径 886 mm（由 8 格点梯度外推），山地格点原值 1055 mm。两个数不可混用。
