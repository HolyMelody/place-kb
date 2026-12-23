# 合并数据台账：读 6 个分片 tsv + 扫 02/03/04/05 的 md frontmatter，产出 _台账\数据台账.tsv
# 用法：& 'D:\Place\_台账\合并数据台账.ps1'
$ErrorActionPreference = 'Stop'
$root = 'D:\Place'
$shards = @('自然-气象','自然-地形水系','产业-水果','产业-畜牧其他','市场','行政')
$rows = New-Object System.Collections.Generic.List[object]
$seen = @{}
$warn = New-Object System.Collections.Generic.List[string]

foreach($s in $shards){
  $p = Join-Path $root ('_台账\分片\' + $s + '.tsv')
  if(-not (Test-Path -LiteralPath $p)){ $warn.Add('缺分片: ' + $s + '.tsv'); continue }
  $n = 0
  foreach($line in (Get-Content -LiteralPath $p -Encoding UTF8)){
    if([string]::IsNullOrWhiteSpace($line)){ continue }
    $c = $line.Split([char]9)
    if($c.Count -lt 8){ $warn.Add(('列数不足({0}): {1} :: {2}' -f $c.Count, $s, $line)); continue }
    $local = $c[5].Trim() -replace '/', '\'
    if($seen.ContainsKey($local)){ $warn.Add('路径重复: ' + $local); continue }
    $seen[$local] = $true
    $rows.Add([pscustomobject]@{
      分区 = if($c[1].Trim()){$c[1].Trim()}else{$s}
      标题 = $c[2].Trim(); 数据年份 = $c[3].Trim(); 统计口径 = $c[4].Trim()
      本地文件 = $local; 来源URL = $c[6].Trim(); 备注 = $c[7].Trim()
      数据日期 = ''; 单位 = ''; 取数日 = ''; 有效期 = ''
      # 台账外部字段
    })
    $n++
  }
  '分片 {0}: 收入 {1} 条' -f $s, $n
}

# 从文件 frontmatter 补 数据年份/统计口径/单位/取数日/有效期/来源URL，并校验
foreach($r in $rows){
  $f = Join-Path $root $r.本地文件
  if(-not (Test-Path -LiteralPath $f)){ $warn.Add('文件不存在: ' + $r.本地文件); continue }
  $fm = @{}
  $in = $false
  foreach($l in (Get-Content -LiteralPath $f -Encoding UTF8 -TotalCount 40)){
    if($l -eq '---'){ if($in){break} else {$in=$true; continue} }
    if($in -and $l -match '^([^:]+):\s*(.*)$'){ $fm[$Matches[1].Trim()] = $Matches[2].Trim() }
  }
  foreach($kv in @(@('数据年份','数据年份'), @('统计口径','统计口径'), @('单位','单位'), @('取数日','取数日'), @('有效期','有效期'))){
    if($fm.ContainsKey($kv[0]) -and $fm[$kv[0]]){ $r.($kv[1]) = $fm[$kv[0]] }
  }
  if($fm.ContainsKey('来源URL') -and $fm['来源URL']){ $r.来源URL = $fm['来源URL'] }
  foreach($need in @('数据年份','统计口径','来源URL')){
    if(-not $r.$need){ $warn.Add(('三要素缺【{0}】: {1}' -f $need, $r.本地文件)) }
  }
}

# 扫目录，找未登记文件
$dirs = @('02-自然\气象','02-自然\地形水系','03-产业\水果','03-产业\畜牧','03-产业\其他','04-市场\报价','04-市场\收购商','05-行政\区划','05-行政\办事流程')
foreach($d in $dirs){
  $dp = Join-Path $root $d
  if(-not (Test-Path -LiteralPath $dp)){ continue }
  foreach($f in (Get-ChildItem -LiteralPath $dp -Filter *.md -File)){
    $rel = ($d + '\' + $f.Name)
    if(-not $seen.ContainsKey($rel)){ $warn.Add('盘上有但台账没有: ' + $rel) }
  }
}

$i = 0
$out = foreach($r in $rows){
  $i++
  [pscustomobject][ordered]@{
    序号 = $i; 分区 = $r.分区; 标题 = $r.标题; 数据年份 = $r.数据年份; 统计口径 = $r.统计口径
    单位 = $r.单位; 本地文件 = $r.本地文件; 来源URL = $r.来源URL; 取数日 = $r.取数日; 有效期 = $r.有效期; 备注 = $r.备注
  }
}
$out | Export-Csv -LiteralPath (Join-Path $root '_台账\数据台账.tsv') -Delimiter ([char]9) -NoTypeInformation -Encoding UTF8
'合并完成：{0} 条 -> D:\Place\_台账\数据台账.tsv' -f $i
if($warn.Count){
  '--- 警告 {0} 条 ---' -f $warn.Count
  $warn | ForEach-Object { '  ' + $_ }
} else { '无警告' }
