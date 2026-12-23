# 扫描库内 md 的 frontmatter，把还没进任何分片台账的文件补登成 _台账\分片\补登.tsv
# 用法：随时可跑；每次合并前跑一次即可保证台账不漏文件
$ErrorActionPreference = 'Stop'
$root = 'D:\Place'

# 已被其他分片登记过的路径
$known = @{}
foreach ($f in Get-ChildItem -LiteralPath (Join-Path $root '_台账\分片') -Filter *.tsv) {
    if ($f.Name -eq '补登.tsv') { continue }
    foreach ($line in Get-Content -LiteralPath $f.FullName -Encoding UTF8) {
        if ([string]::IsNullOrWhiteSpace($line)) { continue }
        $p = $line -split "`t"
        if ($p.Count -lt 13) { continue }
        $known[($p[9].Trim() -replace '/', '\')] = 1
    }
}

function Get-Field($lines, $name) {
    $m = $lines | Where-Object { $_ -match "^$name\s*[:：]" } | Select-Object -First 1
    if (-not $m) { return '' }
    return ($m -replace "^$name\s*[:：]\s*", '').Trim()
}

$out = New-Object System.Collections.Generic.List[string]
$i = 0
$targets = @(Get-ChildItem -LiteralPath (Join-Path $root '01-政策') -Recurse -File -Filter *.md) +
           @(Get-ChildItem -LiteralPath (Join-Path $root '_台账\待核') -Recurse -File -Filter *.md)
foreach ($f in $targets) {
    $rel = $f.FullName.Replace("$root\", '')
    if ($known.ContainsKey($rel)) { continue }
    $lines = Get-Content -LiteralPath $f.FullName -Encoding UTF8 -TotalCount 25
    $i++
    $vals = @(
        $i,
        (Get-Field $lines '层级'),
        (Get-Field $lines '标题'),
        (Get-Field $lines '文号'),
        (Get-Field $lines '发布机关'),
        (Get-Field $lines '发布日期'),
        (Get-Field $lines '有效期至'),
        (Get-Field $lines '是否现行'),
        (Get-Field $lines '关联事项'),
        $rel,
        (Get-Field $lines '来源URL'),
        (Get-Field $lines '抓取日期'),
        '由补登脚本自动登记，frontmatter 原文照录'
    )
    $out.Add((($vals | ForEach-Object { ("$_" -replace "`t", ' ') -replace "`r|`n", ' ' }) -join "`t"))
}
$fp = Join-Path $root '_台账\分片\补登.tsv'
[System.IO.File]::WriteAllLines($fp, $out, (New-Object System.Text.UTF8Encoding($false)))
Write-Host "补登 $i 条 -> $fp"
