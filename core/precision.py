# -*- coding: utf-8 -*-
"""判分政策模块：exact.v1 / rtol.v1 / sigfig.v1。全部只吃标量数值字面量。

原则：
- 统一用十进制字面量 -> Decimal，不经二进制 float；舍入显式 ROUND_HALF_UP。
- 解析严格：只剥**配对**的外层定界符，只接受合法千分位；绝不删字符把数字片段拼起来。
- 解析失败返回 None（不折成 False）。
- 政策不伪装：声明 exact 就走精确比较，声明 rtol 就用声明的 rtol，绝不静默转发默认 judge。
"""
from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP, localcontext

SIGFIG_ID = "sigfig.v1"
RTOL_ID = "rtol.v1"
EXACT_ID = "exact.v1"
_POLICY_NAME = {"sigfig": SIGFIG_ID, "rtol": RTOL_ID, "exact": EXACT_ID}

_LITERAL = re.compile(r"^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$")
_THOUSANDS = re.compile(r"^[+-]?\d{1,3}(?:,\d{3})+(?:\.\d*)?(?:[eE][+-]?\d+)?$")
_PAIRS = {"(": ")", "[": "]", "{": "}", "\\(": "\\)", "\\[": "\\]", "$": "$"}


def _strip_delimiters(s: str) -> str:
    """只剥配对的外层定界符；不配对或不闭合一律原样返回（随后解析失败）。"""
    if len(s) >= 2 and s[0] == "$" and s[-1] == "$":
        return s[1:-1].strip()
    if s.startswith("\\(") and s.endswith("\\)") and len(s) > 4:
        return s[2:-2].strip()
    if s.startswith("\\[") and s.endswith("\\]") and len(s) > 4:
        return s[2:-2].strip()
    if len(s) >= 2 and s[0] in "([{" and s[-1] == _PAIRS[s[0]]:
        inner = s[1:-1]
        if any(ch in "()[]{}" for ch in inner):     # 禁止嵌套/混用
            return s
        return inner.strip()
    return s


def parse_literal(text):
    """十进制字面量 -> Decimal；不合法返回 None。"""
    if text is None:
        return None
    s = str(text).strip()
    s = _strip_delimiters(s)
    if _THOUSANDS.match(s):                          # 合法千分位才去逗号
        s = s.replace(",", "")
    if not _LITERAL.match(s):
        return None
    try:
        return Decimal(s)
    except (InvalidOperation, ValueError):
        return None


def _rounding(name):
    if name in ("half_up", "ROUND_HALF_UP", None):
        return ROUND_HALF_UP
    raise ValueError(f"{SIGFIG_ID} 只实现 half_up，收到 {name!r}")


def quantize_sigfig(value, digits, rounding="half_up"):
    if type(digits) is not int or digits < 1:
        raise ValueError("digits 必须是正整数")
    v = value if isinstance(value, Decimal) else Decimal(str(value))
    if v == 0:
        return Decimal(0)
    with localcontext() as ctx:
        ctx.prec = max(60, digits + abs(v.adjusted()) + 10)
        return v.quantize(Decimal(1).scaleb(v.adjusted() - digits + 1), rounding=_rounding(rounding))


def exact_equivalent(pred, gold):
    a, b = parse_literal(pred), parse_literal(gold)
    if a is None or b is None:
        return None, "exact_parse_fail"
    return (True, "exact_equal") if a == b else (False, "exact_mismatch")


def rtol_equivalent(pred, gold, rtol=Decimal("1") / Decimal("1000"), atol=Decimal(0)):
    a, b = parse_literal(pred), parse_literal(gold)
    if a is None or b is None:
        return None, "rtol_parse_fail"
    diff = abs(a - b)
    if diff <= atol:
        return True, "rtol_equal"
    scale = max(abs(a), abs(b))
    return (True, "rtol_equal") if scale and diff <= rtol * scale else (False, "rtol_mismatch")


def sigfig_equivalent(pred, gold, digits=2, rounding="half_up"):
    a, b = parse_literal(pred), parse_literal(gold)
    if a is None or b is None:
        return None, "sigfig_parse_fail"
    if quantize_sigfig(a, digits, rounding) == quantize_sigfig(b, digits, rounding):
        return True, "sigfig_equal"
    return False, "sigfig_mismatch"

class UnsupportedPrecision(ValueError):
    """政策未实现或不支持该题型：调用方必须停止，不得静默退回默认 judge。"""


SUPPORTED_KINDS = ("sigfig", "relative", "exact")


def resolve(spec, answer_type="numeric"):
    """结构化精度声明 -> 可执行政策；不支持即抛错（不静默回退）。"""
    if spec is None:
        return None
    if not isinstance(spec, dict) or "kind" not in spec:
        raise UnsupportedPrecision(f"precision 必须是含 kind 的对象，收到 {spec!r}")
    kind = spec["kind"]
    if kind not in SUPPORTED_KINDS:
        raise UnsupportedPrecision(
            f"未实现的政策 {kind!r}；core.precision 支持 {SUPPORTED_KINDS}；"
            f"judge_default 由调用方映射成 precision=None")
    if answer_type != "numeric":
        raise UnsupportedPrecision(
            f"{kind} 只支持标量 numeric，收到 answer_type={answer_type!r}")
    if kind == "sigfig":
        digits = spec.get("digits")
        if type(digits) is not int or digits < 1:
            raise UnsupportedPrecision(f"sigfig 需要正整数 digits，收到 {digits!r}")
        rounding = spec.get("rounding", "half_up")
        if rounding != "half_up":
            raise UnsupportedPrecision(f"{SIGFIG_ID} 只实现 half_up，收到 {rounding!r}")
        return {"kind": kind, "digits": digits, "rounding": rounding,
                "policy": SIGFIG_ID, "tag": f"{SIGFIG_ID}:{digits}g"}
    if kind == "relative":
        rtol, atol = str(spec.get("rtol", "1/1000")), str(spec.get("atol", 0))
        if rtol not in ("1/1000", "0.001") or atol not in ("0", "0.0"):
            raise UnsupportedPrecision(
                f"rtol 初版只支持 rtol=1/1000、atol=0，收到 rtol={rtol!r} atol={atol!r}")
        return {"kind": kind, "rtol": Decimal("1") / Decimal("1000"), "atol": Decimal(0),
                "policy": RTOL_ID, "tag": f"{RTOL_ID}:1e-3"}
    return {"kind": "exact", "policy": EXACT_ID, "tag": EXACT_ID}


def equivalent(pred, gold, policy):
    """按政策判等价；policy 必须是 resolve() 的结果。"""
    if policy["kind"] == "sigfig":
        return sigfig_equivalent(pred, gold, policy["digits"], policy["rounding"])
    if policy["kind"] == "relative":
        return rtol_equivalent(pred, gold, policy["rtol"], policy["atol"])
    return exact_equivalent(pred, gold)
