import math
P=1.0            # 报告精度
THR=3*P          # R4 量级门限
print("="*80); print("1. 锚定版端点漂移能否让 V 变"); print("="*80)
lo,hi=31.448,31.712
print(f"  Φ0 端点 {lo} / {hi} -> floor = {math.floor(lo)} / {math.floor(hi)}  (V=31)")
gmax=0.20
dmax_n=0.5       # N 为实数时 |N-N0| 的上界（a*b 小数部分最大偏离）
dm=gmax*dmax_n
print(f"  γ<= {gmax}, |N-N0|<= {dmax_n} -> 端点漂移 d <= {dm:.3f}")
for d in (dm,):
    a,b=lo-d,hi+d
    print(f"  族端点 {a:.3f} / {b:.3f} -> floor = {math.floor(a)} / {math.floor(b)}")
print(f"  是否跨 31/32 边界: {math.floor(lo-dm)!=31 or math.floor(hi+dm)!=31}")
print(f"  => 不跨，V 可行集不变，结构独立性落空")

print()
print("="*80); print("2. 要跨边界需要的漂移与 γ"); print("="*80)
need_lo=lo-31          # 跌破 31
need_hi=32-hi          # 冲上 32
print(f"  跌破 31 需 d >= {need_lo:.3f}")
print(f"  冲上 32 需 d >= {need_hi:.3f}   <- 更小的那个，绑定")
need=min(need_lo,need_hi)
print(f"  绑定需求 d >= {need:.3f}")
gneed=need/dmax_n
print(f"  gamma >= {need:.3f}/{dmax_n} = {gneed:.3f}")
print(f"  与 γ<=0.20 冲突: {gneed>0.20}   (D9 的'交集为空'在锚定版复现)")

print()
print("="*80); print("3. q5 末项取整门限：去掉后 V 移 6"); print("="*80)
shift=6
print(f"  V 移 {shift}，R4 门限 {THR} -> {shift} >= {THR}: {shift>=THR}")
print(f"  形态：末项取整门限 -> 过 R3")
print(f"  => 同时过 R3 与 R4（同一环可双过）")

print()
print("="*80); print("4. R4 清单与 R6 和界"); print("="*80)
for name,d in (("q4",9),("q5(5)",5),("q5(6)",6)):
    print(f"  {name:8s} 差 {d}  >= {THR}: {d>=THR}")
print(f"  R6: alpha*0.036 = 0.036 < 0.288  -> 裕 {0.288-0.036:.3f}")

print()
print("="*80); print("5. 中点检查"); print("="*80)
V=31
print(f"  V={V}  相邻取整值 {V-0.5}/{V+0.5}  距中点 {abs(V-(V+0.5)):.2f} = {abs(V-(V+0.5))/P:.2f}x 精度")
print(f"  R2 计数 = 2 (f4, f6) <= 上限 4")
