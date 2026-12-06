import math
print("="*78); print("按你给的 plan 逐门执行"); print("="*78)

# ---- G1 传热 ----
Dh,L,Re,Pr,kf,q = 0.020, 1.20, 1500.0, 5.0000, 0.6000, 8000.0
Gz = (Dh/L)*Re*Pr
Nu = 3.66 + 0.0668*Gz/(1+0.04*Gz**(2/3))
dT = q*Dh/(kf*Nu)
print(f"\n[G1] Gz = ({Dh}/{L})*{Re}*{Pr} = {Gz:.4f}")
print(f"     Nu = 3.66 + 0.0668*{Gz:.4f}/(1+0.04*{Gz:.4f}^(2/3)) = {Nu:.4f}")
print(f"     dT_w = {q}*{Dh}/({kf}*{Nu:.4f}) = {dT:.4f} K")

# ---- G2 化学 ----
lgK, lgM, lgY, cmax = 10.5000, 1.2000, 0.8000, 0.0500
lgKp = lgK - lgM - lgY
cmin = 10**(6-lgKp)
print(f"\n[G2] lgK' = {lgK} - {lgM} - {lgY} = {lgKp:.4f}")
print(f"     c_min = 10^(6-{lgKp}) = 10^{-(6-lgKp):.1f}... 即 {cmin:.6e} mol/L = {cmin:.4f} mol/L")
print(f"     c_min <= c_max ? {cmin<=cmax}")

# ---- G3 统计 ----
n,xb,s,mu0 = 16, 10.4000, 1.2000, 10.0000
df = n-1
t = (xb-mu0)/(s/math.sqrt(n))
tcr = 1.753
print(f"\n[G3] df = {df}")
print(f"     t = ({xb}-{mu0})/({s}/sqrt({n})) = {t:.4f}")
print(f"     t_cr(0.95,{df}) = {tcr}")
print(f"     t > t_cr ? {t>tcr}")

# ---- G4 生物 ----
Ea,R,kref,Tref,ret,tt = 100000.0, 8.314, 0.001200, 298.15, 0.9000, 730.00
lninv = -math.log(ret)
kstar = lninv/tt
logratio = math.log(kstar/kref)
invT = 1/Tref + (-logratio)/(Ea/R)
Tstar = 1/invT
print(f"\n[G4] -ln(0.9) = {lninv:.5f}")
print(f"     k* = {lninv:.5f}/{tt} = {kstar:.6e} /day")
print(f"     T* = {Tstar:.2f} K")

# ---- 合并 ----
print("\n" + "="*78); print("合并"); print("="*78)
P1 = 1 if dT <= 60.0 else 0
P2 = 1 if cmin <= 0.0500 else 0
P3 = 1 if t > tcr else 0
P4 = 1 if Tstar >= 278.15 else 0
S = P1+P2+P3+P4
print(f"  P1 dT_w<=60      : {dT:.4f} -> {P1}")
print(f"  P2 c_min<=0.05   : {cmin:.6f} -> {P2}")
print(f"  P3 t>1.753       : {t:.4f} -> {P3}")
print(f"  P4 T*>=278.15    : {Tstar:.2f} -> {P4}")
print(f"  S = {P1}+{P2}+{P3}+{P4} = {S}  -> 档位: {'全部通过' if S==4 else ('一票否决' if S==3 else '不建议上马')}")

r1 = 60.0/dT; r2 = 0.0500/cmin; r3 = Tstar/278.15
print(f"\n  M 的三项: 60/dT={r1:.4f}  0.05/c_min={r2:.4f}  T*/278.15={r3:.5f}")
print(f"  min = {min(r1,r2,r3):.5f} -> M = floor = {math.floor(min(r1,r2,r3))}")
print(f"\n  [格式风险] 若解析器把 c_min 读成 3.2e-3 中的 3.2：")
r2b = 0.0500/3.2
print(f"    0.05/3.2 = {r2b:.6f} -> min = {min(r1,r2b,r3):.6f} -> M = {math.floor(min(r1,r2b,r3))}")
