p=r"D:\Place\_tools\lidar\report\点云地形报告.html"
s=open(p,encoding="utf-8").read()
s=s.replace('<img src="assets/hero.png" alt="1 米地面模型，带晕渲与等高线">','<img src="assets/map.png" alt="1 米地面模型：高程着色 + 多方位晕渲 + 等高线 + 比例尺">')
s=s.replace('<img src="assets/slope.png" alt="坡度五级图">','<img src="assets/slope_map.png" alt="坡度五级图（无标题版）">')
s=s.replace('拖动滑块或下面的滑条。左边是 1 米网格，右边是重采样到约 30 米（相当于公开 DEM 的量级）。等高线保留，微地形消失。',
            '拖动滑块或下面的滑条。左边是 1 米网格，右边重采样到约 30 米（公开 DEM 的量级）。两张图同范围、同色带、同光照，只改网格尺寸。')
open(p,"w",encoding="utf-8").write(s); print("html ok")
