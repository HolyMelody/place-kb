# 体检：检查 skill 结构是否完整、单文件版是否过期、路由是否指向不存在的分册
# 用法：pwsh -File 体检.ps1
# 退出码：0 全过；1 有问题

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$skillPath = Join-Path $root 'SKILL.md'
$refDir = Join-Path $root 'references'
$problems = New-Object System.Collections.Generic.List[string]
$checks = New-Object System.Collections.Generic.List[string]

# 1. 总纲存在且有 frontmatter
if (-not (Test-Path -LiteralPath $skillPath)) { $problems.Add('缺 SKILL.md') }
else {
    $sk = [IO.File]::ReadAllText($skillPath, [Text.Encoding]::UTF8)
    if ($sk -notmatch '(?s)^---\r?\n(.+?)\r?\n---') { $problems.Add('SKILL.md 缺 YAML frontmatter') }
    else {
        $fm = $Matches[1]
        if ($fm -notmatch '(?m)^name:\s*binchuan-arrive\s*$') { $problems.Add('frontmatter 的 name 不是 binchuan-arrive') }
        if ($fm -notmatch '(?m)^description:\s*\S') { $problems.Add('frontmatter 缺 description（会被路由漏掉）') }
    }
    $checks.Add("总纲 $(($sk.Length)) 字符")
}

# 2. 路由表里出现的 references/xx.md 必须真实存在
if (Test-Path -LiteralPath $skillPath) {
    $cited = [regex]::Matches($sk, 'references/([0-9]{2}-[^\s`）\)]+\.md)') | ForEach-Object { $_.Groups[1].Value } | Sort-Object -Unique
    foreach ($c in $cited) {
        if (-not (Test-Path -LiteralPath (Join-Path $refDir $c))) { $problems.Add("路由表引用了不存在的分册：$c") }
    }
    $checks.Add("路由引用分册 $($cited.Count) 个")
    # 反向：分册必须有编号前缀
    if (Test-Path -LiteralPath $refDir) {
        $files = Get-ChildItem -LiteralPath $refDir -Filter '*.md' | Sort-Object Name
        foreach ($f in $files) {
            if ($f.Name -notmatch '^\d{2}-') { $problems.Add("分册命名不合规（应 NN-名称.md）：$($f.Name)") }
            $first = Get-Content -LiteralPath $f.FullName -TotalCount 1 -Encoding UTF8
            if ($first -notmatch '^#\s+\S') { $problems.Add("分册首行不是 H1 标题：$($f.Name)") }
            if (-not $sk.Contains($f.Name)) { $problems.Add("分册未被总纲路由表提及：$($f.Name)") }
        }
        # 编号连续
        $nums = $files | ForEach-Object { [int]($_.Name.Substring(0,2)) } | Sort-Object
        if ($nums.Count -gt 0 -and $nums[0] -ne 1) { $problems.Add('分册编号不从 01 起') }
        for ($i = 1; $i -lt $nums.Count; $i++) { if ($nums[$i] -ne $nums[$i-1] + 1) { $problems.Add("分册编号不连续：$($nums[$i-1]) -> $($nums[$i])") } }
        $checks.Add("分册 $($files.Count) 份，合计 $((($files | Measure-Object Length -Sum).Sum)) B")
    } else { $problems.Add('缺 references 目录') }
}

# 3. 单文件版是否比所有源文件新
$single = Join-Path $root '单文件版.md'
if (-not (Test-Path -LiteralPath $single)) { $problems.Add('缺 单文件版.md（跑 _tools/合成单文件.ps1）') }
else {
    $st = (Get-Item -LiteralPath $single).LastWriteTime
    $src = @(Get-Item -LiteralPath $skillPath) + @(Get-ChildItem -LiteralPath $refDir -Filter '*.md')
    $newer = $src | Where-Object { $_.LastWriteTime -gt $st }
    if ($newer) { $problems.Add("单文件版已过期，需重跑合成脚本（源更新：$(($newer.Name) -join '、')）") }
    else { $checks.Add("单文件版最新（$((Get-Item $single).Length) B）") }
}

# 4. 编码与外部依赖
foreach ($f in @($single, (Join-Path $root '单文件版.html')) | Where-Object { Test-Path -LiteralPath $_ }) {
    $b = [IO.File]::ReadAllBytes($f)
    if ($b.Length -ge 3 -and $b[0] -eq 239 -and $b[1] -eq 187 -and $b[2] -eq 191) { $problems.Add("有 BOM：$(Split-Path -Leaf $f)") }
    $txt = [IO.File]::ReadAllText($f, [Text.Encoding]::UTF8)
    $ext = [regex]::Matches($txt, 'https?://').Count
    if ($ext -gt 0) { $problems.Add("单文件版含外部链接 $ext 处，离线会断：$(Split-Path -Leaf $f)") }
}
$checks.Add('编码与外链检查完成')

Write-Host '--- 已检查 ---'
$checks | ForEach-Object { Write-Host "  ok  $_" }
if ($problems.Count -eq 0) { Write-Host '结论：全过' ; exit 0 }
Write-Host '--- 问题 ---'
$problems | ForEach-Object { Write-Host "  !!  $_" }
exit 1
