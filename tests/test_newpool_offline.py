# -*- coding: utf-8 -*-
"""新池 / 4b 线的离线测试（不调模型、不依赖 data/raw）。"""
from __future__ import annotations

import importlib.util
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def _load(rel):
    path = ROOT / rel
    spec = importlib.util.spec_from_file_location("m_" + path.stem, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_text_relax_normalization():
    """rejudge_newpool.ntext：小写 / 去标点 / (A)→a / 布尔词归一。"""
    m = _load("exp/analyze/rejudge_newpool.py")
    assert m.ntext("(A)") == "a"
    assert m.ntext(" B. ") == "b"
    assert m.ntext("YeS") == "true"
    assert m.ntext("正确") == "true"
    assert m.ntext("False") == "false"
    assert m.ntext("错") == "false"
    assert m.ntext(" 42 ") == "42"
    assert m.ntext(None) == ""
    # 放宽只做归一，不做数值/符号等价：6√3 与 $6\sqrt{3}$ 仍不等
    assert m.ntext("6√3") != m.ntext("$6\\sqrt{3}$")


def test_gpqa_rotate_gold_letter():
    """ingest_new_pool.rotate_options：正确项（首位）左旋 rot 后，正确字母随之重算。"""
    m = _load("scripts/ingest_new_pool.py")
    base = ["CORRECT", "i1", "i2", "i3"]
    for rot in range(4):
        opts, letter = m.rotate_options(base, rot)
        idx = "ABCD".index(letter)
        assert opts[idx] == "CORRECT"
        assert len(opts) == 4 and sorted(opts) == sorted(base)


def test_new_pool_stats_counts():
    """new_pool_stats.json 的计数自洽（ingest 产物）。"""
    s = json.loads((ROOT / "data" / "new_pool_stats.json").read_text(encoding="utf-8"))
    assert s["total_unique"] == 47590
    assert s["total_raw"] == 49569
    assert sum(s["by_answer_type"].values()) == s["total_unique"]
    assert sum(s["per_source_unique"].values()) == s["total_unique"]
    assert s["by_answer_type"]["choice_multi"] == 2033


def test_newpool_5600_splits():
    """new_pool_5600.jsonl：5630 行、A/B/C = 3378/1126/1126、choice gold 合法。"""
    from collections import Counter
    p = ROOT / "data" / "sets" / "new_pool_5600.jsonl"
    rows = [json.loads(l) for l in p.read_text(encoding="utf-8").split("\n") if l.strip()]
    assert len(rows) == 5630
    assert Counter(r["split"] for r in rows) == {"a": 3378, "b": 1126, "c": 1126}
    assert all(r["answer_type"] != "choice_multi" for r in rows)
    for r in rows:
        if r["answer_type"] == "choice":
            g = str(r["gold"]).strip().upper()
            assert len(g) == 1 and "A" <= g <= "J"
            assert "ABCDEFGHIJ".index(g) < len(r["choices"])
    assert Counter(r["answer_type"] for r in rows)["text"] == 516


def test_step_hint_key_value():
    """probe4b_step_hint.key_value：从参考解里抽「不是 gold 的最后一个中间值」。"""
    m = _load("scripts/probe4b_step_hint.py")
    g = "Janet sells 16 - 3 - 4 = <<16-3-4=9>>9 eggs a day.\nShe makes 9 * 2 = $<<9*2=18>>18.\n#### 18"
    assert m.key_value("new:gsm8k:0", g, "18") == "9"
    sol = "Thus we have $x=5.$ Hence $\\boxed{7}$"
    assert m.key_value("new:math:test/algebra/1.json", sol, "7") == "5"
    assert m.key_value("new:olympiadbench:1", "x=5, z=3, so the sum is 8", "8") == "3"