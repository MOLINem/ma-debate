# -*- coding: utf-8 -*-
"""judge 3.3.1 的数值层快照 —— 只用于版本对账，**不参与任何生产路径**。

为什么留着：C-089 的核心主张是"3.4.0 是防错不是改判"，证据是"同一批 460 条归档答案，
3.3.1 与 3.4.0 判定差异 0 条"。这条证据必须能从仓库里复算，不能靠会话里的临时脚本。

约束：
  * 本模块只被 `exp/eval/rejudge_transitions.py` 在算 `version_pairs` 时导入；
  * 生产路径（core/）不得 import 它，CI 的"判定逻辑单源"门控也不应把它算进去；
  * 内容逐字取自 3.3.1（`canon_number` / `judge_numeric` / `is_plain_number`），
    改动请连版本号一起改，否则对账结论失效。
"""
from __future__ import annotations

import re
from fractions import Fraction
from typing import Optional

from core import verdict as NV

LEGACY_JUDGE_VERSION = "3.3.1"
RTOL_OLD = 1e-3
ATOL_OLD = 1e-3


def canon_number_old(s: str):
    """3.3.1 的 canon_number：先剥 LaTeX，再 findall 抓数字，最后一律 float。"""
    t = NV.strip_latex(NV.strip_prefix(s))
    is_pct = ("%" in t) or ("％" in t)
    if "%" in t or "％" in t:
        t = t.replace("%", "").replace("％", "")
        _pct = 0.01
    else:
        _pct = 1
    t = re.sub(r"\\(?:d)?frac\s*\{([^{}]+)\}\s*\{([^{}]+)\}",
               lambda m: f"({m.group(1)})/({m.group(2)})", t)
    t = re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "", t)
    t = t.strip().strip("$").strip()
    m = re.fullmatch(r"\(?\s*([-+]?\d+(?:\.\d+)?)\s*\)?\s*/\s*\(?\s*([-+]?\d+(?:\.\d+)?)\s*\)?",
                     t.replace(" ", ""))
    if m:
        _a, _b = m.group(1), m.group(2)
        if re.fullmatch(r"[-+]?\d+", _a) and re.fullmatch(r"[-+]?\d+", _b):
            num, den = int(_a), int(_b)
            if den == 0:
                return None, is_pct, "div_zero"
            q = Fraction(num, den)
            return _pct * (q.numerator if q.denominator == 1 else q), is_pct, "fraction"
        num, den = float(_a), float(_b)
        if abs(den) < 1e-12:
            return None, is_pct, "div_zero"
        return _pct * num / den, is_pct, "fraction"
    nums = re.findall(r"[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?", t)
    if len(nums) == 0:
        return None, is_pct, "no_number"
    if len(nums) > 1:
        return None, is_pct, "ambiguous_number"
    tok = nums[0]
    try:
        if re.fullmatch(r"[-+]?\d+", tok):
            return _pct * int(tok), is_pct, "single"
        if re.fullmatch(r"[-+]?\d+\.0+", tok):
            return _pct * int(tok.split(".")[0]), is_pct, "single"
        return _pct * float(tok), is_pct, "single"
    except ValueError:
        return None, is_pct, "parse_fail"


def judge_numeric_old(pred: str, gold: str):
    """3.3.1：分母钉在 gold 上的相对容差 + |gold|<1 时的绝对 1e-3 后门。"""
    p, pp, rp = canon_number_old(pred)
    g, gp, rg = canon_number_old(gold)
    if p is None or g is None:
        return None, rp if p is None else rg
    unit = "unit_mismatch" if pp != gp else ""
    _EXACT = (int, Fraction)
    if isinstance(g, _EXACT) and isinstance(p, _EXACT):
        return (bool(p == g), "exact" if p == g else "exact_mismatch")
    try:
        if abs(g) < 1e-12:
            ok = abs(p) <= ATOL_OLD
        elif isinstance(g, int) and isinstance(p, int):
            ok = (p == g)
        elif abs(g - round(g)) < 1e-9 and abs(p - round(p)) < 1e-9:
            ok = (p == g)
        else:
            ok = (abs(p - g) / max(1.0, abs(g))) <= RTOL_OLD
    except (OverflowError, ValueError):
        return None, "overflow_old"
    reason = "tol" if ok else "tol_mismatch"
    return ok, (f"{reason}|{unit}" if unit else reason)


def judge_old(pred, gold, kind: Optional[str] = None,
              n_choices: Optional[int] = None,
              answer_type: Optional[str] = None):
    """3.3.1 的 judge：只把数值 tier 换成旧实现，其余 tier 与 3.4.0 相同。"""
    if pred is None or str(pred).strip() == "":
        return None
    if gold is None or str(gold).strip() == "":
        return None
    k = kind or NV.kind_of(gold, n_choices, answer_type)
    if k == "choice":
        return NV.judge_choice(pred, gold, n_choices)[0]
    if k == "numeric":
        t = NV.strip_latex(NV.strip_prefix(pred)).strip()
        plain = bool(NV._PLAIN_FRAC.match(t)) or bool(NV._PLAIN_NUM.match(t))
        if not plain and NV.has_math_notation(pred):
            return NV.judge_symbolic(pred, gold)[0]
        c, _r = judge_numeric_old(pred, gold)
        if c is None and NV.norm_exact(pred) == NV.norm_exact(gold):
            return True
        return c
    if k == "symbolic":
        if NV.norm_exact(pred) == NV.norm_exact(gold):
            return True
        cp, cg = NV.canon_set(pred), NV.canon_set(gold)
        if cp is not None and cg is not None:
            return True if cp == cg else None
        return NV.judge_symbolic(pred, gold)[0]
    return True if NV.norm_exact(pred) == NV.norm_exact(gold) else None