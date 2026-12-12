# -*- coding: utf-8 -*-
"""key schema + 政策解析门（v2）。

修复：
- relative 只允许 rtol=1/1000、atol=0，其他参数 UnsupportedPrecision；标签含实际参数。
- exact 真正走精确比较（exact.v1），不再转发默认 judge。
- sigfig/exact/rtol 一律要求 answer_type == "numeric"（标量），否则 UnsupportedPrecision。
- traps 用 required - set(t) 判断缺字段，杜绝 KeyError。
- known_limitations 全字段校验 + 现场重算必须为 False；gold 自比必须 True。
- 容器类型与 digits 类型（bool 不算 int）检查。
"""
from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from core import precision as P                     # noqa: E402

SUPPORTED = {"sigfig": (P.SIGFIG_ID,), "relative": (P.RTOL_ID,), "exact": (P.EXACT_ID,),
             "judge_default": ("default",)}
REGISTERED_POLICIES = {P.SIGFIG_ID, P.RTOL_ID, P.EXACT_ID, "default", "legacy_rtol"}
# known_limitations 目前只有 legacy_rtol 能无歧义现场复算；其他政策未参数化前不开放。
LIMIT_POLICIES = {"legacy_rtol"}
TRAP_FIELDS = {"value", "expr", "expr_verified", "math_reviewed",
               "reason_code", "error_path", "review_note"}
LIMIT_FIELDS = {"value", "under_policy", "should_be", "currently", "why"}
REQUIRED_ENTRY = ("gold", "answer_type", "expected_precision", "traps",
                  "equivalents", "undecidable", "witness")
_SIGFIG_ONLY = (P.SIGFIG_ID, P.RTOL_ID, P.EXACT_ID)


class UnsupportedPrecision(Exception):
    """政策未实现或参数不支持：必须阻止正式运行，不能退回默认 judge。"""


def resolve_precision(spec, answer_type="numeric") -> dict:
    if not isinstance(spec, dict) or "kind" not in spec:
        raise UnsupportedPrecision(f"expected_precision 必须是含 kind 的对象，收到 {spec!r}")
    kind = spec["kind"]
    if kind not in SUPPORTED:
        raise UnsupportedPrecision(f"未实现的政策 {kind!r}；已实现 {sorted(SUPPORTED)}")
    if kind == "judge_default":
        # 显式选择完整旧解析能力（含分数等价、vector/interval 等）；不是失败回退。
        from core.judge import JUDGE_VERSION
        return {"kind": "judge_default", "policy": "default",
                "tag": f"judge-{JUDGE_VERSION}/default"}
    if answer_type != "numeric":
        raise UnsupportedPrecision(
            f"{kind} 初版只支持标量 numeric，收到 answer_type={answer_type!r}")
    if kind == "sigfig":
        digits = spec.get("digits")
        if type(digits) is not int or digits < 1:
            raise UnsupportedPrecision(f"sigfig 需要正整数 digits，收到 {digits!r}")
        rounding = spec.get("rounding", "half_up")
        if rounding != "half_up":
            raise UnsupportedPrecision(f"{P.SIGFIG_ID} 只实现 half_up，收到 {rounding!r}")
        return {"kind": "sigfig", "digits": digits, "rounding": rounding,
                "policy": P.SIGFIG_ID, "tag": f"{P.SIGFIG_ID}:{digits}g"}
    if kind == "relative":
        rtol = spec.get("rtol", "1/1000")
        atol = spec.get("atol", 0)
        if str(rtol) not in ("1/1000", "0.001") or str(atol) not in ("0", "0.0"):
            raise UnsupportedPrecision(
                f"rtol 初版只支持 rtol=1/1000、atol=0，收到 rtol={rtol!r} atol={atol!r}")
        return {"kind": "relative", "rtol": P.Decimal("1") / P.Decimal("1000"),
                "atol": P.Decimal(0), "policy": P.RTOL_ID, "tag": f"{P.RTOL_ID}:1e-3"}
    return {"kind": "exact", "policy": P.EXACT_ID, "tag": P.EXACT_ID}


def score_with_policy(pred, gold, entry):
    """按 entry 声明的政策判分；不转发默认 judge。返回 (ok, reason, policy_tag)。"""
    pol = resolve_precision(entry["expected_precision"], entry.get("answer_type", "numeric"))
    if pol["kind"] == "sigfig":
        ok, rs = P.sigfig_equivalent(pred, gold, pol["digits"], pol["rounding"])
    elif pol["kind"] == "relative":
        ok, rs = P.rtol_equivalent(pred, gold, pol["rtol"], pol["atol"])
    elif pol["kind"] == "exact":
        ok, rs = P.exact_equivalent(pred, gold)
    else:
        from core.judge import judge
        ok, rs = judge(pred, gold, answer_type=entry.get("answer_type", "numeric"),
                       answer_format=entry.get("answer_format"))
    return ok, rs, pol["tag"]


def legacy_score(pred, gold):
    """旧的默认判分（RTOL=1e-3 + 判定器其余 tier），仅用于 known_limitations 对照。"""
    from core.judge import judge
    return judge(pred, gold, answer_type="numeric")


def validate_key_entry(qid, entry) -> list:
    problems = []
    for f in REQUIRED_ENTRY:
        if f not in entry:
            problems.append(f"{qid}: 缺字段 {f}")
    if problems:
        return problems
    for f in ("traps", "equivalents", "undecidable"):
        if not isinstance(entry[f], list):
            problems.append(f"{qid}: {f} 必须是列表")
    if problems:
        return problems
    try:
        resolve_precision(entry["expected_precision"], entry.get("answer_type", "numeric"))
    except UnsupportedPrecision as e:
        return [f"{qid}: unsupported_precision: {e}"]
    gold = entry["gold"]
    ok, rs, _ = score_with_policy(gold, gold, entry)
    if ok is not True:
        problems.append(f"{qid}: gold 自比未判 True -> {ok}/{rs}")
    for e in entry["equivalents"]:
        ok, rs, _ = score_with_policy(e, gold, entry)
        if ok is not True:
            problems.append(f"{qid}: equivalents 未判 True: {e} -> {ok}/{rs}")
    for t in entry["traps"]:
        if not isinstance(t, dict):
            problems.append(f"{qid}: trap 必须是对象: {t!r}")
            continue
        missing = TRAP_FIELDS - set(t)
        if missing:
            problems.append(f"{qid}: trap 缺字段 {sorted(missing)}: {t!r}")
            continue
        if t["expr_verified"] is not True:
            problems.append(f"{qid}: trap 表达式未验证: {t['value']}")
            continue
        if not isinstance(t["math_reviewed"], bool):
            problems.append(f"{qid}: trap math_reviewed 必须是布尔: {t['value']}")
            continue
        if t["math_reviewed"] and not t["review_note"]:
            problems.append(f"{qid}: trap 声称已人工复核但缺 review_note: {t['value']}")
            continue
        ok, rs, _ = score_with_policy(t["value"], gold, entry)
        if ok is not False:
            problems.append(f"{qid}: trap 未判 False: {t['value']} -> {ok}/{rs}")
    for u in entry["undecidable"]:
        ok, rs, _ = score_with_policy(u, gold, entry)
        if ok is not None:
            problems.append(f"{qid}: undecidable 未判 None: {u!r} -> {ok}/{rs}")
    trap_vals = {str(t.get("value")).strip() for t in entry["traps"] if isinstance(t, dict)}
    for c in entry.get("known_limitations", []):
        if not isinstance(c, dict):
            problems.append(f"{qid}: known_limitation 必须是对象: {c!r}")
            continue
        if "value" in c and str(c["value"]).strip() in trap_vals:
            problems.append(f"{qid}: {c['value']} 同时出现在 traps 与 known_limitations")
        if LIMIT_FIELDS - set(c):
            problems.append(f"{qid}: known_limitation 缺字段 {sorted(LIMIT_FIELDS - set(c))}")
            continue
        if c["under_policy"] not in LIMIT_POLICIES:
            problems.append(f"{qid}: known_limitation 政策未注册: {c['under_policy']!r}")
        if c["should_be"] is not True or c["currently"] is not False:
            problems.append(f"{qid}: known_limitation 必须 should_be=True / currently=False")
        got, rs = legacy_score(c["value"], gold)
        if c["under_policy"] == "legacy_rtol" and got is not False:
            problems.append(f"{qid}: known_limitation 现场重算非 False: {c['value']} -> {got}/{rs}")
    return problems


def scoring_pipeline(entry) -> str:
    from core.judge import JUDGE_VERSION
    pol = resolve_precision(entry["expected_precision"], entry.get("answer_type", "numeric"))
    return f"judge-{JUDGE_VERSION} + {pol['policy']}"