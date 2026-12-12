# -*- coding: utf-8 -*-
"""有效数字判分政策 sigfig.v1（独立模块，不改变 core.judge 的默认语义）。

语义：gold 与 pred 各自按**相同的有效数字位数**、**同一种舍入方式**量化后比较。
只用十进制字面量构造 Decimal，不经二进制 float；显式 ROUND_HALF_UP。
解析失败一律返回 None，绝不折成 False。
"""
from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP, localcontext

POLICY_ID = "sigfig.v1"

_LITERAL = re.compile(r"^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$")
_STRIP = ("$", " ", "\u00a0", "\t", ",")


def parse_literal(text):
    """把十进制字面量解析成 Decimal；解析不了返回 None（不猜）。"""
    if text is None:
        return None
    s = str(text).strip()
    for ch in _STRIP:
        s = s.replace(ch, "")
    s = s.strip("()[]{}")
    if not _LITERAL.match(s):
        return None
    try:
        return Decimal(s)
    except (InvalidOperation, ValueError):
        return None


def _rounding(name):
    if name in ("half_up", "ROUND_HALF_UP", None):
        return ROUND_HALF_UP
    raise ValueError(f"sigfig.v1 只实现 half_up，收到 {name!r}")


def quantize_sigfig(value, digits, rounding="half_up"):
    """按 digits 位有效数字量化（十进制、half-up）。"""
    if digits < 1:
        raise ValueError("digits 必须 >= 1")
    v = Decimal(value)
    if v == 0:
        return Decimal(0)
    with localcontext() as ctx:
        ctx.prec = max(60, digits + abs(v.adjusted()) + 10)
        exp = v.adjusted() - digits + 1
        return v.quantize(Decimal(1).scaleb(exp), rounding=_rounding(rounding))


def sigfig_equivalent(pred, gold, digits=2, rounding="half_up"):
    """(ok, reason)；ok ∈ {True, False, None}。"""
    a, b = parse_literal(pred), parse_literal(gold)
    if a is None or b is None:
        return None, "sigfig_parse_fail"
    if quantize_sigfig(a, digits, rounding) == quantize_sigfig(b, digits, rounding):
        return True, "sigfig_equal"
    return False, "sigfig_mismatch"