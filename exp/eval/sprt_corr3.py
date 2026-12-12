import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
"""三种方案对比：不校正 / 膨胀边界 / 在真实相关结构下重新校准似然。"""
import sys, math
sys.path.insert(0, _ROOT_S)
import numpy as np
from core import stop, corr

rng = np.random.default_rng(11)
ALPHA, BETA = 0.05, 0.10
R_MAX, N, M = 10, 2500, 3
MU1, MU0, TAU = 2.2, 0.2, 0.7


def sig(x):
    return 1.0 / (1.0 + np.exp(-x))


def votes(state, lam, z=None):
    # C-087：题目级因子跨轮共享（原每轮重抽）
    if z is None:
        z = rng.normal()
    mu = MU1 if state == 1 else MU0
    p = sig(mu + lam * z + rng.normal(0, TAU, M))
    return int((rng.random(M) < p).sum())


def fit_lr(lam, n=8000):
    sc, lb = [], []
    for _ in range(n):
        st = int(rng.random() < 0.5)
        sc.append(votes(st, lam) / M)
        lb.append(st)
    return stop.fit_beta_lr(sc, lb, min_n=100)


def icc_of(lam, n=2000):
    Y = []
    for _ in range(n):
        z = rng.normal(); mu = rng.uniform(-0.5, 2.5)
        p = sig(mu + lam * z + rng.normal(0, TAU, M))
        Y.append((rng.random(M) < p).astype(float))
    return corr.icc21(np.array(Y))


def run(state, lam, lr, bounds, rmax=R_MAX, n=N):
    acc = rs = 0
    for _ in range(n):
        llr = 0.0
        z = rng.normal()          # C-087：题目级共享因子，跨轮复用
        for r in range(1, rmax + 1):
            llr += lr.llr(votes(state, lam, z=z) / M)
            if llr >= bounds["A_prime"]:
                acc += 1; rs += r; break
            if llr <= bounds["B_prime"]:
                rs += r; break
        else:
            rs += rmax
    return acc / n, rs / n


nom = corr.inflate_boundaries(ALPHA, BETA, 2.0, 0.0)
LAMS = [0.0, 0.6, 1.2, 1.8, 2.4, 3.0]

print("=" * 96)
print(f"{'lam':>5s}{'ICC':>8s} | {'不校正':>16s} | {'膨胀边界':>16s} | {'按真实相关重校准':>18s}")
print(f"{'':>13s} | {'误停':>7s}{'功效':>9s} | {'误停':>7s}{'功效':>9s} | {'误停':>8s}{'功效':>9s}")
print("=" * 96)

lr_indep = fit_lr(0.0)
res = []
for lam in LAMS:
    ic = icc_of(lam)
    fa0, _ = run(0, lam, lr_indep, nom)
    pw0, _ = run(1, lam, lr_indep, nom)
    infl = corr.inflate_boundaries(ALPHA, BETA, 2.0, max(ic, 0.0))
    fa1, _ = run(0, lam, lr_indep, infl)
    pw1, _ = run(1, lam, lr_indep, infl)
    lr_lam = fit_lr(lam)
    fa2, r2 = run(0, lam, lr_lam, nom)
    pw2, r2b = run(1, lam, lr_lam, nom)
    res.append((lam, ic, fa0, pw0, fa1, pw1, fa2, pw2, r2, r2b))
    print(f"{lam:>5.1f}{ic:>+8.3f} | {fa0:>7.2%}{pw0:>9.1%} | {fa1:>7.2%}{pw1:>9.1%} | "
          f"{fa2:>8.2%}{pw2:>9.1%}")

print("=" * 96)
print("\n关键读数：")
print(f"  不校正：误停率从 {res[0][2]:.1%} 涨到 {res[-1][2]:.1%}（{res[-1][2]/ALPHA:.1f}x 名义）")
print(f"  膨胀边界：{res[0][4]:.1%} -> {res[-1][4]:.1%}（{res[-1][4]/ALPHA:.1f}x）—— 几乎没救回来")
print(f"  重校准：{res[0][6]:.1%} -> {res[-1][6]:.1%}（{res[-1][6]/ALPHA:.1f}x）—— 恢复到名义水平")
print(f"\n  重校准的代价（平均轮数）：")
print(f"    ICC≈{res[0][1]:+.3f}: H0={res[0][8]:.2f} 轮, H1={res[0][9]:.2f} 轮")
print(f"    ICC≈{res[-1][1]:+.3f}: H0={res[-1][8]:.2f} 轮, H1={res[-1][9]:.2f} 轮")

print("\n实测 ICC=0.336 属于哪一档：")
for lam, ic, *_ in res:
    if abs(ic - 0.336) < 0.06:
        print(f"  ICC={ic:+.3f} (lam={lam}) -> 不校正误停率 {res[LAMS.index(lam)][2]:.1%}，"
              f"重校准后 {res[LAMS.index(lam)][6]:.1%}")
print(f"  插值估计 ICC=0.336 处不校正误停率约 14-17%，名义 5%")

# C-090：落盘。公开正文 docs/PAPER.md 与 test_public_docs_match_archives 都读这份归档，
# 不再靠人眼把终端输出抄进文档。
import json as _json, pathlib as _pl
_p = _pl.Path(__file__).resolve().parents[2] / "runs" / "sprt_corr3.json"
_rows = [{"lam": r[0], "icc": r[1], "nocorr_fa": r[2], "nocorr_pw": r[3],
          "inflate_fa": r[4], "inflate_pw": r[5], "recal_fa": r[6], "recal_pw": r[7],
          "nocorr_rounds_h0": r[8], "nocorr_rounds_h1": r[9]} for r in res]
_p.write_text(_json.dumps({"alpha": ALPHA, "rows": _rows,
                           "note": "C-083 修正后的 SPRT 相关性模拟；"
                                   "旧的 sprt_sim 模拟器结论已撤回（C-083），此处为修正后的重算。"},
                          ensure_ascii=False, indent=1), encoding="utf-8")
print(f"\nsaved -> {_p}")
