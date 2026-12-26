# 第 09、10、12 册历史计算快照

2026-12-26 从本机 C:\tmp\geo 逐字节归档五份 Python 脚本和五份小型 JSON 结果。对应 Git 提交 2757b91 与 38d5b17 描述的附册。原提交没有记录输入文件哈希，无法确认这些缓存与发布时完全相同。这里保留当时的计算逻辑，后续改版请在归档外另建脚本。

## 先查结果

| 册 | 脚本 | 用到的本地输入，路径相对 C:\tmp\geo | 结果快照 |
|---|---|---|---|
| 09 水与流域 | vol9_calc.py | vol3/ 下的 risk30_meta.json、stats30.json、watershed30.npz、water_risk30.npy，另需 climate.json | vol9/facts9.json |
| 09 干流分段 | vol9_stem.py | vol3/ 下的 risk30_meta.json、watershed30.npz | vol9/stem9.json |
| 10 光热与住宅 | vol10_calc.py | vol4/ 下的 stats4.json、spots.json、horizon.npz、rad_cal.npy、rad_sky.npy、sunrise_block.npy，另需 z40_meta.json、stats40.json、climate.json | vol10/facts10.json |
| 10 室内直射 | vol10_light.py | 脚本内的镇址、窗洞与太阳几何参数 | vol10/light10.json |
| 12 农业 | vol12_calc.py | climate_daily.json、climate.json、village_climate.json、precip_lapse.json、dem.npy、dem_meta.json | vol12/facts12.json |

manifest.tsv 记录相对路径、字节数及 SHA-256。archive 是入库文件，input 是归档当日源机器上的输入指纹。18 个输入仅登记指纹，未随本目录复制。归档时已逐个比对副本与原件、解析 Python 语法和 JSON 结构，未重新执行计算。

## 复算前

1. 使用 Python 3。除 vol10_light.py 仅用标准库外，都需要 NumPy。vol9_calc.py 还需 SciPy。原运行环境版本未记录。上游缓存如何生成见 [图集生产线](../README.md)，远程数据更新可能导致结果变化。
2. 在独立工作目录复制脚本与需要的输入，保留表中子目录。先对照 manifest.tsv 检查输入哈希。原脚本多处写死 C:\tmp\geo，包括转义路径和单独的输出文件名。逐项修改副本并检查读写路径。直接运行或导入原脚本会在源机器重写同名 JSON，改当前工作目录无法隔离。
3. 先运行 vol9_calc.py 建立 vol9 目录，再运行 vol9_stem.py。其他三份脚本各自独立。对照快照检查字段、单位、样本和差异。HTML 另含人工整理的说明与判断，脚本不生成网页。

## 阅读限制

- 第 09 册的旧 rank 字段由三项地形指标打分得到。不能用它判定某村安全、洪水何时到达或谁先被淹。核算干流比降时用落差米除以长度公里，结果为千分数，并检查分段位置。
- 第 10 册计算的是镇址模型。室内直射用了固定窗洞、檐口和折减系数，不能当作沙中村某户的实测采光。
- 第 12 册里气温和雨季初日取第 20 百分位、终日取第 80 百分位，又排除了无事件年份。不能据此承诺 30 年至少 24 年适宜。应按每个年份核验窗口、报告失败和缺测年。水账用的 0.75 是有效降水比例，算式为 ET₀ − 0.75 × 降水量。脚本主账 ET₀ 取 1,237 毫米，逐日字段汇总约 1,193 毫米，比较时须标明口径。
