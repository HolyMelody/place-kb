<#
fix-ledger-schema.ps1 —— 把台账里挤在一列的"什么状态"拆成两列

问题：原表头只有"是否现行"，但实际塞了两类完全不同的东西——
  A) 效力状态：这条文件现在还有没有效（现行 / 已废止 / 已到期）
  B) 核实状态：这份原文我们拿到没有（已核原文 / 无文号 / 未取到原文）
混在一列的直接后果：34 条标"待核"的，没人知道它们到底是不是现行。
统计里"现行 46 条"就严重低估了实际可用文件数。

拆法：
  原值 现行 / 已废止 / 已到期 / 现行（部分废止） → 效力状态=原值，核实状态=已核原文
  原值 待核 + 文号含"未取得"                    → 效力状态=未定，核实状态=无文号待核
  原值 待核 + 其他                               → 效力状态=未定，核实状态=未取到原文

幂等：表头里已有"效力状态"就直接退出，不会重复处理。
运行前自动备份到 _台账\_bak\。
#>
param([switch]$DryRun)

$root = Split-Path -Parent $PSScriptRoot
$tsv = Join-Path $root '_台账\政策台账.tsv'
if (-not (Test-Path -LiteralPath $tsv)) { Write-Output "找不到台账：$tsv"; exit 1 }

$raw = Get-Content -LiteralPath $tsv -Encoding UTF8
$header = $raw[0] -split "`t"
if ($header -contains '效力状态') {
    Write-Output "已是两列结构，无需处理。"
    exit 0
}
if (-not ($header -contains '是否现行')) {
    Write-Output "表头里没有'是否现行'列，结构不认识，停止。"
    Write-Output ("实际表头: " + ($header -join ' | '))
    exit 1
}

$idxStatus = [Array]::IndexOf($header, '是否现行')
$newHeader = @()
foreach ($h in $header) {
    if ($h -eq '是否现行') { $newHeader += '效力状态'; $newHeader += '核实状态' }
    else { $newHeader += $h }
}

$out = New-Object System.Collections.ArrayList
[void]$out.Add(($newHeader -join "`t"))

$stat = @{}
foreach ($line in ($raw | Select-Object -Skip 1)) {
    if ([string]::IsNullOrWhiteSpace($line)) { continue }
    $f = $line -split "`t"
    if ($f.Count -lt $header.Count) { $f += @('') * ($header.Count - $f.Count) }

    $old = $f[$idxStatus].Trim()
    $wenhao = $f[[Array]::IndexOf($header, '文号')]

    switch -Regex ($old) {
        '^现行$|^已废止$|^已到期$|^现行（部分废止）$|^部分废止$' {
            $eff = $old; $ver = '已核原文'
        }
        '^待核$' {
            $eff = '未定'
            if ($wenhao -match '未取得') { $ver = '无文号待核' } else { $ver = '未取到原文' }
        }
        default {
            $eff = if ($old) { $old } else { '未定' }
            $ver = '未标'
        }
    }
    $stat["$eff / $ver"] = 1 + ($stat["$eff / $ver"] -as [int])

    $newRow = New-Object System.Collections.ArrayList
    for ($i = 0; $i -lt $header.Count; $i++) {
        if ($i -eq $idxStatus) { [void]$newRow.Add($eff); [void]$newRow.Add($ver) }
        else { [void]$newRow.Add($f[$i]) }
    }
    [void]$out.Add(($newRow -join "`t"))
}

Write-Output "拆分结果："
$stat.GetEnumerator() | Sort-Object Value -Descending | ForEach-Object { "  {0,-22} {1}" -f $_.Key, $_.Value }
Write-Output ("总行数: " + ($out.Count - 1))

if ($DryRun) { Write-Output "`n[DryRun] 未写入。"; exit 0 }

$bakDir = Join-Path $root '_台账\_bak'
New-Item -ItemType Directory -Path $bakDir -Force | Out-Null
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
Copy-Item -LiteralPath $tsv -Destination (Join-Path $bakDir "政策台账.tsv.bak-$stamp") -Force

$enc = New-Object System.Text.UTF8Encoding($false)
[System.IO.File]::WriteAllText($tsv, (($out -join "`r`n") + "`r`n"), $enc)
Write-Output "`n已写入。备份：_台账\_bak\政策台账.tsv.bak-$stamp"
