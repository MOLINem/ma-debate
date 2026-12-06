from __future__ import annotations
"""判断器相关性（口径二 v1.0.1）：ICC(2,1) + 双成分不确定性 + DEFF + 边界膨胀。

v1.0.1 修正（证据见 docs/CHANGELOG.md C-001）：
  仅按题 bootstrap 会低估不确定性——源只有 k 个时，源的抽样误差未被捕捉。
  故 ICC 上界取 max(按题 bootstrap 上界, 留一源 jackknife 最大值)。
"""
import math
from typing import Sequence

import numpy as np

CONSERVATIVE_ICC = 0.85
K2_THRESHOLD = 0.90
CORR_VERSION = "1.0.1"


def icc21(Y: Sequence[Sequence[float]]) -> float:
    """双向随机效应、绝对一致性、单测量 ICC(2,1)。Y 形状 n(题) x k(源)。"""
    A = np.asarray(Y, dtype=float)
    n, k = A.shape
    if n < 2 or k < 2:
        return float("nan")
    grand = A.mean()
    row = A.mean(axis=1)
    col = A.mean(axis=0)
    SSR = k * ((row - grand) ** 2).sum()
    SSC = n * ((col - grand) ** 2).sum()
    SST = ((A - grand) ** 2).sum()
    SSE = SST - SSR - SSC
    df_r, df_c, df_e = n - 1, k - 1, (n - 1) * (k - 1)
    MSR = SSR / df_r
    MSC = SSC / df_c
    MSE = SSE / max(df_e, 1)
    denom = MSR + (k - 1) * MSE + k * (MSC - MSE) / n
    if abs(denom) < 1e-12:
        return float("nan")
    return float((MSR - MSE) / denom)


def bootstrap_rows_ci(Y, B: int = 2000, alpha: float = 0.05, seed: int = 20260501) -> dict:
    """按题重采样。只反映题目抽样误差。"""
    A = np.asarray(Y, dtype=float)
    n = A.shape[0]
    rng = np.random.default_rng(seed)
    point = icc21(A)
    vals = []
    for _ in range(B):
        idx = rng.integers(0, n, n)
        v = icc21(A[idx, :])
        if not math.isnan(v):
            vals.append(v)
    if not vals:
        return {"icc": point, "lo": float("nan"), "hi": float("nan"), "B": B}
    return {"icc": point,
            "lo": float(np.percentile(vals, 100 * alpha / 2)),
            "hi": float(np.percentile(vals, 100 * (1 - alpha / 2))),
            "B": B}


def jackknife_sources(Y) -> dict:
    """留一源 jackknife：捕捉 k 很小时源的抽样误差。"""
    A = np.asarray(Y, dtype=float)
    n, k = A.shape
    if k < 3:
        return {"min": float("nan"), "max": float("nan"), "k": k}
    vals = []
    for j in range(k):
        keep = [c for c in range(k) if c != j]
        v = icc21(A[:, keep])
        if not math.isnan(v):
            vals.append(v)
    if not vals:
        return {"min": float("nan"), "max": float("nan"), "k": k}
    return {"min": float(np.min(vals)), "max": float(np.max(vals)), "k": k}


def combined_upper(Y, B: int = 2000, seed: int = 20260501) -> dict:
    """保守上界：max(按题 bootstrap 上界, 留一源 jackknife 最大)。"""
    A = np.asarray(Y, dtype=float)
    n, k = A.shape
    br = bootstrap_rows_ci(A, B=B, seed=seed)
    jk = jackknife_sources(A)
    cands = [br["hi"], jk["max"]]
    cands = [c for c in cands if c is not None and not math.isnan(c)]
    upper = float(max(cands)) if cands else float("nan")
    return {"icc": br["icc"], "boot_lo": br["lo"], "boot_hi": br["hi"],
            "jack_min": jk["min"], "jack_max": jk["max"],
            "upper": upper, "n_questions": n, "k_sources": k,
            "ci_reliable": bool(n >= 200 and k >= 4),
            "corr_version": CORR_VERSION}


def phi_matrix(Y) -> list[list[float]]:
    A = np.asarray(Y, dtype=float)
    k = A.shape[1]
    out = [[1.0] * k for _ in range(k)]
    for i in range(k):
        for j in range(i + 1, k):
            a, b = A[:, i], A[:, j]
            if a.std() < 1e-12 or b.std() < 1e-12:
                v = 0.0
            else:
                v = float(np.corrcoef(a, b)[0, 1])
            out[i][j] = out[j][i] = v
    return out


def agreement_rate(stances: Sequence[str]) -> float:
    if not stances:
        return float("nan")
    counts: dict[str, int] = {}
    for s in stances:
        counts[s] = counts.get(s, 0) + 1
    return max(counts.values()) / len(stances)


def deff(k_bar_c: float, icc: float) -> float:
    return 1.0 + max(0.0, k_bar_c - 1.0) * max(0.0, icc)


def inflate_boundaries(alpha: float, beta: float, k_bar_c: float, icc: float) -> dict:
    A = math.log((1 - beta) / alpha)
    B = math.log(beta / (1 - alpha))
    d = deff(k_bar_c, icc)
    k_inf = math.sqrt(d)
    return {"A": A, "B": B, "deff": d, "k_inf": k_inf,
            "A_prime": k_inf * A, "B_prime": k_inf * B,
            "k2_triggered": bool(icc > K2_THRESHOLD)}


def pick_icc_for_inflation(ci: dict) -> dict:
    """样本足且可靠 -> 用保守上界；否则用常量 0.85。"""
    up = ci.get("upper")
    if ci.get("ci_reliable") and up is not None and not math.isnan(up):
        return {"icc_use": float(up), "icc_source": "combined_upper"}
    return {"icc_use": CONSERVATIVE_ICC, "icc_source": "conservative_fallback"}
