rho=1025.0; g=9.81; Patm=1.013  # bar
dbar = rho*g/1e5
print(f"海水压力梯度 = {dbar:.6f} bar/m")
P30 = Patm + 30*dbar
print(f"30 m 绝对压 = {P30:.4f} bar")
print(f"pO2(EAN32) = {0.32*P30:.4f} atm   限值 1.4 -> {'合规' if 0.32*P30<=1.4 else '超标'}")
Pmod = 1.4/0.32
print(f"MOD: p_total={Pmod:.4f} bar -> 深度 {(Pmod-Patm)/dbar:.2f} m")
free = (200-50)*12.0
print(f"可用自由气量 = {free} L·bar = {free/Patm:.1f} L (1 atm)")
cons = 21.0*P30/Patm
print(f"30 m 处水面等效耗气率 = {cons:.3f} L/min")
t = free/Patm/cons
print(f"可用停留时间 = {t:.2f} min")
print()
print("=== 错误路径 ===")
print(f"  把SAC当深度处体积流量    : {free/Patm/21.0:8.2f} min")
print(f"  忘记50bar余压           : {200*12/Patm/cons:8.2f} min")
print(f"  用表压算pO2(3.0166)     : {0.32*30*dbar:.3f} atm -> 误判安全，MOD={(1.4/0.32)/dbar:.1f} m")
print(f"  用浓度32%直接比1.4      : 概念错误")
print()
print("=== 配气（分压法，化学）===")
print(f"  200 bar 下 pO2 = 0.32*200 = {0.32*200:.1f} bar  -> 先充O2到 {0.32*200:.1f} bar，再充N2到 200 bar")
print()
print("=== 30 min 作业需几瓶 ===")
need = 30*cons*Patm
print(f"  需 {need:.0f} L·bar 等效 ; 单瓶可用 {free} L·bar -> {need/free:.2f} 瓶 -> 至少 2 瓶")
