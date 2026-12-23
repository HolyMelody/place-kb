<#
place-search.ps1 —— 地方知识库检索入口

为什么不用 kb-search.ps1：那个脚本写死了书库的目录正则（cards、livestock），
也不认 -Root 参数。地方库的目录结构完全不同，混用会互相污染。

为什么优先用本文件扫描而不是 Kensaku：D:\Place 会打包给别人，
别人机器上不一定装了 Kensaku。这个脚本只用 PowerShell 本身，
拷到任何 Windows 都能跑。

用法：
  .\place-search.ps1 "禁养区"
  .\place-search.ps1 "宾川 补贴 生猪" -Limit 10
  .\place-search.ps1 "玉米" -Root "D:\Place"
#>
param(
    [Parameter(Mandatory = $true)][string]$Query,
    [int]$Limit = 8,
    [string]$Root
)

if (-not $Root) { $Root = Split-Path -Parent $PSScriptRoot }
if (-not (Test-Path -LiteralPath $Root)) { Write-Output "库根不存在：$Root"; exit 1 }

# 每个空白分隔的词都必须出现在同一行
$terms = @($Query -split '\s+' | Where-Object { $_ })

$files = Get-ChildItem -LiteralPath $Root -Recurse -File -Filter *.md -ErrorAction SilentlyContinue |
    Where-Object { $_.FullName -notmatch '\\(_tmp|_skill|_bak|\.git)\\' }

$hits = New-Object System.Collections.ArrayList

foreach ($f in $files) {
    $lines = Get-Content -LiteralPath $f.FullName -Encoding UTF8 -ErrorAction SilentlyContinue
    if (-not $lines) { continue }
    for ($i = 0; $i -lt $lines.Count; $i++) {
        $line = $lines[$i].Trim()
        if ($line.Length -lt 2) { continue }
        $ok = $true
        foreach ($t in $terms) {
            if ($line -notmatch [regex]::Escape($t)) { $ok = $false; break }
        }
        if ($ok) {
            [void]$hits.Add([pscustomobject]@{ Path = $f.FullName; Line = $i + 1; Text = $line })
        }
    }
}

# 排序：政策 > 卡片 > 自然 > 其余
function Get-Rank($p) {
    if ($p -match '\\01-政策\\') { return 0 }
    if ($p -match '\\90-卡片\\') { return 1 }
    if ($p -match '\\02-自然\\') { return 2 }
    if ($p -match '\\03-产业\\') { return 3 }
    if ($p -match '\\04-市场\\') { return 4 }
    return 5
}

$sorted = @($hits | Sort-Object @{Expression = { Get-Rank $_.Path } }, @{Expression = { $_.Path } })

Write-Output "查询：$Query    命中 $($hits.Count) 行    库根：$Root"
if ($hits.Count -eq 0) {
    Write-Output "无命中。把词换短，或直接列目录找。"
    exit 0
}

$shown = @($sorted | Select-Object -First $Limit)
foreach ($h in $shown) {
    $rel = $h.Path.Replace($Root, '.').Replace('\', '/')
    Write-Output ("[{0} : {1}] {2}" -f $rel, $h.Line, $h.Text)
}
if ($hits.Count -gt $Limit) {
    Write-Output "……另有 $($hits.Count - $Limit) 行未显示，加 -Limit 查看更多"
}
