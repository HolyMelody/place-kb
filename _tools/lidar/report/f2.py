p=r"D:\Place\_tools\lidar\report\点云地形报告.html"
s=open(p,encoding="utf-8").read()
s=s.replace("· 制图：<code>atlas2.py</code>","· 制图：<code>atlas5.py</code>（地图/坡度）与 <code>atlas3.py</code>（对比）")
open(p,"w",encoding="utf-8").write(s); print("ok")
