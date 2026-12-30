"""投票 / 归并 / 平票（PREREG §5；lsdata README §11.6）。

规则（冻结）：
  1. 等价归并：按出现顺序贪心聚类；与已有类代表等价即并入（answers_equivalent）。
     不假定等价关系可传递 —— 顺序固定，逐次记 equiv_merges。
  2. plurality：出现最多的类胜（不要求 >N/2）。
  3. 平票：只在最高票类里取「最早出现」的那个（idxs[0] 最小）。
  4. tie_type（按序判）：T2 有 parse_fail → T4 全散 → T3 无多数并列最大 → T1 其余。
"""
from __future__ import annotations

from typing import Optional, Sequence

from .judge import answers_equivalent, judge


def _is_empty(v) -> bool:
    return v is None or str(v).strip() == ""


def cluster_equivalence(values: Sequence, answer_type: str = "numeric",
                        answer_format=None) -> dict:
    """按出现顺序贪心聚类，返回 {classes, equiv_merges}。

    classes: [{"rep": 代表值, "idxs": [下标...], "values": [原值...]}]
    equiv_merges: [[rep, merged_value], ...]（顺序即发生顺序）
    """
    classes: list = []
    merges: list = []
    for i, v in enumerate(values):
        if _is_empty(v):
            classes.append({"rep": None, "idxs": [i], "values": [v], "parse_fail": True})
            continue
        placed = False
        for c in classes:
            if c.get("parse_fail"):
                continue
            try:
                ok, _why = answers_equivalent(v, c["rep"], answer_type, answer_format)
            except Exception:
                ok = None
            if ok is True:
                c["idxs"].append(i)
                c["values"].append(v)
                merges.append([c["rep"], v])
                placed = True
                break
        if not placed:
            classes.append({"rep": v, "idxs": [i], "values": [v]})
    return {"classes": classes, "equiv_merges": merges}


def _tie_type(classes, n_values: int) -> Optional[str]:
    if not classes:
        return None
    top = max(len(c["idxs"]) for c in classes)
    tied = [c for c in classes if len(c["idxs"]) == top]
    if len(tied) <= 1:
        return None
    if any(c.get("parse_fail") for c in classes):
        return "T2"
    if len(classes) == n_values and n_values > 1:
        return "T4"
    if top * 2 <= n_values:
        return "T3"
    return "T1"


def vote(values: Sequence, answer_type: str = "numeric", answer_format=None,
         gold: Optional[str] = None, n_choices: Optional[int] = None) -> dict:
    """返回：{rep, ok, reason, counts, tie, tie_type, winner_idxs, earliest_idx,
    classes, equiv_merges, tie_contains_correct}。"""
    vals = list(values)
    n = len(vals)
    cl = cluster_equivalence(vals, answer_type, answer_format)
    classes = cl["classes"]
    if not classes:
        return {"rep": None, "ok": None, "reason": "empty", "counts": [],
                "tie": False, "tie_type": None, "winner_idxs": [],
                "earliest_idx": None, "classes": [], "equiv_merges": [],
                "tie_contains_correct": None}

    top = max(len(c["idxs"]) for c in classes)
    tied = [c for c in classes if len(c["idxs"]) == top]
    # 平票 → 取最早出现者（idxs[0] 最小）
    winner = min(tied, key=lambda c: c["idxs"][0])
    tie = len(tied) > 1
    ttype = _tie_type(classes, n)

    ok = reason = None
    if gold is not None:
        if winner.get("parse_fail") or winner["rep"] is None:
            ok, reason = None, "pred_missing"
        else:
            try:
                ok, reason = judge(winner["rep"], gold, answer_type=answer_type,
                                   n_choices=n_choices)
            except Exception as e:  # 判定器异常不得折成 False
                ok, reason = None, f"judge_error:{type(e).__name__}"

    tie_contains_correct = None
    if tie and gold is not None:
        tie_contains_correct = False
        for c in tied:
            if c["rep"] is None:
                continue
            try:
                c_ok, _ = judge(c["rep"], gold, answer_type=answer_type, n_choices=n_choices)
            except Exception:
                c_ok = None
            if c_ok is True:
                tie_contains_correct = True
                break

    counts = sorted([{"rep": c["rep"], "n": len(c["idxs"]), "idxs": c["idxs"]}
                     for c in classes], key=lambda z: (-z["n"], z["idxs"][0]))
    return {
        "rep": winner["rep"],
        "ok": ok,
        "reason": reason,
        "counts": counts,
        "tie": tie,
        "tie_type": ttype,
        "winner_idxs": winner["idxs"],
        "earliest_idx": winner["idxs"][0],
        "classes": classes,
        "equiv_merges": cl["equiv_merges"],
        "tie_contains_correct": tie_contains_correct,
    }