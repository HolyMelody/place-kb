#!/bin/bash
ssh xyh@192.168.2.251 'ls /data/kb/place/; echo "--- 人类阅读"; ls /data/kb/place/人类阅读/; echo "--- 图集"; ls /data/kb/place/人类阅读/图集/'
echo "=== 站点根"
ssh xyh@192.168.2.251 'ls /data/kb/ | head; echo; grep -l "图集" -r /data/kb/*.html 2>/dev/null | head'
