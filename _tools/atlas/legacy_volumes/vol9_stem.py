# -*- coding: utf-8 -*-
"""干流纵剖面端到端重算 v2：stem 数组自下游向上游，先反转到“河源→出口”，单位统一为‰"""
import json
import numpy as np
V = r"C:\tmp\geo\vol3"
M = json.load(open(V + r"\risk30_meta.json", encoding="utf-8"))
D = np.load(V + r"\watershed30.npz")
dem = D["dem"].astype(float); stem = D["stem"][::-1]
NY, NX = dem.shape
SX, SY = M["sx_m"], M["sy_m"]
i = stem // NX; j = stem % NX
z = dem[i, j]
step = np.hypot(np.diff(i) * SY, np.diff(j) * SX) / 1000.0
cum = np.concatenate([[0], np.cumsum(step)])
L = cum[-1]; drop_total = z[0] - z[-1]
print(f"河源 {z[0]:.0f} m → 出口 {z[-1]:.0f} m，链长 {L:.2f} km，落差 {drop_total:.0f} m，"
      f"端到端 {drop_total/(L*1000)*1000:.1f}‰")
segs = []
for a in np.arange(0, L, 5.0):
    b = min(a + 5.0, L)
    m = (cum >= a) & (cum <= b)
    if m.sum() < 2:
        continue
    zz = z[m]; cc = cum[m]
    drop = zz[0] - zz[-1]
    sl = drop / ((cc[-1] - cc[0]) * 1000) * 1000
    segs.append((round(float(a), 1), round(float(b), 1), round(float(zz[0]), 0), round(float(zz[-1]), 0),
                 round(float(drop), 0), round(float(sl), 1)))
    print(f"  {a:5.1f}—{b:5.1f} km  z {zz[0]:6.0f}→{zz[-1]:6.0f}  落差 {drop:5.0f} m  比降 {sl:6.1f}‰")
# 坝区界：以落差 350 m 为界（第三部口径）
k = int(np.argmin(np.abs(z - (z[-1] + 350))))
up_len, up_drop = cum[k], z[0] - z[k]
do_len, do_drop = L - cum[k], z[k] - z[-1]
print(f"\n山区段（河源→{cum[k]:.2f} km，{z[0]:.0f}→{z[k]:.0f} m）：{up_len:.2f} km / {up_drop:.0f} m / "
      f"{up_drop/(up_len*1000)*1000:.1f}‰")
print(f"坝区段（{cum[k]:.2f}→{L:.2f} km，{z[k]:.0f}→{z[-1]:.0f} m）：{do_len:.2f} km / {do_drop:.0f} m / "
      f"{do_drop/(do_len*1000)*1000:.1f}‰")
seg = np.diff(z) / (step * 1000) * 1000
kmax = int(np.argmax(np.abs(seg)))
print(f"最陡单段 {cum[kmax]:.1f}—{cum[kmax+1]:.1f} km，{seg[kmax]:.0f}‰")
json.dump(dict(len_km=round(float(L), 2), z_top=round(float(z[0]), 0), z_bot=round(float(z[-1]), 0),
               drop_m=round(float(drop_total), 0), mean_pmille=round(float(drop_total/(L*1000)*1000), 1),
               upper_len_km=round(float(up_len), 2), upper_drop_m=round(float(up_drop), 0),
               upper_pmille=round(float(up_drop/(up_len*1000)*1000), 1),
               lower_len_km=round(float(do_len), 2), lower_drop_m=round(float(do_drop), 0),
               lower_pmille=round(float(do_drop/(do_len*1000)*1000), 1),
               segments=[dict(a=s[0], b=s[1], z0=s[2], z1=s[3], drop=s[4], pmille=s[5]) for s in segs],
               steepest_pmille=int(seg[kmax]), steepest_at_km=round(float(cum[kmax]), 1)),
          open(r"C:\tmp\geo\vol9\stem9.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("saved")
