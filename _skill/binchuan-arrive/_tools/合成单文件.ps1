# 合成单文件版：把 SKILL.md 总纲 + references/*.md 拼成一份可转发的自包含文件
# 用法：pwsh -File 合成单文件.ps1
# 产出：单文件版.md、单文件版.html（与本脚本同级的上一级目录）

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$skill = Join-Path $root 'SKILL.md'
$refDir = Join-Path $root 'references'

if (-not (Test-Path -LiteralPath $skill)) { throw "找不到 $skill" }

# ---- 1. 读总纲，去掉 YAML frontmatter ----
$head = [System.IO.File]::ReadAllText($skill, [System.Text.Encoding]::UTF8)
if ($head -match '(?s)^---\r?\n.*?\r?\n---\r?\n') {
    $head = $head.Substring($Matches[0].Length)
}

# ---- 2. 按编号顺序拼分册 ----
$parts = New-Object System.Collections.Generic.List[string]
$parts.Add($head.TrimEnd())

# 目录
$refs = Get-ChildItem -LiteralPath $refDir -Filter '*.md' | Sort-Object Name
$toc = New-Object System.Collections.Generic.List[string]
$toc.Add("## 分册目录`n")
foreach ($f in $refs) {
    $first = (Get-Content -LiteralPath $f.FullName -TotalCount 1 -Encoding UTF8) -replace '^#\s*', ''
    $toc.Add("- $first")
}
$parts.Add(($toc -join "`n"))

foreach ($f in $refs) {
    $body = [System.IO.File]::ReadAllText($f.FullName, [System.Text.Encoding]::UTF8).TrimEnd()
    $parts.Add($body)
}

$md = ($parts -join "`n`n---`n`n")
$md += "`n`n---`n`n本文件由 `_tools/合成单文件.ps1` 从 SKILL.md 与 references/ 自动生成，勿手改；改动请改分册后重跑脚本。`n"

$outMd = Join-Path $root '单文件版.md'
[System.IO.File]::WriteAllText($outMd, $md, (New-Object System.Text.UTF8Encoding($false)))

# ---- 3. 极简 Markdown -> HTML（够用于本 skill 的语法：标题/表格/列表/段落/引用/加粗/粗体/行内码）----
function Convert-Inline([string]$s) {
    $s = [System.Web.HttpUtility]::HtmlEncode($s)
    $s = [regex]::Replace($s, '\*\*(.+?)\*\*', '<b>$1</b>')
    $s = [regex]::Replace($s, '`(.+?)`', '<code>$1</code>')
    return $s
}

Add-Type -AssemblyName System.Web
$lines = $md -split "`r?`n"
$sb = New-Object System.Text.StringBuilder
$inTable = $false
$inList = $false
$i = 0
while ($i -lt $lines.Count) {
    $ln = $lines[$i]
    if ($ln -match '^\s*$') {
        if ($inList) { [void]$sb.AppendLine('</ul>'); $inList = $false }
        if ($inTable) { [void]$sb.AppendLine('</table>'); $inTable = $false }
        $i++; continue
    }
    if ($ln -match '^\s*---\s*$') {
        [void]$sb.AppendLine('<hr/>'); $i++; continue
    }
    if ($ln -match '^(#{1,4})\s+(.*)$') {
        if ($inList) { [void]$sb.AppendLine('</ul>'); $inList = $false }
        if ($inTable) { [void]$sb.AppendLine('</table>'); $inTable = $false }
        $lvl = $Matches[1].Length
        [void]$sb.AppendLine("<h$lvl>" + (Convert-Inline $Matches[2]) + "</h$lvl>")
        $i++; continue
    }
    if ($ln -match '^\|' -and -not $inTable) {
        if ($inList) { [void]$sb.AppendLine('</ul>'); $inList = $false }
        # 收集整张表
        $rows = New-Object System.Collections.Generic.List[string]
        while ($i -lt $lines.Count -and $lines[$i] -match '^\|') { $rows.Add($lines[$i]); $i++ }
        $out = New-Object System.Collections.Generic.List[string]
        $out.Add('<table>')
        $isHead = $true
        foreach ($r in $rows) {
            if ($r -match '^\|[\s:\-\|]+\|?\s*$') { $isHead = $false; continue }
            $cells = $r.Trim().Trim('|') -split '\|'
            $tag = if ($isHead) { 'th' } else { 'td' }
            $out.Add('<tr>' + (($cells | ForEach-Object { "<$tag>" + (Convert-Inline $_.Trim()) + "</$tag>" }) -join '') + '</tr>')
        }
        $out.Add('</table>')
        [void]$sb.AppendLine(($out -join "`n"))
        $inTable = $false
        continue
    }
    if ($ln -match '^\s*[-*]\s+(.*)$') {
        if (-not $inList) { [void]$sb.AppendLine('<ul>'); $inList = $true }
        [void]$sb.AppendLine('<li>' + (Convert-Inline $Matches[1]) + '</li>')
        $i++; continue
    }
    if ($ln -match '^\s*\d+\.\s+(.*)$') {
        if (-not $inList) { [void]$sb.AppendLine('<ol>'); $inList = $true }
        [void]$sb.AppendLine('<li>' + (Convert-Inline $Matches[1]) + '</li>')
        $i++; continue
    }
    if ($inList) { [void]$sb.AppendLine('</ul>'); $inList = $false }
    if ($ln -match '^>\s?(.*)$') {
        [void]$sb.AppendLine('<blockquote>' + (Convert-Inline $Matches[1]) + '</blockquote>')
        $i++; continue
    }
    [void]$sb.AppendLine('<p>' + (Convert-Inline $ln) + '</p>')
    $i++
}
if ($inList) { [void]$sb.AppendLine('</ul>') }

$css = @'
body{max-width:960px;margin:0 auto;padding:24px 18px 80px;font:16px/1.75 -apple-system,"Segoe UI","Microsoft YaHei",sans-serif;color:#1c1c1e;background:#fdfcfb}
h1{font-size:26px;border-bottom:2px solid #d9c7a3;padding-bottom:10px;margin-top:40px}
h2{font-size:21px;margin-top:34px;color:#3d2f1c}
h3{font-size:17px;margin-top:26px;color:#5a4632}
h4{font-size:15px;color:#6b5640}
table{border-collapse:collapse;width:100%;margin:14px 0;font-size:14.5px;display:block;overflow-x:auto;white-space:nowrap}
th,td{border:1px solid #ded6c8;padding:7px 10px;text-align:left;vertical-align:top}
th{background:#f3ede2;font-weight:600}
tr:nth-child(even) td{background:#faf8f4}
code{background:#f0ebe2;padding:1px 5px;border-radius:3px;font-size:14px}
blockquote{border-left:3px solid #d9c7a3;margin:12px 0;padding:6px 14px;color:#5a4632;background:#faf7f0}
hr{border:0;border-top:1px dashed #d9c7a3;margin:36px 0}
ul,ol{padding-left:24px}
li{margin:5px 0}
@media(max-width:520px){body{font-size:15px;padding:16px 12px 60px}h1{font-size:22px}h2{font-size:19px}}
'@

$html = @"
<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>宾川落地指南（单文件版）</title>
<style>$css</style>
</head>
<body>
$($sb.ToString())
</body>
</html>
"@

$outHtml = Join-Path $root '单文件版.html'
[System.IO.File]::WriteAllText($outHtml, $html, (New-Object System.Text.UTF8Encoding($false)))

"OK  $outMd  $((Get-Item -LiteralPath $outMd).Length) B"
"OK  $outHtml  $((Get-Item -LiteralPath $outHtml).Length) B"
