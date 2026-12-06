import numpy as np
R=8.314; T=298.15; Patm=1.013e5
A=20.0e-4; V0=2.00e-3; k=500.0
n0 = Patm*V0/(R*T)
print(f"n0(初始空气) = {n0:.6f} mol")
# 化学：CaCO3 + 2HCl
n_caco3 = 2.00/100
n_hcl = 0.0300*1.00
lim = min(n_caco3, n_hcl/2)
print(f"n(CaCO3)={n_caco3:.4f}  n(HCl)={n_hcl:.4f}  -> 限量: {'HCl' if n_hcl/2<n_caco3 else 'CaCO3'}  n(CO2)={lim:.4f}")
def solve(ntot):
    a=k; b=Patm*A + k*V0/A; c_=Patm*V0 - ntot*R*T
    x=(-b+np.sqrt(b*b-4*a*c_))/(2*a)
    return x
x = solve(n0+lim)
print(f"\n正确解: x = {x*100:.4f} cm")
print(f"  校验 p: {Patm + k*x/A:.1f} Pa = {(Patm+k*x/A)/Patm:.4f} atm")
print(f"  校验 V: {(V0+A*x)*1e3:.4f} L ; nRT/p = {(n0+lim)*R*T/(Patm+k*x/A)*1e3:.4f} L")
print("\n错误路径：")
cases = {
 "误判限量(用0.0200 mol CO2)": n0+0.0200,
 "忽略初始空气(只用CO2)": lim,
 "误用2:1(CO2=0.0400)": n0+0.0400,
 "忽略HCl消耗(0.0300)": n0+0.0300,
}
for name,nt in cases.items():
    xx=solve(nt); print(f"  {name:26s} x={xx*100:8.2f} cm   Δ={100*(xx-x):+7.2f} cm")
# 忽略弹簧：p 恒为 1 atm
V=n0+lim and (n0+lim)*R*T/Patm
xx=(V-V0)/A
print(f"  {'忽略弹簧(等压膨胀)':26s} x={xx*100:8.2f} cm   Δ={100*(xx-x):+7.2f} cm")
