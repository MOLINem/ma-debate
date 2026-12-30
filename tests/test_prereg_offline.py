# -*- coding: utf-8 -*-
"""预注册口径 v1.1 的离线测试（不调用模型、不需要 GPU）。

    python -m pytest tests/test_prereg_offline.py -q
"""
from __future__ import annotations
import json
import sys
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def test_budget_wtok_and_tiers():
    from core import budget as B
    assert B.wtok(100, 50) == 200.0
    assert abs(B.Budget(8).B - 3520.0) < 1e-9
    assert B.quality_of(0.04) == "exact"
    assert B.quality_of(0.08) == "approximate"
    assert B.quality_of(0.11) == "out_of_tolerance"
    assert B.n_from_budget(3520, 440) == 8
    try:
        B.check(4000, 3520)
    except AssertionError:
        pass
    else:
        raise AssertionError("over-budget must raise")
    assert B.check(3000, 3520, raise_on_over=False)["ok"] is True


def test_persona_slots_frozen():
    from core import personas as P
    assert P.N_SLOTS == 8 and P.N_C1 == 8 and P.M_C2 == 4 and P.R_C2 == 2
    assert P.slot(0) == {"slot": 0, "persona": "claude", "temp": 0.6}
    assert P.prefix(1).startswith("你是 chatgpt")
    assert P.slot(7)["temp"] == 0.9
    try:
        P.slot(8)
    except IndexError:
        pass
    else:
        raise AssertionError("slot out of range must raise")


def test_aggregate_plurality_and_tie():
    from core.aggregate import vote
    r = vote(["C", "C", "B", "B"], answer_type="choice", gold="C", n_choices=4)
    assert r["tie"] is True and r["rep"] == "C"          # 平票取最早出现者
    assert r["tie_contains_correct"] is True
    r2 = vote(["B", "C", "C", "B"], answer_type="choice", gold="C", n_choices=4)
    assert r2["rep"] == "B"                              # 最早出现的是 B
    r3 = vote(["C", "C", "c", "B"], answer_type="choice", gold="C", n_choices=4)
    assert r3["tie"] is False and r3["rep"] == "C"
    assert r3["equiv_merges"], "合并必须记录"
    r4 = vote(["A", "B", "C", "D"], answer_type="choice", gold="A", n_choices=4)
    assert r4["tie"] is True and r4["tie_type"] == "T4"
    r5 = vote([None, "C", "C"], answer_type="choice", gold="C", n_choices=4)
    assert r5["rep"] == "C"


def test_summary_bounds_and_answer_verbatim():
    from core.summary import summarize, verify, SUMMARY_MAX
    pos = [{"agent_id": "a", "stance_label": "C", "answer": "答案：C\n依赖：无\n" + "理由" * 200},
           {"agent_id": "b", "stance_label": "C", "answer": "答案：C\n依赖：无\n短理由。"},
           {"agent_id": "c", "stance_label": "B", "answer": "答案：B\n依赖：无\n另一说法。"}]
    s = summarize("C", pos)
    assert s["chars"] <= SUMMARY_MAX
    assert verify(s, "C") is True
    assert verify(s, "D") is False
    assert s["text"].splitlines()[0] == "【参考】答案：C"
    assert "分歧" in s["text"]
    # 同输入同 sha（4b / 35b 复用同一条摘要）
    assert summarize("C", pos)["sha"] == s["sha"]


def test_probe_json_parse_and_norm():
    from core.probe import parse_probe_json, normalize_answer, build_messages
    obj, err = parse_probe_json('```json\n{"answer":"C","reason":"r","confidence":"high"}\n```')
    assert err == "" and obj["answer"] == "C" and obj["confidence"] == "high"
    obj2, err2 = parse_probe_json('{"answer": "1/2", "reason": "x"}')
    assert obj2["answer"] == "1/2" and obj2["confidence"] == ""
    obj3, err3 = parse_probe_json("not json")
    assert obj3 is None and err3
    assert normalize_answer("答案：C", "choice", 4) == "C"
    assert normalize_answer("c", "choice", 4) == "C"
    m = build_messages("Q?", "after", "【参考】答案：C\n要点：x\n分歧：无")
    assert m[0]["content"].startswith("Q?")          # 题目在前
    assert "【参考】" in m[0]["content"]             # 摘要在后


def test_probe_answer_equivalence_not_string_equal():
    from core.probe import answer_matches
    assert answer_matches("0.5", "1/2", "numeric") is True
    assert answer_matches("C", "c", "choice") is True


def test_arm_set_files_frozen():
    for name, n in (("arm600", 600), ("rep400", 400), ("sealed", 965)):
        p = ROOT / "data" / "sets" / f"{name}.json"
        if not p.exists():
            continue
        d = json.loads(p.read_text(encoding="utf-8"))
        assert d["n"] == n == len(d["qids"])
        assert len(set(d["qids"])) == n


def test_tianxi_never_in_table():
    import importlib.util
    spec = importlib.util.spec_from_file_location("probe_report",
                                                  ROOT / "exp" / "analyze" / "probe_report.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    assert "tianxi" in m.EXCLUDE_MODELS


def test_run_arm_light_only():
    import importlib.util
    spec = importlib.util.spec_from_file_location("run_arm", ROOT / "exp" / "run" / "run_arm.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    assert hasattr(m, "run_question") and hasattr(m, "main")

def test_fresh_context_per_call():
    """每次调用都是全新上下文：单条 user 消息 + ctx=fresh 标记。"""
    src = (ROOT / "exp" / "run" / "run_arm.py").read_text(encoding="utf-8")
    assert 'msgs = [{"role": "user", "content": prompt}]' in src
    assert '"ctx": "fresh"' in src
    lite = (ROOT / "scripts" / "probe4b.py").read_text(encoding="utf-8")
    assert '"ctx": "fresh"' in lite