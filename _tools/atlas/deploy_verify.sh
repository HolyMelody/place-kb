#!/usr/bin/env bash
# 逐页核对所有图片引用在服务器上返回 200
B="http://127.0.0.1:8099/kb/place/%E4%BA%BA%E7%B1%BB%E9%98%85%E8%AF%BB/%E5%9B%BE%E9%9B%86"
cd /d/Place/人类阅读/图集 || exit 1
bad=0; n=0
for h in *.html; do
  for src in $(grep -o 'src="img/[^"]*"' "$h" | sed 's/src="//;s/"$//'); do
    n=$((n+1))
    code=$(ssh xyh@192.168.2.251 "curl -s -o /dev/null -w '%{http_code}' '$B/$src'")
    [ "$code" = "200" ] || { echo "BAD $h -> $src ($code)"; bad=$((bad+1)); }
  done
done
echo "图片引用 $n 个，非200 $bad 个"
ssh xyh@192.168.2.251 "ls /data/kb/place/人类阅读/图集/img | wc -l; ls /data/kb/place/人类阅读/图集/*.html | wc -l"
