# -*- coding: utf-8 -*-
"""稳健性体检的离线测试（合成数据，不调模型）。"""
from __future__ import annotations
import sys
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def _mk(n=400, p1=0.80, p2=0.80, srcs=("ceval", "theoremqa"), rng_seed=7, tie_every=0):
    import random
    rng = random.Random(rng_seed)
    c1, c2 = {}, {}
    for i in range(n):
        base = 1 if rng.random() < p1 else 0
        c1[f"q{i}"] = {"qid": f"q{i}", "correct": bool(base), "source": srcs[i % len(srcs)],
                       "tie": bool(tie_every and i % tie_every == 0),
                       "equal_cost_quality": "exact"}
        ok2 = (1 if rng.random() < (p2 if not base else 0.9) else 0)
        c2[f"q{i}"] = {"qid": f"q{i}", "correct": bool(ok2), "source": srcs[i % len(srcs)],
                       "tie": bool(tie_every and i % tie_every == 0),
                       "equal_cost_quality": "exact"}
    return c1, c2


def test_robustness_runs_and_shapes():
    from exp.analyze.robustness import run
    c1, c2 = _mk()
    r = run(c1, c2, delta=3.0, n_perm=200)
    for k in ("R0_duplicates_c1", "R0_duplicates_c2", "delta_all_pt", "R1_loo", "R1_range",
              "R1_sign_stable", "R2_tie_as_zero_delta_pt", "R3_available_n",
              "R4_exact_n", "R5_ci_lo_range", "R6_perm_p", "R7_mde_pt", "R7_mde_le_margin"):
        assert k in r, k
    assert r["n_paired"] == 400
    assert r["R0_duplicates_c1"] == 0
    assert r["R1_sign_stable"] in (True, False)
    assert 0.0 < r["R6_perm_p"] <= 1.0


def test_robustness_identical_arms_gives_zero_delta():
    from exp.analyze.robustness import run
    c1, c2 = _mk()
    for k in c1:
        c2[k]["correct"] = c1[k]["correct"]
    r = run(c1, c2, delta=3.0, n_perm=200)
    assert abs(r["delta_all_pt"]) < 1e-9
    assert r["R6_perm_p"] > 0.5


def test_mde_monotone_in_n():
    from exp.analyze.robustness import mde
    assert mde(600, 0.06) < mde(230, 0.06)
    assert mde(600, 0.06) == mde(600, 0.06)
    assert mde(600, 0.0) != mde(600, 0.0)   # nan


def test_prereg_declares_boundaries():
    t = (ROOT / "docs" / "PREREG.md").read_text(encoding="utf-8")
    for k in ("## 14. 边界条件", "B1", "B6", "稳健性闸门", "R7_mde_le_margin"):
        assert k in t, k
def test_gate_r7_not_hard_gate():
    from exp.analyze.robustness import gate
    ok = {"R1_sign_stable": True, "R5_verdict_consistent": True, "R6_consistent": True,
          "R7_mde_le_margin": True}
    assert gate(ok, True)["level"] == "ok"
    r7 = dict(ok, R7_mde_le_margin=False)
    assert gate(r7, False)["level"] == "ok" and gate(r7, False)["auto_extend_from_rep"] is True
    assert gate(r7, True)["auto_extend_from_rep"] is False
    assert gate(dict(ok, R1_sign_stable=False), True)["level"] == "exploratory_only"
    assert gate(dict(ok, R5_verdict_consistent=False), True)["level"] == "exploratory_only"
    assert gate(dict(ok, R6_consistent=False), True)["level"] == "exploratory_only"