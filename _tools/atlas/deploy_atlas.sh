#!/bin/bash
# 图集发布：本地 D:\Place\人类阅读\图集 → 服务器 /data/kb/place/人类阅读/图集
set -e
H=xyh@192.168.2.251
D="/data/kb/place/人类阅读/图集"
L="/d/Place/人类阅读/图集"
# 注意：不再从 figs/ 覆盖 img/（第一部的 webp 是单独重编码过的，尺寸与 figs/ 不同）
ssh $H "mkdir -p $D/img"
shopt -s nullglob
PAGES=("$L"/*.html)
# 公共天气小组件由页面共同引用，随页面一起发布。动态 _wx/now.json 保留服务器端生成的版本。
scp "$L/atlas-weather.js" "$H:$D/" >/dev/null
scp "$L"/img/*.webp "$H:$D/img/" >/dev/null
scp "${PAGES[@]}" "$H:$D/" >/dev/null
echo "上传完成：页面 ${#PAGES[@]} 个，图片 $(ls "$L/img" | wc -l) 张，本地合计 $(du -sh "$L" | cut -f1)"
printf '%-28s -> ' 'atlas-weather.js'
ssh $H "curl -fsS -o /dev/null -w '%{http_code} %{size_download}\n' 'http://127.0.0.1:8099/kb/place/人类阅读/图集/atlas-weather.js'"
fail=0
for f in "${PAGES[@]}"; do
  u="/kb/place/人类阅读/图集/$(basename "$f")"
  printf '%-28s -> ' "$(basename "$f")"
  ssh $H "curl -s -o /dev/null -w '%{http_code} %{size_download}\n' 'http://127.0.0.1:8099$u'"
done
# 抽查每页第一张图
for f in "${PAGES[@]}"; do
  img=$(grep -o 'img/[^"]*\.webp' "$f" | head -1)
  [ -z "$img" ] && continue
  printf '%-28s -> ' "$img"
  ssh $H "curl -s -o /dev/null -w '%{http_code} %{size_download}\n' 'http://127.0.0.1:8099/kb/place/人类阅读/图集/$img'"
done
echo "完"
