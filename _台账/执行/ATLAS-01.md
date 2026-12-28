# ATLAS-01 水专题本地回归

**目的与归属**　P0。为沙中村旁的河和县水专题建立可复验的本地浏览器基线。执行者只做检查并回报，统筹独立验收。

**前置**　从仓库根目录运行。首批编排依据 `f50cb68`，发布记录对应 `4bd71f1`。规划提交可在其后，以下输入如有实质改动，先报新基线。需要 Windows 上的 `py -3`、Python Playwright 和 Microsoft Edge。无需启动网站、下载地形或使用局域网。

**精确输入及文件范围**　只读 [检查脚本](../../_tools/atlas/check_river.py)、[坝址常量](../../_tools/atlas/river_wulong.py)、[图集首页](../../人类阅读/图集/index.html)、[县水页](../../人类阅读/图集/宾川的水.html)、[河流页](../../人类阅读/图集/沙中村旁的河.html)、[田间用水](../../人类阅读/图集/沙中田间用水.html)、[第三册](../../人类阅读/图集/03-水与流域.html)、[第九册](../../人类阅读/图集/09-水与流域手册.html)、[样式表](../../人类阅读/图集/atlas-water.css)、[总图](../../人类阅读/图集/img/river-overview.svg)、[村边图](../../人类阅读/图集/img/river-local.svg)、[分区图](../../人类阅读/图集/img/river-zones.svg)，以及 [汇水模型](../../02-自然/地形水系/宾居河_汇水复核.json)、[桥位筛查](../../02-自然/地形水系/宾居河_村边图上核查.json)、[地名分区](../../02-自然/地形水系/宾居河_上游地名对照.json)。写入仅限本目录的 `认领-ATLAS-01.md`、`回报-ATLAS-01.md`。不修改网页、数据、断言和部署环境。

## 执行与验收

```powershell
git rev-parse --short HEAD
git -c core.quotepath=false status --short --branch
$env:PYTHONIOENCODING = 'utf-8'
$env:PYTHONDONTWRITEBYTECODE = '1'
py -3 _tools/atlas/check_river.py
$code = $LASTEXITCODE
"check_river exit=$code"
```

- 通过标准是退出码 `0`，且 320、390、1200 像素各出现一行 `passed`，检查覆盖首页路径、县水页和河流页布局、3 张 SVG、12 个模型候选及相关底稿与两册入口。保存三行和退出码。通过只说明本地浏览器执行结果。
- 失败记录第一条明确报错、退出码、失败环节和建议交给谁处理。依赖缺失、近来的输入冲突、断言失败均停手回报；不自行安装依赖、改断言、出图或发布。统筹复验同一快照并比较三行与退出码。
- 回报写本目录 `回报-ATLAS-01.md`，附命令、基线和现场 Git 差异范围。注明未复核局域网、手机实机、地形重算、河流实测和农户用水。
