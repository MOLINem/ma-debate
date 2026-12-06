import numpy as np
print("="*74); print("覆盖有效的判据：有效独立判断数"); print("="*74)
# 设计效应：N 个相关成员的等效独立数
def neff(n, phi):
    return n/(1+(n-1)*phi)

# 实测参数
B   = 3.8    # 成本倍数（v7 相对单模型）
k   = 3      # 覆盖成员数
phi_same  = 0.60   # 同簇错误相关（实测 phi）
phi_cross = 0.38   # 跨簇错误相关（实测 phi）
s   = 0.262  # 需要>=2学科的题占比（实测）

A = neff(B, phi_same)   # 自洽采样策略
C = neff(k, phi_cross)  # 覆盖策略
print(f"  成本 B={B}, 自洽采样等效独立数 = {A:.4f}")
print(f"  覆盖 k={k}, 等效独立数        = {C:.4f}")
print(f"  覆盖优势 = {C/A:.3f}x  -> {'覆盖略优' if C>A else '覆盖劣于自洽'}")
print(f"  乘上需要多学科的占比 s={s}: 期望净增益量级 ~ {s*(C-A)/A*100:.1f}% 的误差削减")

print()
print("="*74); print("临界条件：phi_same 降到多少，覆盖就不再划算"); print("="*74)
# 解 k/(1+(k-1)phi_cross) = B/(1+(B-1)phi_same)
target = k/(1+(k-1)*phi_cross)
phi_be = (B/target - 1)/(B-1)
print(f"  令两者相等：{target:.4f} = {B}/(1+{B-1:.1f}*phi_same)")
print(f"  解得 phi_same* = {phi_be:.4f}")
print(f"  实测 phi_same = {phi_same} -> {'高于' if phi_same>phi_be else '低于'}临界值")
print(f"  含义：{'>' if phi_same>phi_be else '<'} 临界 => 覆盖{'暂时有效' if phi_same>phi_be else '无效'}")
print()
print("  扫描：如果模型自身错误相关性下降（模型变强/更稳定），覆盖何时失效")
for ph in (0.70,0.60,0.50,0.45,0.439,0.40,0.30,0.20):
    a = neff(B, ph); ok = C>a
    print(f"    phi_same={ph:.3f}  自洽等效={a:.4f}  覆盖={'有效' if ok else '无效'}")

print()
print("="*74); print("另一个轴：成本倍数 B 的影响"); print("="*74)
for b in (1.5,2.0,3.8,6.0,10.0,20.0):
    a = neff(b, phi_same)
    print(f"    B={b:5.1f}  自洽等效={a:.4f}  覆盖{'有效' if C>a else '无效'}  ({C/a:.3f}x)")

print()
print("="*74); print("第三轴：需要多学科的占比 s"); print("="*74)
for ss in (0.05,0.26,0.50,0.80,1.00):
    print(f"    s={ss:.2f}  净增益量级 ~ {ss*(C-A):+.4f} 等效判断数")
