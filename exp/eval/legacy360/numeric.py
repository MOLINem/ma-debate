# -*- coding: utf-8 -*-
"""严格数值字面量解析 + 对称容差（judge 3.4.0，C-089）。

这个模块只做一件事：把**整串**文本解析成精确有理数，或者明确拒绝。
它是「数值等价」的唯一来源——`judge_numeric`、`normalize_answer` 的数值键、
`answers_equivalent` 的数值分支都走这里，不允许第二份正则、不允许 `findall`。

三条设计约束（对应 C-089 的 H1/H2/H3）：

1. **只认整串**。`\\sqrt{5}`、`x=5`、`1/2/3`、`5 或 6` 一律不是数值字面量。
   旧实现用 `findall` 从任意串里抓最后一个数字，于是 `\\sqrt{5}` 与 `5` 得到同一个键、
   在投票里并成一票（判定器明明判它们不等）。用格式相似冒充语义等价，就是这么来的。

2. **不先转 float**。科学计数法用「整数 × 10^k」精确构造，`1e999` 是 10^999 而不是 inf，
   于是 `round(inf)` 那种 `OverflowError` 从源头上不存在。构造之前先查位数与指数上限。

3. **容差对称**。`|p-g| <= max(ATOL, RTOL*max(|p|,|g|))`。
   旧公式 `|p-g| / max(1.0, |g|) <= RTOL` 把分母钉在 gold 上，方向决定结论
   （999.5 vs 1000.5 正向判等、反向判不等）；而且 |gold|<1 时退化成绝对 1e-3，
   `0` 与 `0.000544` 被判相等。ATOL 取 0，零附近的判等一律由相对容差决定。

保留的行为（回归重点）：
   1/2  vs 0.5          -> True   （值相等，与语法无关）
   1/4  vs 25%          -> True   （百分号按 1/100 折算）
   1/3  vs 0.333333333333 -> True （一边近似语法 -> 对称容差）
   10000 vs 10001       -> False  （两边都是精确整数，禁用容差）
   1x/3x 两个不同分数    -> False  （两边都是精确语法）
   0    vs 0.000544     -> False  （ATOL=0）
   1.0000 vs 1.0009     -> True   ；1.0000 vs 1.0018 -> False（容差不传递）
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from fractions import Fraction
from typing import Optional, Tuple

# 容差一律用有理数，避免大整数在容差里被重新转回 float。
ATOL = Fraction(0)
RTOL = Fraction(1, 1000)

# 资源上限：必须在构造大整数**之前**判断，否则 1e999999999 会把内存打穿。
MAX_DIGITS = 4000
# 为什么是 4000 而不是 20000：CPython 的 int<->str 转换有 4300 位硬上限
# （sys.set_int_max_str_digits），超过就抛 ValueError 而不是返回我们约定的原因码。
# 把语义上限设在它之下，解析器的行为就不依赖解释器设置；_int_from_digits 仍兜住
# ValueError，作为解释器上限被调低时的保险。
MAX_EXP = 4000
MAX_BITS = 200000

_INT_RE = re.compile(r"^[+-]?\d+$")
# 分数两侧允许小数字面量（C-090：3.3.1 支持 1.5/2.5，3.4.0 首版收窄成了整数，
# 属于回归。宽窄应该只由"是否整串"决定，不由"分子是不是整数"决定。）
_DECNUM = r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)"
_FRAC_RE = re.compile(r"^\(?(" + _DECNUM + r")\)?\s*/\s*\(?(" + _DECNUM + r")\)?$")
_DEC_RE = re.compile(r"^[+-]?(?:(?:\d+\.\d*)|(?:\.\d+))(?:[eE][+-]?\d+)?$")
_SCI_RE = re.compile(r"^[+-]?\d+[eE][+-]?\d+$")
_THOUSANDS = re.compile(r"(?<=\d),(?=\d{3}(?!\d))")
# 显式的赋值前缀约定：`x=5` / `n = 5` 视作 5。
# 旧实现得到这个行为是靠 findall 从任意串里抓数字，于是 `\sqrt{5}` 也变成 5；
# 这里把约定写死成"单个字母 + 等号"，范围之外一律不认。
_ASSIGN = re.compile(r"^[A-Za-z]\s*=\s*")
# unicode 负号/破折号统一成 ASCII '-'（U+2212 在 NFKC 下**不会**被折叠）
_MINUS_MAP = {"\u2212": "-", "\u2013": "-", "\u2014": "-", "\ufe63": "-", "\uff0d": "-"}
# 散文模式：只允许"没有数学记号的文本里恰好一个数"。
# 旧实现靠 findall 从**任意**串里抓数，于是 `\sqrt{5}` 也变成 5；
# 这里用两张网把它收窄：出现记号就拒绝，数字必须与字母/数字相邻判定通过。
_PROSE_MATH = re.compile(r"[\\^=+*/()\[\]{}<>√∞∑∫∂]")
_PROSE_TOK = re.compile(r"(?<![0-9A-Za-z.])([+-]?\d+(?:\.\d+)?)(?![0-9A-Za-z.])")


@dataclass(frozen=True)
class NumericLiteral:
    """一个解析成功的数值字面量。

    value        精确有理数（整数也用它表示，分母为 1）
    has_percent  原文是否带百分号（保留，便于归因/告警）
    exact_syntax 是否是精确语法（整数或 a/b 分数字面量）。
                 十进制/科学计数法算"近似语法"——它们通常已经是舍入过的结果，
                 所以允许对称容差；两个精确语法之间不允许容差。
    """
    value: Fraction
    has_percent: bool
    exact_syntax: bool


def scrub(text) -> Tuple[str, bool]:
    """剥掉定界符/单位噪声，返回 (纯化后的串, 是否带百分号)。

    只做与语义无关的清洗：LaTeX 定界符、千分位、最外层括号、空白。
    """
    t = unicodedata.normalize("NFKC", str(text or "")).strip()
    for k, v in _MINUS_MAP.items():
        t = t.replace(k, v)
    for s in (r"\left", r"\right", r"\,", r"\;", r"\!", r"\ ", r"~"):
        t = t.replace(s, " ")
    t = t.replace("$", "").replace(r"\(", "").replace(r"\)", "")
    t = t.replace(r"\[", "").replace(r"\]", "")
    # \frac{a}{b} -> (a)/(b)；与旧实现同一写法，但后面走整串匹配
    t = re.sub(r"\\(?:d)?frac\s*\{([^{}]+)\}\s*\{([^{}]+)\}",
               lambda m: f"({m.group(1)})/({m.group(2)})", t)
    has_pct = ("%" in t) or ("％" in t) or (r"\%" in t)
    t = t.replace(r"\%", "").replace("%", "").replace("％", "")
    t = _THOUSANDS.sub("", t)
    t = _ASSIGN.sub("", t)
    t = "".join(t.split())
    t = _strip_one_paren(t)
    return t, has_pct


def _strip_one_paren(t: str) -> str:
    """剥掉**一层**平衡外层括号：`(2/2)` -> `2/2`；`((2))` -> `(2)`。"""
    if len(t) < 2 or t[0] != "(" or t[-1] != ")":
        return t
    depth = 0
    for i, ch in enumerate(t):
        depth += (ch == "(") - (ch == ")")
        if depth == 0 and i != len(t) - 1:
            return t                      # 外层不是包住整串，不动
    return t[1:-1] if depth == 0 else t


def _int_from_digits(text: str, limit: int = MAX_DIGITS) -> Optional[int]:
    """先查位数，再转 int。超限或撞上解释器上限都返回 None（调用方报 number_out_of_range）。"""
    body = text.lstrip("+-").lstrip("0")
    if len(body) > limit:
        return None
    try:
        return int(text)
    except ValueError:          # CPython 的 int<->str 位上限
        return None


def _pow10(k: int) -> Optional[int]:
    if abs(k) > MAX_EXP:
        return None
    return 10 ** abs(k)


def _from_decimal(tok: str) -> Tuple[Optional[Fraction], str]:
    """把十进制/科学计数法**精确**转成 Fraction，全程不经过 float。"""
    m = re.fullmatch(r"([+-]?)(\d*)(?:\.(\d*))?(?:[eE]([+-]?\d+))?", tok)
    if not m:
        return None, "parse_fail"
    sign, ipart, fpart, exp = m.group(1), m.group(2) or "", m.group(3) or "", m.group(4)
    ipart = ipart.lstrip("0") or "0"
    fpart = fpart.rstrip("0")            # 小数尾零不改变值，但影响位数统计
    if len(ipart) + len(fpart) > MAX_DIGITS:
        return None, "number_out_of_range"
    e = _int_from_digits(exp, MAX_EXP) if exp else 0
    if e is None or abs(e) > MAX_EXP:
        return None, "number_out_of_range"
    digits = _int_from_digits((ipart + fpart) or "0")
    if digits is None:
        return None, "number_out_of_range"
    if sign == "-":
        digits = -digits
    num, den = digits, _pow10(len(fpart))
    if den is None:
        return None, "number_out_of_range"
    q = Fraction(num, den)
    if e > 0:
        mul = _pow10(e)
        if mul is None:
            return None, "number_out_of_range"
        q *= mul
    elif e < 0:
        div = _pow10(-e)
        if div is None:
            return None, "number_out_of_range"
        q /= div
    if q.numerator.bit_length() > MAX_BITS or q.denominator.bit_length() > MAX_BITS:
        return None, "number_out_of_range"
    return q, "ok"


def parse_literal(text) -> Tuple[Optional[NumericLiteral], str]:
    """整串解析。成功返回 (NumericLiteral, "ok")，失败返回 (None, 原因)。"""
    if text is None:
        return None, "empty"
    t, has_pct = scrub(text)
    if not t:
        return None, "empty"

    m = _FRAC_RE.match(t)
    if m:
        na, nb = m.group(1), m.group(2)
        a, why_a = _from_decimal(na)
        b, why_b = _from_decimal(nb)
        if a is None or b is None:
            return None, (why_a if a is None else why_b)
        if b == 0:
            return None, "div_zero"
        q = a / b
        if q.numerator.bit_length() > MAX_BITS or q.denominator.bit_length() > MAX_BITS:
            return None, "number_out_of_range"
        if has_pct:
            q /= 100
        # 两侧都是整数字面量 -> 精确语法；任一侧带小数点就是我们没见过的舍入信息，
        # 退回"近似语法"，允许对称容差（与 1.5/2.5 这类写法保持一致）。
        exact = ("." not in na) and ("." not in nb)
        return NumericLiteral(q, has_pct, exact), "ok"

    if _INT_RE.match(t):
        _iv = _int_from_digits(t)
        if _iv is None:
            return None, "number_out_of_range"
        q = Fraction(_iv)
        if q.numerator.bit_length() > MAX_BITS:
            return None, "number_out_of_range"
        if has_pct:
            q /= 100
        return NumericLiteral(q, has_pct, True), "ok"

    if _DEC_RE.match(t) or _SCI_RE.match(t):
        q, why = _from_decimal(t)
        if q is None:
            return None, why
        if has_pct:
            q /= 100
        # 小数字面量通常是舍入过的结果，算"近似语法"，允许对称容差；
        # 但值本身是整数时（9007199254740993.0、1.0000、1e999）没有舍入信息，
        # 必须按精确比较——否则 9007199254740993.0 与 ...992 会被相对容差放过。
        return NumericLiteral(q, has_pct, q.denominator == 1), "ok"

    return None, "ambiguous_number"


def parse_prose(text) -> Tuple[Optional[NumericLiteral], str]:
    r"""散文里的**单个**数字（如 "3 apples" -> 3）。

    这是被判分口径需要、但必须**显式**的一条：含数学记号的串一律不走它，
    否则 `\sqrt{5}` 又会被抓成 5（H3 的根因）。数字必须与字母/数字相邻边界隔开，
    所以 "2k" 不会被读成 2。
    """
    raw = unicodedata.normalize("NFKC", str(text or ""))
    for k, v in _MINUS_MAP.items():
        raw = raw.replace(k, v)
    for d in (r"\(", r"\)", "$", r"\[", r"\]"):
        raw = raw.replace(d, "")
    if _PROSE_MATH.search(raw):
        return None, "prose_math"
    toks = _PROSE_TOK.findall(raw)
    if len(toks) != 1:
        return None, "prose_ambiguous"
    return parse_literal(toks[0])


def is_literal(text) -> bool:
    return parse_literal(text)[0] is not None


def compare(a: NumericLiteral, b: NumericLiteral) -> Tuple[bool, str]:
    """对称比较两个字面量。返回 (是否等价, reason)。"""
    if a.value == b.value:
        return True, "exact"
    # 两边都是精确语法（整数 / 分数字面量）：没有舍入，不同就是不相等。
    if a.exact_syntax and b.exact_syntax:
        return False, "exact_mismatch"
    diff = abs(a.value - b.value)
    scale = max(abs(a.value), abs(b.value))
    ok = diff <= max(ATOL, RTOL * scale)
    return ok, ("tol" if ok else "tol_mismatch")


def key_of(lit: NumericLiteral) -> str:
    """投票键：按**值**构造，不做任何量化。"""
    if lit.value.denominator == 1:
        return f"n:I{lit.value.numerator}"
    return f"n:Q{lit.value.numerator}/{lit.value.denominator}"
