from __future__ import annotations
"""成本记账（口径一）。本地模型按影子价格计入，绝不记 0。"""
from dataclasses import dataclass
from typing import Iterable, Sequence

from .schema import COST_MODEL_VERSION, CallRec


@dataclass(frozen=True)
class ModelPrice:
    model_key: str
    vendor: str
    model_family: str
    params_b: float
    alpha_usd_per_mtok: float
    beta_usd_per_mtok: float
    is_local: bool

    @property
    def cluster_id(self) -> str:
        return f"{self.vendor}:{self.model_family}"


def shadow_price(local: ModelPrice, api_pool: Sequence[ModelPrice]) -> tuple[float, float]:
    """冻结规则：取参数规模 >= 0.5x 本地模型的最便宜 API 模型价格。"""
    need = 0.5 * local.params_b
    cands = [m for m in api_pool if (not m.is_local) and m.params_b >= need]
    if not cands:
        raise ValueError(f"no api model with params_b >= {need} for shadow price")
    best = min(cands, key=lambda m: (m.alpha_usd_per_mtok + m.beta_usd_per_mtok))
    return best.alpha_usd_per_mtok, best.beta_usd_per_mtok


def effective_price(m: ModelPrice, api_pool: Sequence[ModelPrice]) -> tuple[float, float]:
    if m.is_local:
        return shadow_price(m, api_pool)
    return m.alpha_usd_per_mtok, m.beta_usd_per_mtok


def call_cost(m: ModelPrice, in_tokens: int, out_tokens: int,
              api_pool: Sequence[ModelPrice]) -> float:
    a, b = effective_price(m, api_pool)
    return a * in_tokens / 1e6 + b * out_tokens / 1e6


def run_cost(calls: Iterable[CallRec]) -> float:
    return sum(c.cost_usd for c in calls)


def solve_equal_cost_n(cost_of_n, c_sys: float, tol: float = 0.05,
                       n_max: int = 64) -> dict:
    """口径一 1.4：解出等成本基线样本数 N*。不许手挑。"""
    best = None
    for n in range(1, n_max + 1):
        c = cost_of_n(n)
        d = abs(c - c_sys)
        rel = d / c_sys if c_sys > 0 else float("inf")
        if rel <= tol:
            best = (n, c, rel, "exact")
            break
    if best is None:
        cands = [(abs(cost_of_n(n) - c_sys) / max(c_sys, 1e-12), n, cost_of_n(n))
                 for n in range(1, n_max + 1)]
        rel, n, c = min(cands)
        quality = "approximate" if rel <= 0.10 else "out_of_tolerance"
        best = (n, c, rel, quality)
    n, c, rel, q = best
    return {"N_star": n, "C_baseline": c, "rel_gap": rel,
            "equal_cost_quality": q, "cost_ratio": c / c_sys if c_sys > 0 else None,
            "cost_model_version": COST_MODEL_VERSION}


def c_unit(calls_per_question: Sequence[Sequence[CallRec]]) -> float:
    """C_unit：主模型每题单次贪心的平均成本。"""
    tot = [sum(c.cost_usd for c in q) for q in calls_per_question]
    return sum(tot) / len(tot) if tot else 0.0
