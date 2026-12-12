# -*- coding: utf-8 -*-
"""三值统一判定（口径三 v3.4.0）—— 全仓唯一的「答案等价」入口。

归宗后定稿的三条硬约束（见 docs/CHANGELOG.md C-082）：

1. **三值**：True / False / None。None 表示「不可判」，永远不得折成 False。
   一个把「我解析不了」记为「模型答错」的判定器，会把它自己的缺陷
   变成模型的能力缺陷——主实验 230 题里，归档布尔与统一判定器不一致的条目正是这么来的
（3.4.0 实测：E2 臂 5 条、v10 臂 25 条，逐条见 runs/audit/rejudge_transitions.json）。

2. **题型感知**：先由 gold 的形状推断题型（`verdict.kind_of`），再走对应 tier。
   **禁止跨题型兜底**。自定义修复器先跑数值判定，会把 `\\sqrt{5}` 与 `5`、
   `2k` 与 `2`、`\\frac{7}{2}` 与 `7` 判成相等——那是用格式相似冒充语义等价。

3. **只判等价，不猜答案**。抽取失败、解析失败、信息被截断，一律 None。

用法：
    from core.judge import judge
    judge(r"\\(\\frac{3}{2}\\)", r"\\frac{3}{2}")   -> (True,  'symbolic|normalized_equal')
    judge("5",            r"\\sqrt{5}")             -> (False, 'symbolic|sympy')
    judge("ABCD",         "B")                      -> (None,  'choice|parse_fail')
"""
from __future__ import annotations

from typing import Optional

from . import verdict as V

JUDGE_VERSION = "3.7.0"


def judge(pred, gold, kind: Optional[str] = None,
          n_choices: Optional[int] = None,
          answer_type: Optional[str] = None,
          answer_format: Optional[str] = None) -> tuple[Optional[bool], str]:
    """返回 (三值, reason)。reason 形如 "<kind>|<detail>"，便于事后归因。"""
    if pred is None or str(pred).strip() == "":
        return None, "pred_missing"
    if gold is None or str(gold).strip() == "":
        return None, "gold_missing"

    k = kind or V.kind_of(gold, n_choices, answer_type)

    if k == "choice":
        c, r = V.judge_choice(pred, gold, n_choices)
        return c, f"choice|{r}"

    if k == "numeric":
        # 数值 tier 只接受两种 pred：纯数值字面量，或含单个数字的散文。
        # 含数学记号（\sqrt{5}、\frac{a}{b}）的 pred 一律走符号 tier，
        # 否则 canon_number 会把根号里的 5 抓出来当答案——这正是旧修复器的过信用。
        # `x=5` 的赋值前缀由 core/numeric.py 的显式规则处理（不再靠 findall 抓数字）。
        if not V.is_plain_number(pred) and V.has_math_notation(pred):
            c, r = V.judge_symbolic(pred, gold)
            return c, f"numeric|pred_symbolic_{r}"
        c, r = V.judge_numeric(pred, gold)
        # C-089：解析失败（div_zero / number_out_of_range）不得因为"两边长得一样"
        # 就升级成判等——`1/0` 与自己相等，但那不是"答案正确"。
        if c is None and r not in ("div_zero", "number_out_of_range", "empty") \
                and V.norm_exact(pred) == V.norm_exact(gold):
            return True, "numeric|normalized_equal"
        return c, f"numeric|{r}"

    if k == "symbolic":
        # C-093：统一走 symbolic_equivalent（区间/有限集/赋值式/sympy 一层到底），
        # 不再先比 canon_set——那会把 "[0,1] vs [1,1]" 这类可证不等的报成不可判。
        c, r = V.symbolic_equivalent(pred, gold, answer_format)
        return c, f"symbolic|{r}"

    # text：只有完全同形才算对，否则不可判——不拿「看起来像」充数
    if V.norm_exact(pred) == V.norm_exact(gold):
        return True, "text|equal"
    return None, "text|undecidable"


def answers_equivalent(a, b, answer_type: str = "numeric", answer_format=None):
    """**无方向**的答案等价，投票层用这个（judge 有 pred/gold 角色，不适合归并）。

    C-089（H5）：实现在 core/verdict.py（judge 依赖 verdict，不能反向 import），
    这里只作为对外统一入口导出，避免调用方各自拼一套等价关系。
    """
    return V.answers_equivalent(a, b, answer_type, answer_format)


def judge_arm(pred, gold, n_choices: Optional[int] = None,
              answer_type: Optional[str] = None,
              answer_format: Optional[str] = None) -> dict:
    """单臂单题的判定记录。字段与 runs/audit/rejudge_230.json 对齐。"""
    c, r = judge(pred, gold, n_choices=n_choices, answer_type=answer_type,
                 answer_format=answer_format)
    return {"ok": c, "reason": r,
            "answer_format": "auto" if answer_format is None else answer_format,
            "pred": None if pred is None else str(pred),
            "gold": None if gold is None else str(gold),
            "kind": r.split("|", 1)[0], "judge_version": JUDGE_VERSION}


def judge_majority(values, gold, answer_type="numeric", tie_prefer=None, n_choices=None,
                   answer_format=None, vote_policy="exact_keys", precision=None):
    """一次调用完成「投票 + 判分」，从结构上杜绝把规范化键当答案回喂判定器。

    返回 (VoteResult, ok, reason)；ok 为 True/False/None。
    """
    from core.verdict import majority_vote

    # 口径声明（C-095）：默认 exact_keys 下 answer_format 只作用于判分，不参与并桶，
    # 因此改格式不会改动 C-095 的 2:1 两桶结论。
    # C-101：vote_policy="complete_link" 是**显式可选**的投票政策，按判定器等价关系
    # 完全连接并桶（入桶需与组内每个成员等价）；它属于投票政策，不改变判分语义，
    # 也不并入 JUDGE_VERSION。
    # C-107：精度政策同样只作用于「等价关系」与「代表值判分」，不参与聚合，
    # 也不把 gold 引入投票；precision=None 时行为与历史完全一致。
    vote = majority_vote(values, answer_type, tie_prefer, answer_format, vote_policy,
                         precision=precision)
    if precision is None:
        ok, reason = judge(vote.representative, gold, answer_type=answer_type,
                           n_choices=n_choices, answer_format=answer_format)
    else:
        from core import precision as _P
        pol = (precision if isinstance(precision, dict) and "policy" in precision
               else _P.resolve(precision, answer_type))
        ok, reason = _P.equivalent(vote.representative, gold, pol)
        reason = f"{pol['policy']}|{reason}"
    return vote, ok, reason
