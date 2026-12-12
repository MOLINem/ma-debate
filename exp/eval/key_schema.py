# -*- coding: utf-8 -*-
"""key schema + 政策解析门：未实现的政策必须停止，不许静默退回 RTOL。

每条 key 的期望形状：

    expected_precision: {"kind": "sigfig", "digits": 2, "rounding": "half_up"}
                      | {"kind": "relative", "rtol": "1/1000", "atol": 0}
                      | {"kind": "exact"}
    traps: [{value, reason_code, error_path, reviewed}]
    known_limitations: [{value, under_policy, should_be, currently, why}]
"""
from __future__ import annotations

import sys

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[2]))

from core import precision as P                     # noqa: E402
from core.judge import judge                        # noqa: E402

SUPPORTED = {"sigfig": ("1",), "relative": ("1",), "exact": ("1",)}
REQUIRED_ENTRY = ("gold", "answer_type", "expected_precision", "traps",
                  "equivalents", "undecidable", "witness")


class UnsupportedPrecision(Exception):
    """政策未实现：必须阻止正式运行，不能退回 RTOL。"""


def resolve_precision(spec) -> dict:
    """把 expected_precision 解析成带版本的政策标签；未支持则抛错。"""
    if not isinstance(spec, dict) or "kind" not in spec:
        raise UnsupportedPrecision(f"expected_precision 必须是含 kind 的对象，收到 {spec!r}")
    kind = spec["kind"]
    if kind not in SUPPORTED:
        raise UnsupportedPrecision(f"未实现的政策 {kind!r}；已实现 {sorted(SUPPORTED)}")
    if kind == "sigfig":
        digits = spec.get("digits")
        if not isinstance(digits, int) or digits < 1:
            raise UnsupportedPrecision(f"sigfig 需要正整数 digits，收到 {digits!r}")
        rounding = spec.get("rounding", "half_up")
        if rounding != "half_up":
            raise UnsupportedPrecision(f"sigfig.v1 只实现 half_up，收到 {rounding!r}")
        return {"kind": "sigfig", "digits": digits, "rounding": rounding,
                "policy": P.POLICY_ID, "tag": f"sigfig.v1:{digits}g"}
    if kind == "relative":
        return {"kind": "relative", "rtol": spec.get("rtol", "1/1000"),
                "atol": spec.get("atol", 0), "policy": "rtol.v1", "tag": "rtol.v1"}
    return {"kind": "exact", "policy": "exact.v1", "tag": "exact.v1"}


def score_with_policy(pred, gold, entry):
    """按 entry 的声明政策判分；返回 (ok, reason, policy_tag)。"""
    pol = resolve_precision(entry["expected_precision"])
    at = entry.get("answer_type", "numeric")
    if pol["kind"] == "sigfig":
        ok, rs = P.sigfig_equivalent(pred, gold, pol["digits"], pol["rounding"])
        return ok, rs, pol["tag"]
    ok, rs = judge(pred, gold, answer_type=at,
                   answer_format=entry.get("answer_format"))
    return ok, rs, pol["tag"]


def validate_key_entry(qid, entry) -> list:
    """一致性检查；'正确但被判 False' 只能出现在 known_limitations，不得冒充陷阱。"""
    problems = []
    for f in REQUIRED_ENTRY:
        if f not in entry:
            problems.append(f"{qid}: 缺字段 {f}")
    if problems:
        return problems
    try:
        pol = resolve_precision(entry["expected_precision"])
    except UnsupportedPrecision as e:
        return [f"{qid}: unsupported_precision: {e}"]
    gold = entry["gold"]
    for e in entry["equivalents"]:
        ok, rs, _ = score_with_policy(e, gold, entry)
        if ok is not True:
            problems.append(f"{qid}: equivalents 未判 True: {e} -> {ok}/{rs}")
    for t in entry["traps"]:
        if not isinstance(t, dict) or set(t) < {"value", "reason_code", "error_path", "reviewed"}:
            problems.append(f"{qid}: trap 缺 reason_code/error_path/reviewed: {t!r}")
            continue
        if t["reviewed"] is not True:
            problems.append(f"{qid}: trap 未复核: {t['value']}")
        ok, rs, _ = score_with_policy(t["value"], gold, entry)
        if ok is not False:
            problems.append(f"{qid}: trap 未判 False: {t['value']} -> {ok}/{rs}")
    for u in entry["undecidable"]:
        ok, rs, _ = score_with_policy(u, gold, entry)
        if ok is not None:
            problems.append(f"{qid}: undecidable 未判 None: {u!r} -> {ok}/{rs}")
    lim = entry.get("known_limitations", [])
    trap_vals = {str(t.get("value")).strip() for t in entry["traps"] if isinstance(t, dict)}
    for c in lim:
        if "value" not in c or "under_policy" not in c:
            problems.append(f"{qid}: known_limitation 缺 value/under_policy: {c!r}")
            continue
        if str(c["value"]).strip() in trap_vals:
            problems.append(f"{qid}: {c['value']} 同时出现在 traps 与 known_limitations")
    return problems


def scoring_pipeline(entry) -> str:
    """报告用的口径标签：判定器版本 + 政策版本，不允许只有版本号。"""
    from core.judge import JUDGE_VERSION
    pol = resolve_precision(entry["expected_precision"])
    return f"judge-{JUDGE_VERSION} + {pol['policy']}"


if __name__ == "__main__":
    bad = 0
    for spec in ({"kind": "sigfig", "digits": 2, "rounding": "half_up"},
                 {"kind": "relative", "rtol": "1/1000"},
                 {"kind": "exact"}):
        print("resolve", spec, "->", resolve_precision(spec)["tag"])
    for spec in ({"kind": "decimal_places", "digits": 4}, {"kind": "sigfig", "digits": 0}, {}):
        try:
            resolve_precision(spec)
            print("!! 未拦截:", spec)
            bad += 1
        except UnsupportedPrecision as e:
            print("拦截", spec, "->", e)
    raise SystemExit(1 if bad else 0)