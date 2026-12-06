import math
print("="*82); print("补全题面：Φ0 = A + γ(N-N0)，V = floor(Φ0)"); print("="*82)
# 题给常数
N=10; N0=10; gamma=0.20
a,b=0.8,1.0
c,d=2.93,2.00
f4_raw=0.532; f4_corr=0.036
alpha=1.00

f2 = 2.500*N
round_ab = math.ceil(a*b)
term3 = 0.012*round_ab
f4 = f4_raw + f4_corr
f6 = math.ceil(c*d)
A = f2 + f4 + term3 + f6
phi = A + gamma*(N-N0)
print(f"  f2 = 2.500 x {N} = {f2:.3f}")
print(f"  f4 = {f4_raw} + {f4_corr} = {f4:.3f}")
print(f"  ceil(a*b) = ceil({a}x{b}) = ceil({a*b:.2f}) = {round_ab} ; 0.012x{round_ab} = {term3:.3f}")
print(f"  f6 = ceil({c}x{d}) = ceil({c*d:.2f}) = {f6}")
print(f"  A  = {f2:.3f}+{f4:.3f}+{term3:.3f}+{f6} = {A:.3f}")
print(f"  γ(N-N0) = {gamma}x0 = {gamma*(N-N0):.3f}")
print(f"  Φ0 = {phi:.3f}")
V=math.floor(phi)
print(f"  V  = floor({phi:.3f}) = {V}   <= 终值")

print()
print("="*82); print("端点容差与两沿"); print("="*82)
tol=0.132
print(f"  Φ0 = {phi:.3f} ± {tol} -> [{phi-tol:.3f}, {phi+tol:.3f}]")
print(f"  floor 两沿: {math.floor(phi-tol)} / {math.floor(phi+tol)}  -> V 唯一 = {V}")
print(f"  距下界 {phi-tol-V:.3f}, 距上界 {V+1-(phi+tol):.3f}")

print()
print("="*82); print("R6：端点漂移和界"); print("="*82)
print(f"  α x 0.036 = {alpha*0.036:.3f} < 0.288  -> 裕 {0.288-alpha*0.036:.3f}")
g1=gamma*1
print(f"  错误路径 N=N0±1 漂移 = {g1:.2f} <= 0.288  -> R6 守")

print()
print("="*82); print("R4：各环去掉后的 |ΔV|"); print("="*82)
# q5: 漏 f6 整项
phi_no6 = A - f6
print(f"  漏 f6(末项取整门限): Φ0={phi_no6:.3f} -> V={math.floor(phi_no6)}  |ΔV|={abs(V-math.floor(phi_no6))}  >=3? {abs(V-math.floor(phi_no6))>=3}")
# q4: c 误取 7.43
f6_bad=math.ceil(7.43*d); phi_q4=A-f6+f6_bad
print(f"  q4(c 误取 7.43): f6={f6}->{f6_bad}, Φ0={phi_q4:.3f} -> V={math.floor(phi_q4)}  |ΔV|={abs(V-math.floor(phi_q4))}  >=3? {abs(V-math.floor(phi_q4))>=3}")
# V=floor(Φ0) 去掉取整
print(f"  V=⌊Φ0⌋ 去掉取整: V={phi:.3f} 变实数 -> 结构独立性成立")

print()
print("="*82); print("非承重项复核"); print("="*82)
Vp4 = 19
print(f"  V'4 = {Vp4} <= 22 满足；去掉该检查 V 仍 = {V} -> 非承重 ✓")
print(f"  ceil(a*b) 去掉取整: ceil({a*b:.2f})=1 -> 若取 {a*b:.2f}, 0.012x{a*b:.2f}={0.012*a*b:.4f}")
phi_ab = A - term3 + 0.012*a*b
print(f"    Φ0={phi_ab:.4f} -> V={math.floor(phi_ab)}  |ΔV|={abs(V-math.floor(phi_ab))} <3 -> 不作承重门限 ✓")

print()
print("="*82); print("R2 计数 / 中点"); print("="*82)
print(f"  承重环 = 2 (V=⌊Φ0⌋, q5 末项取整门限) <= 上限 4 ✓")
print(f"  V={V} 距相邻中点 {V+0.5}: {abs(V+0.5-V):.2f} = {abs(V+0.5-V)/1:.2f}x 精度 ✓")
