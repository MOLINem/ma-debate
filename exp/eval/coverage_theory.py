# -*- coding: utf-8 -*-
"""覆盖有效性的启发式判据：有效独立判断数比较。

重要口径说明（v1.0.2 修正）
--------------------------
本脚本早期版本把「成本倍数 B」直接代入了「采样次数 n」的位置，
这两个量不是一回事：

  B  = 加权 token 之比（覆盖臂 / 单模型臂），实测 3.8
  n  = 单模型在同成本下能做的等效采样次数，由真实 token 换算，实测 11

把 B 当 n 用会系统性高估覆盖的优势（1.202x -> 实际 1.085x），
并把临界相关度算成 0.439（实际 0.545）。本版按 n = 11 重算。
"""
print("=" * 74)
print("覆盖有效性的启发式判据：有效独立判断数")
print("=" * 74)


def neff(n, phi):
    """n 个两两相关度为 phi 的判断的等效独立判断数（设计效应）。"""
    return n / (1 + (n - 1) * phi)


# ---------------- 实测参数 ----------------
B = 3.8            # 成本倍数（加权 token 之比），不是采样次数
N_SAME = 11        # 单模型在同成本下的等效采样次数（真实 token 换算）
k = 3              # 覆盖成员数
phi_same = 0.60    # 同簇错误相关（实测）
phi_cross = 0.38   # 跨簇错误相关（实测）
s = 0.262          # 需要 >=2 学科的题占比（实测）

A = neff(N_SAME, phi_same)   # 单模型反复采样
C = neff(k, phi_cross)       # 多学科覆盖

print(f"  成本倍数 B        = {B}   （加权 token 之比，不参与 N_eff 计算）")
print(f"  等效采样次数 n    = {N_SAME}  （同成本下单模型可做的采样数）")
print(f"  单模型等效独立数  = {A:.4f}")
print(f"  覆盖等效独立数    = {C:.4f}")
print(f"  覆盖优势          = {C / A:.3f}x  -> {'覆盖略优' if C > A else '覆盖劣于单模型'}")
print(f"  乘上多学科题占比 s={s}: 期望净增益量级 ~ {s * (C - A) / A * 100:.1f}% 的误差削减")

print()
print("=" * 74)
print("若把 B 误当作 n 会怎样（记录这次口径错误）")
print("=" * 74)
A_wrong = neff(B, phi_same)
print(f"  n 误取 B={B}  ->  单模型等效 = {A_wrong:.4f}，覆盖优势 = {C / A_wrong:.3f}x")
print(f"  n 取实测 {N_SAME}    ->  单模型等效 = {A:.4f}，覆盖优势 = {C / A:.3f}x")
print(f"  高估倍数：{C / A_wrong:.3f} / {C / A:.3f} = {(C / A_wrong) / (C / A):.3f}x")

print()
print("=" * 74)
print("临界条件：phi_same 降到多少，覆盖就不再划算")
print("=" * 74)
target = C                     # k/(1+(k-1)phi_cross)
phi_be = (N_SAME / target - 1) / (N_SAME - 1)
print(f"  令两者相等：{target:.4f} = {N_SAME}/(1+{N_SAME - 1}*phi_same)")
print(f"  解得 phi_same* = {phi_be:.4f}")
print(f"  实测 phi_same = {phi_same} -> {'高于' if phi_same > phi_be else '低于'}临界值")
print(f"  裕度 = {abs(phi_same - phi_be):.3f}"
      f"（ICC 的置信区间较宽，一个标准误即可吃掉该结论）")
print()

print("  扫描：模型自身错误相关性下降时，覆盖何时失效")
for ph in (0.70, 0.65, 0.60, 0.575, 0.55, 0.545, 0.50, 0.45, 0.40, 0.30):
    a = neff(N_SAME, ph)
    print(f"    phi_same={ph:.3f}  单模型等效={a:.4f}  覆盖={'有效' if C > a else '无效'}")

print()
print("=" * 74)
print("第二个轴：等效采样次数 n（预算越多，单模型的上界越高）")
print("=" * 74)
for n in (3.8, 5, 11, 20, 50, 200, 10 ** 6):
    a = neff(n, phi_same)
    tag = "极限" if n > 10 ** 5 else ""
    print(f"    n={n:<8} 单模型等效={a:.4f}  覆盖{'有效' if C > a else '无效'}  ({C / a:.3f}x) {tag}")
print(f"    理论上界 1/phi_same = {1 / phi_same:.4f}，"
      f"覆盖在极限处仍略优但比值仅 {C / (1 / phi_same):.3f}x（接近打平）")

print()
print("=" * 74)
print("第三个轴：需要多学科的占比 s（覆盖的工作对象有多少）")
print("=" * 74)
for ss in (0.05, 0.26, 0.50, 0.80, 1.00):
    print(f"    s={ss:.2f}  期望净增益量级 ~ {ss * (C - A):+.4f} 等效判断数")
