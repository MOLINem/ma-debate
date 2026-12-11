import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
"""相关性是否击穿 SPRT：蒙特卡洛。

模型：成员投票 = sigmoid(mu_state + lam*z + e_i)，z 为「剧集级」潜在因子，
     在同一题的多个成员、多个轮次之间共享 -> 制造相关性。
分析者按「独立」假设用 Beta 似然比做 SPRT（这正是真实系统的做法）。
度量：H0 下的实际误停率（应为 alpha）、H1 下的功效、平均轮数。
"""
import sys, math
sys.path.insert(0, _ROOT_S)
import numpy as np
from core import stop, corr

rng = np.random.default_rng(20260501)
ALPHA, BETA = 0.05, 0.10
R_MAX = 6
N_SIM = 4000


def sigmoid(x):
    return 1.0 / (1.0 + np.exp(-x))


def gen_round_votes(state, m, lam, mu1=1.2, mu0=0.3, tau=0.8, z=None):
    # C-087：z 是"题目级"潜在因子，必须在同一题的多个成员**和多个轮次**之间共享。
    # 原实现每轮重抽，等于把跨轮相关抹平，测出来的误停率是独立情形。
    if z is None:
        z = rng.normal()
    mu = mu1 if state == 1 else mu0
    e = rng.normal(0, tau, m)
    p = sigmoid(mu + lam * z + e)
    return int((rng.random(m) < p).sum())


def simulate(lam, m, state, bounds, lr):
    """返回 (是否接受, 轮数)。"""
    llr = 0.0
    z = rng.normal()             # 本题的共享因子，所有轮次都用它
    for r in range(1, R_MAX + 1):
        k = gen_round_votes(state, m, lam, z=z)
        cs = k / m
        llr += lr.llr(cs)
        if llr >= bounds["A_prime"]:
            return True, r
        if llr <= bounds["B_prime"]:
            return False, r
    return False, R_MAX          # 到上限视为未接受


def empirical_icc(lam, m, n=1500):
    Y = []
    for _ in range(n):
        z = rng.normal()
        mu = rng.normal(0.6, 0.4)
        e = rng.normal(0, 0.8, m)
        p = sigmoid(mu + lam * z + e)
        Y.append((rng.random(m) < p).astype(float))
    return corr.icc21(np.array(Y))


print("=" * 80)
print("A. 相关性强度 -> 成员投票的 ICC")
print("=" * 80)
LAMS = [0.0, 0.3, 0.6, 0.9, 1.2]
for lam in LAMS:
    ic = empirical_icc(lam, 3)
    print(f"  lam={lam:.1f}  经验 ICC(2,1)={ic:+.3f}")

print("\n" + "=" * 80)
print("B. 用「独立」假设拟合 LLR，再做名义 SPRT（不膨胀）")
print("=" * 80)

# 用 lam=0 的独立数据拟合 LLR（模拟分析者的错误假设）
m = 3
fit_scores, fit_labels = [], []
for _ in range(3000):
    st = int(rng.random() < 0.5)
    k = gen_round_votes(st, m, 0.0)
    fit_scores.append(k / m)
    fit_labels.append(st)
lr = stop.fit_beta_lr(fit_scores, fit_labels, min_n=100)
print(f"  LLR 拟合: fitted={lr.fitted}  useful Beta({lr.a1:.2f},{lr.b1:.2f})  "
      f"notuseful Beta({lr.a0:.2f},{lr.b0:.2f})")

nominal = corr.inflate_boundaries(ALPHA, BETA, 2.0, 0.0)   # 不膨胀
print(f"  名义边界（不膨胀）: A={nominal['A_prime']:.3f}  B={nominal['B_prime']:.3f}")

print(f"\n  {'lam':>5s}{'ICC':>8s}{'H0实际误停率':>14s}{'H1功效':>9s}{'H0平均轮':>10s}{'H1平均轮':>10s}")
rows = []
for lam in LAMS:
    ic = empirical_icc(lam, m, 800)
    fa = np.mean([simulate(lam, m, 0, nominal, lr)[0] for _ in range(N_SIM)])
    pw = np.mean([simulate(lam, m, 1, nominal, lr)[0] for _ in range(N_SIM)])
    r0 = np.mean([simulate(lam, m, 0, nominal, lr)[1] for _ in range(N_SIM)])
    r1 = np.mean([simulate(lam, m, 1, nominal, lr)[1] for _ in range(N_SIM)])
    rows.append((lam, ic, fa, pw, r0, r1))
    flag = "  <-- 击穿" if fa > 3 * ALPHA else ""
    print(f"  {lam:>5.1f}{ic:>+8.3f}{fa:>14.3%}{pw:>9.1%}{r0:>10.2f}{r1:>10.2f}{flag}")

print("\n" + "=" * 80)
print("C. 膨胀边界能否修回来（用同一 ICC 膨胀）")
print("=" * 80)
print(f"  {'lam':>5s}{'ICC':>8s}{'膨胀k_inf':>10s}{'A_prime':>9s}{'H0误停率':>11s}{'H1功效':>9s}{'H1平均轮':>10s}")
for lam, ic, fa, pw, r0, r1 in rows:
    infl = corr.inflate_boundaries(ALPHA, BETA, 2.0, max(ic, 0.0))
    fa2 = np.mean([simulate(lam, m, 0, infl, lr)[0] for _ in range(N_SIM // 2)])
    pw2 = np.mean([simulate(lam, m, 1, infl, lr)[0] for _ in range(N_SIM // 2)])
    r1b = np.mean([simulate(lam, m, 1, infl, lr)[1] for _ in range(N_SIM // 2)])
    print(f"  {lam:>5.1f}{ic:>+8.3f}{infl['k_inf']:>10.3f}{infl['A_prime']:>9.3f}"
          f"{fa2:>11.3%}{pw2:>9.1%}{r1b:>10.2f}")

print("\n" + "=" * 80)
print("D. 用实测 ICC=0.336 反推")
print("=" * 80)
measured = 0.336
infl_m = corr.inflate_boundaries(ALPHA, BETA, 2.0, measured)
infl_c = corr.inflate_boundaries(ALPHA, BETA, 2.0, corr.CONSERVATIVE_ICC)
print(f"  实测 ICC={measured}: k_inf={infl_m['k_inf']:.3f} A'={infl_m['A_prime']:.3f} "
      f"(名义 {nominal['A_prime']:.3f}, 差 {infl_m['A_prime']-nominal['A_prime']:+.3f})")
print(f"  保守 ICC=0.85  : k_inf={infl_c['k_inf']:.3f} A'={infl_c['A_prime']:.3f}")
print(f"  -> 名义单轮 LLR 上限 2.5 时，达到 A' 所需轮数约 "
      f"{math.ceil(infl_m['A_prime']/2.5)} 轮（名义 {math.ceil(nominal['A_prime']/2.5)} 轮）")
