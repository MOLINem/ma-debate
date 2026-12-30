from __future__ import annotations
"""预算与等成本口径（口径 v1.1，docs/PREREG.md §4）。

- wtok = in_tokens + 2 * out_tokens（价格无关；cache_hit 不减免）
- 预算档 B_k = k * w̄，k ∈ {1, 4, 8}；主检验 k = 8
- 匹配质量沿用 core/cost.py::solve_equal_cost_n 的分级（0.05 / 0.10）
- 硬断言：Σwtok <= B_k，违反即 fail，不落盘
"""
from dataclasses import dataclass
from typing import Iterable, Optional

GAMMA = 2.0
# 样本外初值：v3-full-002/003 + v4b-50 的 deepseek-flash 单次调用均值 ≈438，取整到 10。
# pilot 后按实测重估（PREREG §4 / §8）。
WREF_DEFAULT = 440.0
TIERS = (1, 4, 8)
MAIN_TIER = 8
EXACT_TOL = 0.05
APPROX_TOL = 0.10

# 反复触发闸（全文口径，PREREG §4）
ROUTE_PER_Q = 1
DISTRACTORS_PER_ROUND = 1
GAP_PER_FLAG = 1
GAP_NEW_MEMBERS = 2
TIMEOUT_S = 60


def wtok(in_tokens: int, out_tokens: int, gamma: float = GAMMA) -> float:
    return float(in_tokens) + gamma * float(out_tokens)


def wtok_of_call(rec) -> float:
    """CallRec 或 dict 均可。cache_hit 不减免（预算按原始 in/out 计）。"""
    if isinstance(rec, dict):
        return wtok(rec.get("in_tokens", 0) or 0, rec.get("out_tokens", 0) or 0)
    return wtok(getattr(rec, "in_tokens", 0) or 0, getattr(rec, "out_tokens", 0) or 0)


def total_wtok(recs: Iterable) -> float:
    return float(sum(wtok_of_call(r) for r in recs))


@dataclass(frozen=True)
class Budget:
    k: int
    wref: float = WREF_DEFAULT

    @property
    def B(self) -> float:
        return float(self.k) * float(self.wref)


def quality_of(rel_gap: Optional[float]) -> str:
    """与 solve_equal_cost_n 的 equal_cost_quality 同分级。"""
    if rel_gap is None:
        return "out_of_tolerance"
    if rel_gap <= EXACT_TOL:
        return "exact"
    if rel_gap <= APPROX_TOL:
        return "approximate"
    return "out_of_tolerance"


def rel_gap(total: float, B: float) -> Optional[float]:
    if B <= 0:
        return None
    return abs(total - B) / B


def n_from_budget(B: float, per_sample_wtok: float) -> int:
    """向下取整的样本数（至少 1）。"""
    if per_sample_wtok <= 0:
        return 1
    return max(1, int(B // per_sample_wtok))


def check(total: float, B: float, raise_on_over: bool = True) -> dict:
    """预算守恒断言。返回 {ok,total,B,rel_gap,quality}；超支且 raise_on_over 时抛错。"""
    gap = rel_gap(total, B)
    out = {"ok": total <= B + 1e-9, "total_wtok": total, "B": B,
           "rel_gap": gap, "quality": quality_of(gap)}
    if not out["ok"] and raise_on_over:
        raise AssertionError(
            f"budget exceeded: total_wtok={total:.1f} > B={B:.1f}")
    return out


class RepeatOverhead(AssertionError):
    pass


def check_repeat_overhead(counts: dict) -> dict:
    """反复触发闸：route/distractor/gap 的次数上限（PREREG §4）。"""
    bad = []
    if counts.get("route", 0) > ROUTE_PER_Q:
        bad.append(f"route={counts['route']}>{ROUTE_PER_Q}")
    if counts.get("distractors", 0) > DISTRACTORS_PER_ROUND:
        bad.append(f"distractors={counts['distractors']}>{DISTRACTORS_PER_ROUND}")
    if counts.get("gap_per_flag", 0) > GAP_PER_FLAG:
        bad.append(f"gap_per_flag={counts['gap_per_flag']}>{GAP_PER_FLAG}")
    if counts.get("gap_new_members", 0) > GAP_NEW_MEMBERS:
        bad.append(f"gap_new_members={counts['gap_new_members']}>{GAP_NEW_MEMBERS}")
    return {"repeat_overhead": bool(bad), "reasons": bad}