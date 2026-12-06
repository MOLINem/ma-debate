from __future__ import annotations
"""终止（F-3 冻结）：校准拟合的双 Beta 似然比 + 膨胀边界。禁止 logit(cs)。"""
import math
from dataclasses import dataclass
from typing import Optional, Sequence

import numpy as np
from scipy import stats

from . import corr


@dataclass
class BetaLR:
    a1: float
    b1: float
    a0: float
    b0: float
    n: int
    fitted: bool
    reason: str = ""

    def llr(self, cs: float) -> float:
        x = min(max(float(cs), 1e-4), 1 - 1e-4)
        p1 = max(stats.beta.pdf(x, self.a1, self.b1), 1e-12)
        p0 = max(stats.beta.pdf(x, self.a0, self.b0), 1e-12)
        return float(math.log(p1 / p0))


def fit_beta_lr(scores: Sequence[float], useful: Sequence[int],
                min_n: int = 100) -> BetaLR:
    s = np.asarray(scores, dtype=float)
    u = np.asarray(useful, dtype=int)
    n = len(s)
    if n < min_n:
        return BetaLR(1, 1, 1, 1, n, False, f"insufficient_samples({n}<{min_n})")
    s1, s0 = s[u == 1], s[u == 0]
    if len(s1) < 20 or len(s0) < 20:
        return BetaLR(1, 1, 1, 1, n, False, f"class_imbalance(n1={len(s1)},n0={len(s0)})")
    try:
        s1 = np.clip(s1, 1e-3, 1 - 1e-3)
        s0 = np.clip(s0, 1e-3, 1 - 1e-3)
        a1, b1, _, _ = stats.beta.fit(s1, floc=0, fscale=1)
        a0, b0, _, _ = stats.beta.fit(s0, floc=0, fscale=1)
        if not all(np.isfinite([a1, b1, a0, b0])):
            raise ValueError("non-finite params")
        return BetaLR(float(a1), float(b1), float(a0), float(b0), n, True, "ok")
    except Exception as e:
        return BetaLR(1, 1, 1, 1, n, False, f"fit_failed:{type(e).__name__}")


class SPRT:
    """F-3：拟合不可用则整体禁用，退回固定轮数；不许用 logit 兜底。"""

    def __init__(self, alpha: float = 0.05, beta: float = 0.10,
                 k_bar_c: float = 2.0, icc: float = corr.CONSERVATIVE_ICC,
                 beta_lr: Optional[BetaLR] = None, round_cap: int = 2,
                 max_abs_llr: float = 2.5):
        self.max_abs_llr = float(max_abs_llr)
        self.bounds = corr.inflate_boundaries(alpha, beta, k_bar_c, icc)
        self.lr = beta_lr
        self.round_cap = round_cap
        self.enabled = bool(beta_lr and beta_lr.fitted)
        self.llr = 0.0

    def step(self, consensus_score: float, round_idx: int) -> dict:
        if not self.enabled:
            dec = "round_cap" if round_idx + 1 >= self.round_cap else "continue"
            return {"llr_delta": 0.0, "llr_cum": 0.0,
                    "decision": dec, "mode": "disabled_fallback",
                    "A_prime": self.bounds["A_prime"], "B_prime": self.bounds["B_prime"],
                    "k_inf": self.bounds["k_inf"]}
        d = float(self.lr.llr(consensus_score))
        clipped = max(-self.max_abs_llr, min(self.max_abs_llr, d))
        self.clip_hits = getattr(self, "clip_hits", 0) + int(clipped != d)  # C-016
        d = clipped
        self.llr += d
        if self.llr >= self.bounds["A_prime"]:
            dec = "accept"
        elif self.llr <= self.bounds["B_prime"]:
            dec = "reject"
        elif round_idx + 1 >= self.round_cap:
            dec = "round_cap"
        else:
            dec = "continue"
        return {"llr_delta": d, "llr_cum": self.llr, "decision": dec, "mode": "sprt",
                "A_prime": self.bounds["A_prime"], "B_prime": self.bounds["B_prime"],
                "k_inf": self.bounds["k_inf"]}


def fit_from_records(records, min_n: int = 100) -> BetaLR:
    """records: [{"vote_share": float, "useful": 0/1}]"""
    s = [r["vote_share"] for r in records if r.get("vote_share") is not None
         and r["vote_share"] == r["vote_share"]]
    u = [int(r["useful"]) for r in records if r.get("vote_share") is not None
         and r["vote_share"] == r["vote_share"]]
    return fit_beta_lr(s, u, min_n=min_n)


def calibration_curve(scores, labels, bins=5):
    """P(correct | score bin) —— 校准曲线（P3-2）。"""
    import numpy as np
    s = np.asarray(scores, float); y = np.asarray(labels, float)
    edges = np.linspace(0, 1, bins + 1)
    out = []
    for i in range(bins):
        m = (s >= edges[i]) & (s < edges[i + 1] if i < bins - 1 else s <= edges[i + 1])
        n = int(m.sum())
        out.append({"lo": float(edges[i]), "hi": float(edges[i + 1]), "n": n,
                    "acc": float(y[m].mean()) if n else None,
                    "mean_score": float(s[m].mean()) if n else None})
    return out


class EmpiricalLR:
    """离散共识信号的按档经验似然比（C-013 预设的退路）。

    vote_share 在 k=3 时只有 {1/3, 2/3, 1} 三档，连续 Beta 拟合会退化；
    此时按档估计 P(score=档 | useful) / P(score=档 | not useful)，
    加 Laplace 平滑避免除零。
    """

    def __init__(self, records, alpha: float = 0.5):
        from collections import Counter
        cnt = {}
        tot = Counter()
        for r in records:
            s = round(float(r["vote_share"]), 4)
            u = int(r["useful"])
            cnt.setdefault(s, Counter())[u] += 1
            tot[u] += 1
        self.levels = sorted(cnt)
        self.alpha = alpha
        self.table = {}
        for s in self.levels:
            n1 = cnt[s][1] + alpha
            n0 = cnt[s][0] + alpha
            p1 = n1 / (tot[1] + alpha * len(self.levels))
            p0 = n0 / (tot[0] + alpha * len(self.levels))
            self.table[s] = float(math.log(p1 / p0))
        self.n = len(records)
        self.fitted = len(self.levels) >= 2 and tot[1] >= 20 and tot[0] >= 20
        self.reason = "ok" if self.fitted else f"insufficient(levels={len(self.levels)},n1={tot[1]},n0={tot[0]})"

    def llr(self, cs: float) -> float:
        s = round(float(cs), 4)
        if s in self.table:
            return self.table[s]
        if not self.table:
            return 0.0
        nearest = min(self.table, key=lambda x: abs(x - s))
        return self.table[nearest]


def choose_lr(records, min_n: int = 100, discrete_max_levels: int = 5):
    """似然模型选择。

    C-016 实测：vote_share 只有 3 档时 scipy beta.fit 仍返回 fitted=True，
    但似然极度尖峰（cs=1.0 处 LLR=+7.5），SPRT 一轮就 accept。
    「拟合成功」不等于「校准有效」。故：离散支撑优先经验似然比。
    """
    levels = len({round(float(r["vote_share"]), 4) for r in records
                  if r.get("vote_share") == r.get("vote_share")})
    if levels <= discrete_max_levels:
        el = EmpiricalLR(records)
        if el.fitted:
            return el, f"empirical(discrete_levels={levels})"
        return None, f"disabled({el.reason})"
    bl = fit_from_records(records, min_n=min_n)
    if bl.fitted:
        return bl, "beta"
    el = EmpiricalLR(records)
    if el.fitted:
        return el, "empirical"
    return None, f"disabled({bl.reason}; {el.reason})"
