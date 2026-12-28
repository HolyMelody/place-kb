# ATLAS-01 冷启动走查

- 时间见 [进度](../../progress.md) 本批记录。走查人是统筹，执行者尚未认领。起始业务快照为 `f50cb68`。
- 从 `D:\Place` 根目录经 [README](../../README.md)、[执行入口](README.md) 和 [ATLAS-01](ATLAS-01.md) 找到输入与命令。执行入口及三张任务卡的本地 Markdown 链接目标均存在。
- 按任务卡运行 `py -3 _tools/atlas/check_river.py`，退出码为 0。输出如下。

```text
320px passed: water routes, layout, CSS, maps and 12 model entries
390px passed: water routes, layout, CSS, maps and 12 model entries
1200px passed: water routes, layout, CSS, maps and 12 model entries
```

- 用同一脚本模拟入口丢失。在根目录以 `[Uri]::new((Join-Path (Get-Location) '_台账/执行/ATLAS-01-不存在-走查')).AbsoluteUri` 构造 `--base`，不创建该目录。退出码 1。Playwright 在读取该目录下的 `index.html` 时报告 `Page.goto: net::ERR_FILE_NOT_FOUND`。按卡片规则应记「失败待处理」，回报缺失路径、实际报错与退出码，再由统筹核对输入路径。
- 合格范围是卡片从根目录可找到、正向本地命令可执行、失败能识别和记录。故意构造的错误并非当前图集故障。本次未验证实际手机、LAN、地形重算、河流实测、田间用水或真实交易，也未验证另一模型的独立表现。执行者应写自己的回报，不能引用本次走查作为其运行结果。
