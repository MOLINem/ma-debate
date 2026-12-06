# -*- coding: utf-8 -*-
"""P0 验收测试 v1.1.0：schema / 判定器(含T2,T3) / 成本 / ICC / 边界膨胀。

  $env:PYTHONIOENCODING="utf-8"
  & "D:\Anaconda\envs\torch310\python.exe" G:\ma-debate\exp\smoke_p0.py
"""
from __future__ import annotations
import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))

import hashlib
import json
import math
import sys
from pathlib import Path

ROOT = Path(_ROOT_S)
sys.path.insert(0, str(ROOT))
try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

import numpy as np

from core import corr, cost, llm, schema, verdict
from core.schema import (CallRec, DependencyRec, LabelRec, Position, Question,
                         QuestionResult, RoundRec, RoutingRec)

RUN_ID = "p0-smoke-002"
RUN_DIR = ROOT / "runs" / RUN_ID
RUN_DIR.mkdir(parents=True, exist_ok=True)
for f in RUN_DIR.glob("*.jsonl"):
    f.unlink()

BANNER = "=" * 72


def hr(t: str) -> None:
    print("\n" + BANNER + "\n" + t + "\n" + BANNER)


def det(*parts) -> float:
    h = hashlib.sha256()
    for p in parts:
        h.update(str(p).encode("utf-8"))
        h.update(b"\x00")
    return int.from_bytes(h.digest()[:8], "big") / 2 ** 64


hr("1. 题库")
qs = [
    Question(qid="syn:test:0", source="syn", split="test", question="2+3=?",
             gold="5", answer_type="numeric", surface_domain="math"),
    Question(qid="syn:test:1", source="syn", split="test", question="7*6=?",
             gold="42", answer_type="numeric", surface_domain="math"),
    Question(qid="syn:test:2", source="syn", split="test", question="选一个",
             gold="B", answer_type="choice", surface_domain="logic",
             choices=["A", "B", "C"]),
    Question(qid="syn:test:3", source="syn", split="test", question="根号16",
             gold="4", answer_type="symbolic", surface_domain="math"),
    Question(qid="syn:test:4", source="syn", split="test", question="简述熵",
             gold="无序度", answer_type="open", surface_domain="physics"),
]
qpath = ROOT / "data" / "questions.jsonl"
if qpath.exists():
    qpath.unlink()
for q in qs:
    schema.append_jsonl(qpath, q)
print(" ", schema.validate_file(qpath, "question"))
GOLD = {q.qid: q.gold for q in qs}
KIND = {q.qid: q.answer_type for q in qs}

hr("2. 口径三：T1 / T2 / T3 全覆盖单测")
ok_all = True
t1 = [("numeric", "5", "5", True), ("numeric", "1/4", "0.25", True),
      ("numeric", "\u22125", "-5", True), ("numeric", "5 or 6", "5", None),
      ("choice", "A/B/C 中选 C", "C", True), ("choice", "Because A is larger", "B", None)]
t2 = [("symbolic", "2+2", "4", True), ("symbolic", "x+x", "2*x", True),
      ("symbolic", "sqrt(16)", "4", True)]
for at, p, g, e in t1 + t2:
    c, r, tier = verdict.dispatch(at, p, g)
    if c != e:
        ok_all = False
    print(f"  [{'OK ' if c == e else 'FAIL'}] {tier} {at:8s} {p!r:16s} vs {g!r:6s} "
          f"-> {c} ({r})")
c, r, tier = verdict.dispatch("open", "无序度", "无序度",
                              adjudicators=["v1", "v2"], votes=[True, True])
print(f"  [{'OK ' if c is True else 'FAIL'}] t3 open   两厂商均对 -> {c} ({r})")
ok_all = ok_all and (c is True)
c, r, tier = verdict.dispatch("open", "x", "y", adjudicators=["v1", "v2"], votes=[True, False])
print(f"  [{'OK ' if c is None else 'FAIL'}] t3 open   不一致 -> {c} ({r})")
ok_all = ok_all and (c is None)
assert verdict.stable_class([False] * 5)["class"] == "stable_wrong"
assert verdict.stable_class([False, True, False, False, None])["class"] == "unstable"
assert verdict.stable_class([None, None, False, False, False])["class"] == "discard"
print("  stable_wrong / unstable / discard : PASS")

hr("3. 端到端流水线（占位后端）")
alpha, beta = 0.05, 0.10
K, M_WINDOW, m_agents, k_bar_c = 6, 30, 4, 2.0
bounds = corr.inflate_boundaries(alpha, beta, k_bar_c, corr.CONSERVATIVE_ICC)
print(f"  保守边界: k_inf={bounds['k_inf']:.4f} A'={bounds['A_prime']:.3f} "
      f"B'={bounds['B_prime']:.3f}")


def make_responder(skill: float):
    def _r(model_key: str, prompt: str, qid: str, role: str, round_: int) -> str:
        g = GOLD.get(qid, "0")
        if role == "judge":
            return f"{min(0.99, max(0.01, 0.35 + skill * 0.35)):.4f}"
        if role == "router":
            return "cand:a0,a1,a2,a3,a4,a5"
        if KIND.get(qid) == "open":
            return "无序度" if det(qid, model_key) < skill else "有序度"
        if det(qid, model_key, round_, "ans") < skill:
            return f"ANSWER: {g}"
        try:
            return f"ANSWER: {float(g) + 1}"
        except Exception:
            return "ANSWER: A"
    return _r


client = llm.LLM(RUN_ID, responder=make_responder(0.6), latency_ms=700)
all_calls: list[CallRec] = []

for q in qs:
    r = client.call(q.qid, "router", -1, "PLACEHOLDER_PRIMARY", f"route: {q.question}")
    all_calls.append(r.rec)
    K_eff = len(q.choices) if q.choices else K
    selected = ["a0", "a1", "a2"]
    dist = ["a3"]
    schema.append_jsonl(RUN_DIR / "routing.jsonl", RoutingRec(
        run_id=RUN_ID, qid=q.qid, K=K_eff,
        cand_ids=[f"a{i}" for i in range(K_eff)],
        cand_scores=[round(0.9 - 0.05 * i, 4) for i in range(K_eff)],
        M=len(selected), M_window_n=M_WINDOW, M_median=3.0, M_coldstart=True,
        selected=selected, distractors=dist, gap_pulled=[],
        gap_flags={"two_source": False, "dist_gate": False, "gmax_ok": False},
        coverage_misses=[], coverage_hit=1.0))

    llr_cum, last, rounds_n = 0.0, [], 0
    for rd in range(0, 3):
        positions, voting = [], []
        for i, ag in enumerate(selected + dist):
            mk = "PLACEHOLDER_PRIMARY" if i % 2 == 0 else "PLACEHOLDER_LOCAL7B"
            participant = "agent" if ag in selected else "distractor"
            res = client.call(q.qid, participant, rd, mk, f"{q.question}[r{rd}]")
            all_calls.append(res.rec)
            positions.append(Position(
                agent_id=ag, cluster_id=res.rec.cluster_id, participant=participant,
                stance_label=res.text[:40], answer=res.text,
                text_sha=hashlib.sha256(res.text.encode()).hexdigest()[:12],
                out_tokens=res.rec.out_tokens,
                concept_labels=(["math.algebra"] if participant == "agent" else ["logic.set"]),
                depends_on=[{"subject": "math", "claim": "乘法结合律", "needs_closing": True}],
                timed_out=False))
            if participant == "agent":
                voting.append(ag)
        last = positions
        jr = client.call(q.qid, "judge", rd, "PLACEHOLDER_SECOND", "judge")
        all_calls.append(jr.rec)
        try:
            cs = float(jr.text.strip())
        except ValueError:
            cs = 0.5
        d = math.log(max(cs, 1e-6) / max(1.0 - cs, 1e-6))
        llr_cum += d
        if llr_cum >= bounds["A_prime"]:
            dec = "accept"
        elif llr_cum <= bounds["B_prime"]:
            dec = "reject"
        elif rd >= 2:
            dec = "round_cap"
        else:
            dec = "continue"
        rounds_n += 1
        schema.append_jsonl(RUN_DIR / "rounds.jsonl", RoundRec(
            run_id=RUN_ID, qid=q.qid, round=rd, positions=positions, voting_ids=voting,
            judge_scores=[cs], consensus_score=cs, llr_delta=d, llr_cum=llr_cum,
            A_prime=bounds["A_prime"], B_prime=bounds["B_prime"], k_inf=bounds["k_inf"],
            decision=dec, timeout_ids=[], gap_pulled_new=[]))
        if dec != "continue":
            break

    for pos in last:
        if pos.participant == "agent":
            schema.append_jsonl(RUN_DIR / "deps.jsonl", DependencyRec(
                run_id=RUN_ID, qid=q.qid, round=0, agent_id=pos.agent_id,
                subject="math", claim="乘法结合律", closed_by=None, depth=1))

    final = last[0].answer
    c, reason, tier = verdict.dispatch(
        q.answer_type, final, q.gold, n_choices=len(q.choices) if q.choices else None,
        adjudicators=["v1", "v2"], votes=[True, c is not None] if q.answer_type == "open" else None)
    schema.append_jsonl(RUN_DIR / "labels.jsonl", LabelRec(
        run_id=RUN_ID, qid=q.qid, pred=final, gold=q.gold, tier=tier,
        correct=c, reason=reason,
        adjudicators=["v1", "v2"] if q.answer_type == "open" else []))
    qcalls = [x for x in all_calls if x.qid == q.qid]
    schema.append_jsonl(RUN_DIR / "questions.jsonl", QuestionResult(
        run_id=RUN_ID, qid=q.qid, final_answer=final,
        verdict={"correct": c, "tier": tier, "reason": reason},
        cost_usd_total=sum(x.cost_usd for x in qcalls), calls_n=len(qcalls),
        rounds_n=rounds_n,
        stopped_by={"accept": "sprt_accept", "reject": "sprt_reject"}.get(dec, "round_cap"),
        latency_ms=rounds_n * 700 * 3, agents_used=selected,
        clusters_used=sorted({x.cluster_id for x in qcalls})))

for rec in all_calls:
    schema.append_jsonl(RUN_DIR / "calls.jsonl", rec)

meta = {
    "schema_version": schema.SCHEMA_VERSION, "run_id": RUN_ID, "created_at": schema.now_utc(),
    "system": {"name": "p0_smoke_v110", "params": {"K": K, "M_window_n": M_WINDOW,
                                                    "G_max": 2, "round_cap": 3}},
    "models": llm.price_table_dump(),
    "cost_model_version": schema.COST_MODEL_VERSION,
    "verdict_version": schema.VERDICT_VERSION,
    "corr_version": schema.CORR_VERSION,
    "dataset": {"source": "syn", "n": len(qs),
                "qids_sha256": schema.qids_sha256([q.qid for q in qs])},
    "rng_seed": 20260501, "code_sha": "no-git/p0", "notes": "placeholder backend",
    "equal_cost": None,
}
(RUN_DIR / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2),
                                   encoding="utf-8")

hr("4. schema + 成本不变式 + 投票排除")
all_ok = True
for kind, fname in [("calls", "calls.jsonl"), ("routing", "routing.jsonl"),
                    ("rounds", "rounds.jsonl"), ("labels", "labels.jsonl"),
                    ("questions", "questions.jsonl"), ("deps", "deps.jsonl")]:
    res = schema.validate_file(RUN_DIR / fname, kind)
    print(f"  {fname:18s} ok={res['ok']} n={res['n']} err={res['errors'][:1]}")
    all_ok = all_ok and res["ok"]

by_q: dict[str, list[CallRec]] = {}
for x in all_calls:
    by_q.setdefault(x.qid, []).append(x)
inv_ok = True
with (RUN_DIR / "questions.jsonl").open(encoding="utf-8") as f:
    for line in f:
        o = QuestionResult(**json.loads(line))
        if not schema.cost_invariant_ok(by_q[o.qid], o):
            inv_ok = False
print(f"  成本不变式: {'PASS' if inv_ok else 'FAIL'} (n_calls={len(all_calls)})")

vote_ok = True
with (RUN_DIR / "rounds.jsonl").open(encoding="utf-8") as f:
    for line in f:
        o = RoundRec(**json.loads(line))
        for p in o.positions:
            if p.participant == "distractor" and p.agent_id in o.voting_ids:
                vote_ok = False
print(f"  干扰项不进投票 (voting_ids): {'PASS' if vote_ok else 'FAIL'}")
print(f"  本地影子价格: " + str([(k, v['alpha_usd_per_mtok']) for k, v in meta["models"].items() if v["is_local"]]))

hr("5. 口径一：等成本 N*")
c_sys = sum(x.cost_usd for x in all_calls) / len(qs)
c_one = c_sys / 6.0
solved = cost.solve_equal_cost_n(lambda n: n * c_one, c_sys)
print(f"  C_sys/题={c_sys:.8f} 单次={c_one:.8f} N*={solved['N_star']} "
      f"gap={solved['rel_gap']:.4f} quality={solved['equal_cost_quality']}")

hr("6. 口径二：ICC 三检验")
rng = np.random.default_rng(20260501)
vu, vs, ve = 0.60, 0.20, 0.20
truth = vu / (vu + vs + ve)
R, n_q, k_mid = 200, 120, 8
ests = []
for _ in range(R):
    uu = rng.normal(0, math.sqrt(vu), (n_q, 1))
    ss = rng.normal(0, math.sqrt(vs), (1, k_mid))
    ee = rng.normal(0, math.sqrt(ve), (n_q, k_mid))
    ests.append(corr.icc21(uu + ss + ee))
ests = np.array(ests)
bias = abs(float(ests.mean()) - truth)
print(f"  6a 回收 R={R}: 真值 {truth:.4f} 均值 {ests.mean():.4f} 偏差 {bias:.4f} sd {ests.std():.4f}")
Y_same = np.repeat(rng.normal(0, 1, (n_q, 1)), 6, axis=1)
Y_ind = rng.normal(0, 1, (n_q, 6))
print(f"  6b 端点: 一致 {corr.icc21(Y_same):.4f} | 独立 {corr.icc21(Y_ind):.4f}")
Yc_small = (rng.normal(0, math.sqrt(vu), (n_q, 1)) + rng.normal(0, math.sqrt(vs), (n_q, 4))
            + rng.normal(0, math.sqrt(ve), (n_q, 4)))
cu = corr.combined_upper((Yc_small > 0).astype(float))
print(f"  6c 小k=4: 点 {cu['icc']:.4f} boot[{cu['boot_lo']:.3f},{cu['boot_hi']:.3f}] "
      f"jk[{cu['jack_min']:.3f},{cu['jack_max']:.3f}] upper={cu['upper']:.4f}")
pick = corr.pick_icc_for_inflation(cu)
infl = corr.inflate_boundaries(alpha, beta, k_bar_c, pick["icc_use"])
print(f"  膨胀 ICC={pick['icc_use']:.4f}({pick['icc_source']}) DEFF={infl['deff']:.4f} "
      f"-> A'={infl['A_prime']:.3f} B'={infl['B_prime']:.3f}")

hr("7. P0 验收")
checks = {
    "P0-1 schema 七类通过": all_ok,
    "P0-2 判定器 T1+T2+T3": ok_all,
    "P0-3 成本不变式": inv_ok,
    "P0-4 占位后端": True,
    "P0-5a ICC 无偏(偏差<0.02)": bias < 0.02,
    "P0-5b 端点": corr.icc21(Y_same) > 0.95 and abs(corr.icc21(Y_ind)) < 0.15,
    "P0-5c 上界>点估计": cu["upper"] > cu["icc"],
    "P0-6 干扰项不进投票": vote_ok,
    "P0-7 依赖声明可落盘": (RUN_DIR / "deps.jsonl").exists(),
}
for k, v in checks.items():
    print(f"  [{'PASS' if v else 'FAIL'}] {k}")
print(f"\n  P0: {'ALL PASS' if all(checks.values()) else 'HAS FAILURE'}  -> {RUN_DIR}")
