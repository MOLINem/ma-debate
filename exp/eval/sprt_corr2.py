import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
"""相关性击穿 SPRT（修订版）：先让 lam=0 基线严格校准到名义 alpha/beta，再扫相关性。"""
import sys, math
sys.path.insert(0, _ROOT_S)
import numpy as np
from core import stop, corr

rng = np.random.default_rng(7)
ALPHA, BETA = 0.05, 0.10
R_MAX = 10
N = 3000
MU1, MU0, TAU = 2.2, 0.2, 0.7
M = 3


def sig(x):
    return 1.0 / (1.0 + np.exp(-x))


def votes(state, lam, m=M, z=None):
    # C-087：题目级因子跨轮共享（原每轮重抽）
    if z is None:
        z = rng.normal()
    mu = MU1 if state == 1 else MU0
    p = sig(mu + lam * z + rng.normal(0, TAU, m))
    return int((rng.random(m) < p).sum())


# ---- 用 lam=0、与检验完全相同的过程拟合 LLR（保证基线可校准）----
sc, lb = [], []
for _ in range(8000):
    st = int(rng.random() < 0.5)
    sc.append(votes(st, 0.0) / M)
    lb.append(st)
lr = stop.fit_beta_lr(sc, lb, min_n=100)
print(f"LLR: fitted={lr.fitted} useful Beta({lr.a1:.2f},{lr.b1:.2f}) "
      f"notuseful Beta({lr.a0:.2f},{lr.b0:.2f})")

nom = corr.inflate_boundaries(ALPHA, BETA, 2.0, 0.0)
print(f"名义边界 A={nom['A_prime']:.3f} B={nom['B_prime']:.3f}\n")


def run(state, lam, b, rmax=R_MAX, n=N):
    acc, rs = 0, 0
    for _ in range(n):
        llr = 0.0
        z = rng.normal()          # C-087：题目级共享因子，跨轮复用
        for r in range(1, rmax + 1):
            llr += lr.llr(votes(state, lam, z=z) / M)
            if llr >= b["A_prime"]:
                acc += 1; rs += r; break
            if llr <= b["B_prime"]:
                rs += r; break
        else:
            rs += rmax
    return acc / n, rs / n


def icc(lam, n=2000):
    Y = []
    for _ in range(n):
        z = rng.normal(); mu = rng.uniform(-0.5, 2.5)
        p = sig(mu + lam * z + rng.normal(0, TAU, M))
        Y.append((rng.random(M) < p).astype(float))
    return corr.icc21(np.array(Y))


LAMS = [0.0, 0.6, 1.2, 1.8, 2.4, 3.0]
print("=" * 88)
print("A. 名义 SPRT（按独立假设，不膨胀）")
print("=" * 88)
print(f"  {'lam':>5s}{'ICC':>9s}{'H0误停率':>11s}{'（名义5%）':>10s}{'H1功效':>9s}{'H0轮':>7s}{'H1轮':>7s}")
tab = []
for lam in LAMS:
    ic = icc(lam)
    fa, r0 = run(0, lam, nom)
    pw, r1 = run(1, lam, nom)
    tab.append((lam, ic, fa, pw, r0, r1))
    mark = "  ← 超名义 2 倍" if fa > 2 * ALPHA else ""
    print(f"  {lam:>5.1f}{ic:>+9.3f}{fa:>11.3%}{fa/ALPHA:>10.1f}x{pw:>9.1%}{r0:>7.2f}{r1:>7.2f}{mark}")

print("\n" + "=" * 88)
print("B. 用该 ICC 膨胀边界后")
print("=" * 88)
print(f"  {'lam':>5s}{'ICC':>9s}{'k_inf':>7s}{'A_prime':>9s}{'H0误停率':>11s}{'H1功效':>9s}{'H1轮':>7s}")
for lam, ic, fa, pw, r0, r1 in tab:
    infl = corr.inflate_boundaries(ALPHA, BETA, 2.0, max(ic, 0.0))
    fa2, _ = run(0, lam, infl, n=N // 2)
    pw2, r1b = run(1, lam, infl, n=N // 2)
    print(f"  {lam:>5.1f}{ic:>+9.3f}{infl['k_inf']:>7.3f}{infl['A_prime']:>9.3f}"
          f"{fa2:>11.3%}{pw2:>9.1%}{r1b:>7.2f}")

print("\n" + "=" * 88)
print("C. 结论")
print("=" * 88)
fa0 = tab[0][2]; fa_hi = tab[-1][2]
print(f"  无相关 (ICC≈{tab[0][1]:+.3f}): 实际误停率 {fa0:.2%}（名义 {ALPHA:.0%}）")
print(f"  强相关 (ICC≈{tab[-1][1]:+.3f}): 实际误停率 {fa_hi:.2%}（{fa_hi/ALPHA:.1f}x 名义）")
print(f"  膨胀后强相关误停率: ", end="")
ic_hi = max(tab[-1][1], 0.0)
infl_hi = corr.inflate_boundaries(ALPHA, BETA, 2.0, ic_hi)
fa3, _ = run(0, tab[-1][0], infl_hi, n=N // 2)
pw3, r3 = run(1, tab[-1][0], infl_hi, n=N // 2)
print(f"{fa3:.2%}（功效 {pw3:.1%}，平均 {r3:.2f} 轮）")
print(f"\n  实测 ICC=0.336 -> A'={corr.inflate_boundaries(ALPHA,BETA,2.0,0.336)['A_prime']:.3f}"
      f"（名义 {nom['A_prime']:.3f}）")
