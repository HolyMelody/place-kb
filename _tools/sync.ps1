<#
sync.ps1 —— 一次提交，两处推送

为什么需要：GitHub 要走本地代理（直连会被重置），Gitee 要直连（走代理反而慢）。
两边配置不同，手动推容易只推一边、或把一边越落越远。

用法：
  .\sync.ps1
  .\sync.ps1 -Message "补入大理州级政策 8 条"
#>
param(
    [string]$Message = "自动同步"
)

$git = 'C:\Program Files\Git\bin\git.exe'
if (-not (Test-Path -LiteralPath $git)) { $git = 'git' }

$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

& $git add -A 2>&1 | Out-Null
$changed = & $git status --porcelain 2>&1
if (-not $changed) {
    Write-Output "无变更，只做推送校验。"
} else {
    $n = ($changed | Measure-Object).Count
    & $git -c core.quotepath=false commit -m $Message 2>&1 | Select-Object -First 2
    Write-Output "已提交 $n 个文件：$Message"
}

Write-Output "`n→ GitHub（经 127.0.0.1:7890）"
& $git -c http.proxy=http://127.0.0.1:7890 -c https.proxy=http://127.0.0.1:7890 push origin main 2>&1 | Select-Object -Last 3

Write-Output "`n→ Gitee（直连）"
& $git -c http.proxy= -c https.proxy= push gitee main 2>&1 | Select-Object -Last 3

Write-Output "`n当前提交："
& $git -c core.quotepath=false log --oneline -1 2>&1
