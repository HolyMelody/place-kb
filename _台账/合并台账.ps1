# 合并 _台账\分片\*.tsv 到 _台账\政策台账.tsv
# 规则：跳过表头行与空行；按「层级+标题+文号」去重（同一条被两个代理各收一次只留一条，
#       层级不同则视为不同文件全保留）；重新连续编号；输出 UTF-8 BOM，便于 Excel 直接打开。
$ErrorActionPreference = 'Stop'
$root = 'D:\Place\_台账'
$cols = 13
$header = @('序号','层级','标题','文号','发布机关','发布日期','有效期至','是否现行','关联事项','本地文件','来源URL','核验日期','备注')

$rows = New-Object System.Collections.Generic.List[object]
$seen = @{}
$bad  = New-Object System.Collections.Generic.List[string]

# 演变-引用.tsv 是演变卡的引用登记（含大量未入库条目），不进总台账
foreach ($f in Get-ChildItem -LiteralPath (Join-Path $root '分片') -Filter *.tsv | Where-Object { $_.Name -notlike '*演变-引用*' } | Sort-Object Name) {
    $lines = Get-Content -LiteralPath $f.FullName -Encoding UTF8
    $n = 0
    foreach ($line in $lines) {
        if ([string]::IsNullOrWhiteSpace($line)) { continue }
        if ($line -match '^\s*序号\s*\t') { continue }          # 表头
        $p = $line -split "`t"
        if ($p.Count -lt $cols) {
            $bad.Add("$($f.Name):列数 $($p.Count) < 13 -> $line")
            continue
        }
        $obj = [pscustomobject]@{
            层级 = $p[1].Trim(); 标题 = $p[2].Trim(); 文号 = $p[3].Trim()
            发布机关 = $p[4].Trim(); 发布日期 = $p[5].Trim(); 有效期至 = $p[6].Trim()
            是否现行 = $p[7].Trim(); 关联事项 = $p[8].Trim(); 本地文件 = ($p[9].Trim() -replace '/', '\')
            来源URL = $p[10].Trim(); 核验日期 = $p[11].Trim(); 备注 = $p[12].Trim()
        }
        $key = "$($obj.层级)|$($obj.标题)|$($obj.文号)"
        # 层级规范化：现行性由「是否现行」列承担，层级只留四级 + 国家
        $obj.层级 = ($obj.层级 -replace '（待核）|（历史）|\(待核\)|\(历史\)', '').Trim()
        # 日期规范化：抓不到原文日期统一写「未载明」
        if ($obj.发布日期 -match '未取得') { $obj.发布日期 = '未载明' }
        if ($obj.有效期至 -match '未取得') { $obj.有效期至 = '未载明' }
        # 路径统一用反斜杠，否则同一文件会被当成两个
        $obj.本地文件 = $obj.本地文件 -replace '/', '\'
        if ($seen.ContainsKey($key)) { continue }
        $seen[$key] = 1
        $seen["PATH|$($obj.本地文件)"] = 1
        $rows.Add($obj)
        $n++
    }
    Write-Host ("{0,-22} 收入 {1} 条" -f $f.Name, $n)
}

# 追加：演变-引用.tsv 里已实际入库（本地文件指向 01-政策\）的条目
$ref = Join-Path $root '分片\演变-引用.tsv'
if (Test-Path -LiteralPath $ref) {
    $n = 0
    foreach ($line in Get-Content -LiteralPath $ref -Encoding UTF8) {
        if ([string]::IsNullOrWhiteSpace($line)) { continue }
        if ($line -match '^\s*序号\s*\t') { continue }
        $p = $line -split "`t"
        if ($p.Count -lt $cols) { $bad.Add("演变-引用:列数 $($p.Count) -> $line"); continue }
        if ($p[9] -notlike '01-政策\*' -and $p[9] -notlike '_台账\待核\*') { continue }
        if ($seen.ContainsKey("PATH|$($p[9])")) { continue }
        $seen["PATH|$($p[9])"] = 1
        $rows.Add([pscustomobject]@{
            层级 = ($p[1].Trim() -replace '（待核）|（历史）', ''); 标题 = $p[2].Trim(); 文号 = $p[3].Trim()
            发布机关 = $p[4].Trim(); 发布日期 = $p[5].Trim(); 有效期至 = $p[6].Trim()
            是否现行 = $p[7].Trim(); 关联事项 = $p[8].Trim(); 本地文件 = ($p[9].Trim() -replace '/', '\')
            来源URL = $p[10].Trim(); 核验日期 = $p[11].Trim(); 备注 = $p[12].Trim()
        })
        $n++
    }
    Write-Host ("{0,-22} 收入 {1} 条" -f '演变-引用(已入库)', $n)
}

$out = New-Object System.Collections.Generic.List[string]
$out.Add(($header -join "`t"))
$i = 0
foreach ($r in $rows) {
    $i++
    $vals = @($i, $r.层级, $r.标题, $r.文号, $r.发布机关, $r.发布日期, $r.有效期至,
              $r.是否现行, $r.关联事项, $r.本地文件, $r.来源URL, $r.核验日期, $r.备注)
    $out.Add((($vals | ForEach-Object { ("$_" -replace "`t", ' ') -replace "`r|`n", ' ' }) -join "`t"))
}
$target = Join-Path $root '政策台账.tsv'
[System.IO.File]::WriteAllLines($target, $out, (New-Object System.Text.UTF8Encoding($true)))
Write-Host "合并完成：$i 条 -> $target"
if ($bad.Count) { Write-Host "格式异常行："; $bad | ForEach-Object { Write-Host "  $_" } }
