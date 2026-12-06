from __future__ import annotations
"""答错判定（口径三 v1.1.0）。

v1.1.0 修正（证据 docs/CHANGELOG.md C-005）：
  - 分数 a/b 与 \frac{a}{b} 被截断成第一个整数 -> 改为整体解析
  - Unicode 减号 U+2212/U+2013/U+2014 未归一 -> 符号翻转
  - 多个数字时静默取第一个 -> 改为 ambiguous -> None
  - 选项提取在单词内部抠字母（"Because" -> B）-> 改为边界匹配
  - 弱匹配一律 None，不判错（延续 None != False 原则）
"""
import re
import unicodedata
from typing import Callable, Optional

RTOL = 1e-3
ATOL = 1e-3

_MINUS = {"\u2212": "-", "\u2013": "-", "\u2014": "-", "\u2010": "-", "\u2011": "-",
          "\uff0d": "-"}
_PREFIXES = ["the answer is", "answer:", "final answer:", "答案是", "答案：", "答案:",
             "故选", "所以选", "因此选", "正确答案是", "正确选项是", "选项", "選項"]
_EXPLICIT = r"(?:答案|選項|选项|answer\s*is|answer\s*:|选|選)\s*[:：]?\s*"


def norm(s: str) -> str:
    if s is None:
        return ""
    s = unicodedata.normalize("NFKC", str(s)).strip().lower()
    for k, v in _MINUS.items():
        s = s.replace(k, v)
    s = re.sub(r"\s+", "", s)
    return s.rstrip(".。，,;；")


def strip_prefix(s: str) -> str:
    t = str(s) if s is not None else ""
    t = unicodedata.normalize("NFKC", t)
    for k, v in _MINUS.items():
        t = t.replace(k, v)
    t2 = t.strip()
    changed = True
    while changed:
        changed = False
        for p in _PREFIXES:
            if t2.lower().startswith(p):
                t2 = t2[len(p):].lstrip(" :：")
                changed = True
    return t2


def canon_number(s: str) -> tuple[Optional[float], bool, str]:
    """返回 (值, 是否带百分号, 原因)。不做单位换算，只如实记录。"""
    t = strip_prefix(s)
    is_pct = ("%" in t) or ("％" in t)
    t = t.replace("%", "").replace("％", "")
    t = re.sub(r"\\(?:d)?frac\s*\{([^{}]+)\}\s*\{([^{}]+)\}",
               lambda m: f"({m.group(1)})/({m.group(2)})", t)
    t = re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "", t)
    t = t.strip().strip("$").strip()
    m = re.fullmatch(r"\(?\s*([-+]?\d+(?:\.\d+)?)\s*\)?\s*/\s*\(?\s*([-+]?\d+(?:\.\d+)?)\s*\)?",
                     t.replace(" ", ""))
    if m:
        num, den = float(m.group(1)), float(m.group(2))
        if abs(den) < 1e-12:
            return None, is_pct, "div_zero"
        return num / den, is_pct, "fraction"
    nums = re.findall(r"[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?", t)
    if len(nums) == 0:
        return None, is_pct, "no_number"
    if len(nums) > 1:
        return None, is_pct, "ambiguous_number"
    try:
        return float(nums[0]), is_pct, "single"
    except ValueError:
        return None, is_pct, "parse_fail"


def judge_numeric(pred: str, gold: str) -> tuple[Optional[bool], str]:
    p, pp, rp = canon_number(pred)
    g, gp, rg = canon_number(gold)
    if p is None or g is None:
        return None, rp if p is None else rg
    unit = "unit_mismatch" if pp != gp else ""
    if abs(g) < 1e-12:
        ok = abs(p) <= ATOL
    else:
        ok = (abs(p - g) / max(1.0, abs(g))) <= RTOL
    reason = "exact" if ok else "tol"
    return ok, (f"{reason}|{unit}" if unit else reason)


def extract_choice(s: str, n_choices: Optional[int] = None) -> Optional[str]:
    """只有强匹配才返回字母；弱匹配返回 None（不从单词里抠）。"""
    letters = "ABCDEFGHIJ" if not n_choices else "ABCDEFGHIJ"[:n_choices]
    cls = "[" + letters + "]"
    t = unicodedata.normalize("NFKC", str(s or "")).strip()
    bare = re.sub(r"[\s\.。，,;；:：()\[\]]", "", t).upper()
    if len(bare) == 1 and bare in letters:
        return bare
    m = re.search(_EXPLICIT + cls, t, flags=re.IGNORECASE)
    if m:
        return m.group(1).upper() if m.lastindex else m.group(0)[-1].upper()
    m = re.search(r"[\(\[]\s*" + cls + r"\s*[\)\]]", t)
    if m:
        return m.group(1).upper()
    m = re.search(r"(?<![A-Za-z0-9])" + cls + r"(?![A-Za-z0-9])", t.upper())
    if not m:
        return None
    cands = re.findall(r"(?<![A-Za-z0-9])" + cls + r"(?![A-Za-z0-9])", t.upper())
    if len(set(cands)) != 1:
        return None
    return None if len(t) > 12 else m.group(1).upper()


def judge_choice(pred: str, gold: str, n_choices: Optional[int] = None) -> tuple[Optional[bool], str]:
    gp = extract_choice(gold, n_choices)
    pp = extract_choice(pred, n_choices)
    if gp is None:
        return None, "gold_parse_fail"
    if pp is None:
        return None, "parse_fail"
    ok = (pp == gp)
    return ok, "exact" if ok else "choice_mismatch"


def judge_symbolic(pred: str, gold: str) -> tuple[Optional[bool], str]:
    try:
        import sympy as sp
        a = sp.sympify(strip_prefix(pred))
        b = sp.sympify(strip_prefix(gold))
        ok = bool(sp.simplify(a - b) == 0)
        return ok, "sympy" if ok else "symbolic_diff"
    except Exception:
        ok = norm(pred) == norm(gold)
        return ok, "normalized_fallback" if ok else "symbolic_mismatch"


def judge_code(pred: str, runner: Optional[Callable[[str], bool]]) -> tuple[Optional[bool], str]:
    if runner is None:
        return None, "no_runner"
    try:
        ok = bool(runner(pred))
        return ok, "code_tests" if ok else "code_fail"
    except Exception:
        return None, "code_exception"


def judge_open(pred: str, gold: str, adjudicators: Optional[list[str]] = None,
               votes: Optional[list[bool]] = None) -> tuple[Optional[bool], str]:
    if votes is None or len(votes) < 2:
        return None, "judge_missing"
    if len(set(adjudicators or [])) < 2:
        raise ValueError("T3 requires >=2 distinct adjudicator vendors")
    if all(votes):
        return True, "judge_agree"
    if not any(votes):
        return False, "judge_agree"
    return None, "judge_disagree"


def stable_class(corrects: list[Optional[bool]]) -> dict:
    none_n = sum(1 for x in corrects if x is None)
    cc = sum(1 for x in corrects if x is True)
    n = len(corrects)
    if n != 5 or none_n >= 2:
        cls = "discard"
    elif cc == 0:
        cls = "stable_wrong"
    elif cc == 5:
        cls = "stable_correct"
    else:
        cls = "unstable"
    return {"n": n, "correct_count": cc, "none_count": none_n, "class": cls}


def dispatch(answer_type: str, pred: str, gold: str, **kw) -> tuple[Optional[bool], str, str]:
    at = (answer_type or "").lower()
    if at == "numeric":
        c, r = judge_numeric(pred, gold); return c, r, "t1"
    if at == "choice":
        c, r = judge_choice(pred, gold, kw.get("n_choices")); return c, r, "t1"
    if at == "code":
        c, r = judge_code(pred, kw.get("runner")); return c, r, "t1"
    if at == "symbolic":
        c, r = judge_symbolic(pred, gold); return c, r, "t2"
    c, r = judge_open(pred, gold, kw.get("adjudicators"), kw.get("votes"))
    return c, r, "t3"



def judge_from_text(answer_type, text, gold, n_choices=None,
                    allow_short_last_line=True, **kw):
    """真实输出入口：先抽取再判定。返回 (correct, reason, tier, strategy)。"""
    from . import extract
    if answer_type == "choice":
        val, strat = extract.extract_choice(text, n_choices)
    elif answer_type in ("numeric", "symbolic"):
        val, strat = extract.extract_answer(text, answer_type, n_choices,
                                            allow_short_last_line)
    else:
        val, strat = text, "raw"
    if val is None:
        tier = "t3" if answer_type == "open" else "t1"
        return None, "extract_fail:" + strat, tier, strat
    c, r, tier = dispatch(answer_type, val, gold, **kw)
    return c, r, tier, strat


def normalize_answer(text, answer_type: str = "numeric") -> str:
    """投票用的规范化键（C-024）。

    原实现直接对原始字符串计数，导致 `72°` 与 `72`、`\\(83\\)。` 与 `83`
    被当作不同答案，把本应一致的票拆散。此处按数值规范化。
    """
    if text is None:
        return ""
    if answer_type == "choice":
        c = extract_choice(text)
        return c or norm(text)
    v, is_pct, why = canon_number(text)
    if v is None:
        return "t:" + norm(text)
    if is_pct:
        return "p:%.6g" % v
    return "n:%.6g" % v


def majority_vote(values, answer_type: str = "numeric", tie_prefer=None):
    """先规范化再投票；返回 (代表值, 规范化键, 票数分布)。"""
    from collections import Counter
    pairs = [(v, normalize_answer(v, answer_type)) for v in values if v is not None]
    if not pairs:
        return None, None, {}
    cnt = Counter(k for _, k in pairs)
    top = cnt.most_common()
    key = top[0][0]
    if len(top) > 1 and top[0][1] == top[1][1] and tie_prefer is not None:
        tk = normalize_answer(tie_prefer, answer_type)
        if tk in cnt:
            key = tk
    rep = next(v for v, k in pairs if k == key)
    return rep, key, dict(cnt)
