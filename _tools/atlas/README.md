# 图集生产线（宾居地形图集）

站点：`http://192.168.2.251:8099/kb/place/人类阅读/图集/`，源文件在 `D:\Place\人类阅读\图集\`。
本目录只放**能复算的脚本**，不放数据、不放中间图。所有数字都能从本目录的脚本重新跑出来。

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

发布与自检：

```
bash deploy_atlas.sh      # scp 9 个页面 + 60 张图，逐页 curl 200 抽检
python qa_atlas.py        # 页面里的图片引用是否都能在本地找到、尺寸是否合规
```

## 依赖

Python 3 + numpy / matplotlib / Pillow。中文字体用系统自带 Microsoft YaHei（`mapkit.py` 里设）。
工作目录默认 `C:\tmp\geo`（脚本里写死 `G = r"C:\tmp\geo"`），换机器时改这一行。

## 三条口径（改任何一条都要连带改页面）

1. 高程是 terrarium z14 公开瓦片，8.6 m 栅格，只算形状不算绝对高程。
2. 气候是再分析格点（9 km，格点高程 2435 m），气温按 6.5 ℃/km 下放到 1535 m，订正 +5.85 ℃。
3. 降水坝区口径 886 mm（由 8 格点梯度外推），山地格点原值 1055 mm。两个数不可混用。
