import math
print("="*86); print("A. 核你给的数"); print("="*86)
# 9 环：df=8 => n=9, t_cr=1.860, T=1.65
n=9; tcr=1.860; z=1.645
for xb,s in ((0.665,0.30),(0.665,1.20),(0.665,1.21),(0.660,1.20)):
    T = xb/(s/math.sqrt(n))
    print(f"  x̄={xb} s={s} n={n} -> T={T:.3f}   (你报 T=1.65)")
print("  => s=0.30 与 T=1.65 不自洽；s≈1.21 才得 1.65")

print()
print("="*86); print("B. 重建自洽数据：T 取 z 与 t_cr 的中点"); print("="*86)
mid=(z+tcr)/2
print(f"  z=1.645, t_cr(0.95,8)=1.860 -> 中点 {mid:.4f}")
s=1.200
xb=mid*s/math.sqrt(n)
print(f"  取 s={s}, n=9 -> x̄ = {mid}*{s}/3 = {xb:.4f}")
T=xb/(s/math.sqrt(n))
print(f"  校验 T = {T:.4f}")
print(f"  距 z   {(T-z)/z*100:+.1f}%")
print(f"  距 t_cr {(tcr-T)/tcr*100:+.1f}%")
print(f"  结论: T<{tcr} -> 不拒绝 H0 -> 采用【未校正公式族】")
print(f"        若误用 z: T>{z} -> 拒绝 -> 【校正族】-> 50/67 件（你给的）")

print()
print("="*86); print("C. 3 环：Σ=40 -> x"); print("="*86)
S=40
print(f"  x = floor(Σ/2) = floor({S}/2) = {S//2}   <= 终值")
print(f"  题面须写死: Σ 恰为 40 且为偶数 ✓")

print()
print("="*86); print("D. 8 环：ΔT=58.1 K 反推 q'' (Nu_avg=11.24)"); print("="*86)
Nu=11.24; kf=0.598; Dh=2e-4
q=58.1*kf*Nu/Dh
print(f"  kf*Nu = {kf*Nu:.5f}")
print(f"  q'' = 58.1 * {kf*Nu:.5f} / {Dh} = {q:.0f} W/m^2 = {q/1e6:.4f} MW/m^2")
print(f"  校验 ΔT = {q*Dh/(kf*Nu):.3f} K")

print()
print("="*86); print("E. 6 环：n_min=337 的反推"); print("="*86)
for e in (0.05,0.0534,0.055):
    nn=math.ceil(1.96**2*0.25/e**2)
    print(f"  z=1.96, p=0.5, e={e:.4f} -> n_min = ceil({1.96**2*0.25/e**2:.2f}) = {nn}")
print("  => e=5.34% 时 n_min=337 ✓")

print()
print("="*86); print("F. 10 环：C=10.44 元的构造"); print("="*86)
a=0.03; b=0.33; N=337
print(f"  C = {a}*{N} + {b} = {a*N:.2f} + {b} = {a*N+b:.2f} ✓")

print()
print("="*86); print("G. 5 环：间隙检验"); print("="*86)
P=1
print(f"  可行解 Z=31 与 Z=34，间隙 = {34-31} = 3")
print(f"  3p = 3*{P} = {3} -> 3 >= 3 压线合格，但 5 环自报另两个间隙 1.4/0.2 均 <3")
print(f"  => 二维两约束结构撑不起 3p 稳定间隙 -> 降为干扰锚 ✓（你的裁定）")
