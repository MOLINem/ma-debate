import math
# ---------- 门 2：验证 ----------
Dh=2e-4; L=8e-3; Re=800.0; Pr=6.13; kf=0.598; q=10.0
Gz = Dh/L*Re*Pr
print("Gz = %.2f  (你报 122.6)" % Gz)
# Hausen (laminar, const wall heat flux)
def nusselt_hausen(Gz):
    return 3.66 + 0.0668*Gz/(1+0.04*Gz**(2/3))
Nu = nusselt_hausen(Gz)
print("Nu_Hausen = %.3f  (你报 7.78)" % Nu)
dTw = q/(kf*Nu)
print("dTw = %.4f K  (你报 2.15)  -> 逆像 (2.00,2.50] -> 2.5" % dTw)
print("  到区间下端余量 %.1f%%，上端 %.1f%%" % ((dTw-2.00)/2.00*100, (2.50-dTw)/2.50*100))
print()
print("=== kf 稳健性（你说 kf in [0.585,0.615] 不翻格）===")
for v in (0.585,0.598,0.615):
    d=q/(v*Nu); print("  kf=%.3f -> dTw=%.4f -> %s" % (v,d,"2.5" if 2.00<d<=2.50 else "翻格!"))
print()
print("=== 关联式敏感性（题目未指定关联式）===")
# Sieder-Tate laminar
def nusselt_st(Gz):
    return 1.86*(Gz)**(1/3)
# 常数壁温层流 (Hausen 另一式)
def nusselt_ct(Gz):
    return 3.66 + 0.085*Gz/(1+0.047*Gz**(2/3))
for name,f in (("Hausen 恒热流(3.66+0.0668Gz)",nusselt_hausen),
               ("Sieder-Tate 1.86Gz^(1/3)",nusselt_st),
               ("Hausen 恒壁温(3.66+0.085Gz)",nusselt_ct),
               ("常数 Nu=4.36",lambda g:4.36)):
    nu=f(Gz); d=q/(kf*nu)
    print("  %-30s Nu=%6.2f  dTw=%6.3f -> %s" % (name,nu,d,"2.5" if 2.00<d<=2.50 else "翻格!"))
print()
# ---------- 门 3 ----------
print("=== 门 3 ===")
t=1.879; tcr=2.015
print("  t=%.3f vs t_cr=%.3f -> %s (距临界 %.1f%%)" % (t,tcr,"不拒绝" if t<tcr else "拒绝",(tcr-t)/tcr*100))
print("  t 需要偏大约 %.4f (即 s 或 xbar 有 %.1f%% 的舍入) 就会翻" % (tcr-t, (tcr-t)/t*100))
print()
# ---------- 主环 ----------
print("=== 主环 ===")
print("  22/25 = %.1f%%   floor(88/5) = %d" % (22/25*100, int(88//5)))
print("  17 距中点 16.5/17.5: %.2f/%.2f  -> 不卡中点 ✓" % (17-16.5, 17.5-17))
print()
# ---------- 门 1 ----------
print("=== 门 1 ===")
print("  ∀>∃: 8 人 x 3 本 = %d 件次 >= 20 -> TRUE" % (8*3))
print("  ∃>∀: 你报 3 件次。但若每人仍读 3 本，件次必为 %d，与 3 矛盾" % (8*3))
print("  -> 除非 ∃>∀ 读作『总共只有 3 本书被读』，那件次仍是 8x3=24>=20，门 1 不翻")
