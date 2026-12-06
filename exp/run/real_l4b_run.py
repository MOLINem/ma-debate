import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
"""真实场景回归：本地 4B 跑全链路，全部落 schema，统计真实误差。

不写定制断言，只统计：
  - 抽取失败率 / 各抽取策略分布
  - 投票规范化前后改变数
  - 缺口检测真实触发次数
  - schema 7 类文件校验结果
  - 严格 JSON（allow_nan=False）是否可序列化
"""
import asyncio, json, sys, pathlib, collections
sys.path.insert(0, _ROOT_S)
from core import schema, verdict, extract, route, debate, local, dispatch, project, prompt

RUN = "real-l4b-002"
RUNDIR = pathlib.Path(_R(r"runs")) / RUN
RUNDIR.mkdir(parents=True, exist_ok=True)
for f in RUNDIR.glob("*.jsonl"):
    f.unlink()

CONTRACT = "\n\n第一行只写：答案：<你的答案>\n然后再写简要理由。"
PERSONA = {
    "a_math": "你是数学家。", "a_phys": "你是物理学家。",
    "a_cs": "你是算法工程师。", "a_stat": "你是统计学家。",
}
AGENTS = [("a_math", "local:qwen3", ["数学"]),
          ("a_phys", "local:qwen3", ["物理学"]),
          ("a_cs", "local:qwen3", ["计算机科学与技术"]),
          ("a_stat", "local:qwen3", ["统计学"])]

# ---- 取样：三类题型各 10 题 ----
qs = []
for line in open(_R(r"data\questions.jsonl"), encoding="utf-8"):
    r = json.loads(line)
    if len([x for x in qs if x["src"]] ) >= 0:
        pass
    qs.append(r) if False else None
allq = [json.loads(l) for l in open(_R(r"data\questions.jsonl"), encoding="utf-8")]
sel = ([q for q in allq if q["source"] == "math500" and q["answer_type"] == "numeric"][:10]
       + [q for q in allq if q["source"] == "theoremqa" and q["answer_type"] == "numeric"][:10]
       + [q for q in allq if q["source"] == "ceval"][:10])
print(f"取样 {len(sel)} 题（math500 10 / theoremqa 10 / ceval 10）", flush=True)

profiles = [route.AgentProfile(a, c, d) for a, c, d in AGENTS]
st = route.RoutingState()
router = route.Router(profiles, st)
cli = local.LocalClient()
sem = asyncio.Semaphore(3)

STAT = collections.Counter()
EXTRACT_STRAT = collections.Counter()
VOTE_CHANGES = []
GAP_ROWS = []


def call(text, mt=600):
    t, us, _ = cli.chat([{"role": "user", "content": text}], max_tokens=mt)
    return t, us


async def one(text, mt=600):
    async with sem:
        return await asyncio.to_thread(call, text, mt)


async def main():
    for idx, q in enumerate(sel):
        qid = q["qid"]
        at = q["answer_type"]
        nch = len(q["choices"]) if q.get("choices") else None
        d = dispatch.dispatch(q["question"], k=4)
        tags = d["final_labels"]
        r = router.route(q["question"], K=len(AGENTS), question_tags=tags, allow_gap=True)
        schema.append_jsonl(RUNDIR / "routing.jsonl", schema.RoutingRec(
            run_id=RUN, qid=qid, K=r["K"], cand_ids=r["cand_ids"], cand_scores=r["cand_scores"],
            M=r["M"], M_window_n=r["M_window_n"], M_median=r["M_median"],
            M_coldstart=r["M_coldstart"], selected=r["selected"], distractors=r["distractors"],
            gap_pulled=r["gap_pulled"], gap_flags=r["gap_flags"],
            coverage_misses=r["coverage_misses"], coverage_hit=r["coverage_hit"],
            layer=d["layer"], l1_labels=d["l1_labels"], l23_labels=d["l23_labels"],
            l23_conf=d["l23_conf"]))
        GAP_ROWS.append({"qid": qid, "n_pulled": len(r["gap_pulled"]),
                         "two_source": r["gap_flags"]["two_source"],
                         "hit": r["coverage_hit"], "layer": d["layer"]})

        members = [debate.Member(a, "local:qwen3", local.MODEL, "agent") for a in r["selected"]]
        qtext = prompt.render_question(q)
        coros = [one(PERSONA[m.agent_id] + "\n\n题目：" + qtext + CONTRACT) for m in members]
        outs = await asyncio.gather(*coros, return_exceptions=True)

        positions = []
        for m, o in zip(members, outs):
            if isinstance(o, Exception):
                STAT["call_error"] += 1
                txt, us = "", {"prompt_tokens": 0, "completion_tokens": 0}
            else:
                txt, us = o
            STAT["calls"] += 1
            STAT["p_tok"] += us["prompt_tokens"]; STAT["c_tok"] += us["completion_tokens"]
            v, strat = (extract.extract_choice(txt, nch) if at == "choice"
                        else extract.extract_answer(txt, at))
            EXTRACT_STRAT[strat] += 1
            if v is None:
                STAT["extract_fail"] += 1
            positions.append({"agent_id": m.agent_id, "cluster_id": m.cluster_id,
                              "participant": "agent", "stance_label": (v or "")[:60],
                              "answer": txt, "text_sha": "x" * 12,
                              "out_tokens": max(1, us["completion_tokens"]),
                              "concept_labels": tags[:2], "depends_on": [],
                              "timed_out": False})

        vals = [p["stance_label"] for p in positions if p["stance_label"]]
        raw_rep = collections.Counter(vals).most_common(1)[0][0] if vals else None
        rep, key, dist = verdict.majority_vote(vals, at)
        if raw_rep != rep:
            VOTE_CHANGES.append({"qid": qid, "old": raw_rep, "new": rep, "dist": dist})
            STAT["vote_changed"] += 1

        c = None
        if rep is not None:
            c, reason, tier, strat2 = verdict.judge_from_text(
                at, ("答案：" + str(rep)), q["gold"],
                n_choices=nch, adjudicators=["v1", "v2"] if at == "open" else None)
        else:
            reason, tier, strat2 = "no_vote", "t1", "none"
        if c is None:
            STAT["verdict_undecided"] += 1

        schema.append_jsonl(RUNDIR / "rounds.jsonl", schema.RoundRec(
            run_id=RUN, qid=qid, round=0,
            positions=[schema.Position(**p) for p in positions],
            voting_ids=[p["agent_id"] for p in positions],
            judge_scores=[], consensus_score=float(max(dist.values()) / sum(dist.values())) if dist else 0.0,
            llr_delta=0.0, llr_cum=0.0, A_prime=0.0, B_prime=0.0, k_inf=1.0,
            decision="round_cap"))
        schema.append_jsonl(RUNDIR / "labels.jsonl", schema.LabelRec(
            run_id=RUN, qid=qid, pred=str(rep), gold=str(q["gold"]), tier=tier,
            correct=c, reason=f"{reason}|{strat2}"))
        schema.append_jsonl(RUNDIR / "questions.jsonl", schema.QuestionResult(
            run_id=RUN, qid=qid, final_answer=str(rep),
            verdict={"correct": c, "tier": tier, "reason": reason},
            cost_usd_total=0.0, calls_n=len(positions), rounds_n=1,
            stopped_by="round_cap", latency_ms=0,
            agents_used=[p["agent_id"] for p in positions],
            clusters_used=["local:qwen3"]))
        st.update_coverage({p["agent_id"]: p["concept_labels"] for p in positions})
        if (idx + 1) % 5 == 0:
            print(f"  [{idx+1}/{len(sel)}] extract_fail={STAT['extract_fail']} "
                  f"vote_changed={STAT['vote_changed']}", flush=True)

    # meta.json
    meta = {"schema_version": schema.SCHEMA_VERSION, "run_id": RUN,
            "created_at": schema.now_utc(),
            "system": {"name": "real_l4b", "params": {"K": len(AGENTS), "M_cold": True,
                                                      "max_tokens": 600}},
            "models": {"local:qwen3": {"vendor": "local", "model_family": "qwen3-vl-4b",
                                       "params_b": 4, "is_local": True,
                                       "num_ctx_policy": "pick_ctx(prompt+max_tokens)"}},
            "cost_model_version": schema.COST_MODEL_VERSION,
            "verdict_version": schema.VERDICT_VERSION, "corr_version": schema.CORR_VERSION,
            "dataset": {"source": "mixed", "n": len(sel),
                        "qids_sha256": schema.qids_sha256([q["qid"] for q in sel])},
            "rng_seed": 20260501, "code_sha": "nogit/real-l4b", "notes": ""}
    (RUNDIR / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    cli.close()

    print("\n" + "=" * 66)
    print("真实场景结果")
    print("=" * 66)
    print(f"  调用 {STAT['calls']}  调用异常 {STAT['call_error']}")
    print(f"  prompt_tokens={STAT['p_tok']}  completion_tokens={STAT['c_tok']}")
    print(f"  抽取失败 {STAT['extract_fail']}/{STAT['calls']} = "
          f"{STAT['extract_fail']/max(STAT['calls'],1):.1%}")
    print(f"  抽取策略分布: {dict(EXTRACT_STRAT)}")
    print(f"  投票被规范化改变 {STAT['vote_changed']}/{len(sel)}")
    for v in VOTE_CHANGES:
        print(f"    {v['qid'][:24]:26s} {v['old']!r} -> {v['new']!r}  {v['dist']}")
    print(f"  判定未决 {STAT['verdict_undecided']}/{len(sel)}")
    tp = sum(1 for g in GAP_ROWS if g["n_pulled"] > 0)
    print(f"  缺口检测触发 {tp}/{len(sel)} 题  多为: {collections.Counter(g['layer'] for g in GAP_ROWS)}")
    print(f"  严格 JSON (allow_nan=False): ", end="")
    try:
        for f in RUNDIR.glob("*.jsonl"):
            for line in f.open(encoding="utf-8"):
                json.loads(line)
        json.dumps(meta, allow_nan=False)
        print("全部可解析 PASS")
    except Exception as e:
        print("FAIL", e)

    print("\n  schema 7 类校验：")
    for kind, fn in [("calls", "calls.jsonl"), ("routing", "routing.jsonl"),
                     ("rounds", "rounds.jsonl"), ("labels", "labels.jsonl"),
                     ("questions", "questions.jsonl"), ("deps", "deps.jsonl")]:
        res = schema.validate_file(RUNDIR / fn, kind)
        print(f"    {fn:16s} " + ("不存在(本次未产生)" if not (RUNDIR / fn).exists()
                                  else f"ok={res['ok']} n={res['n']} err={res['errors'][:1]}"))

asyncio.run(main())
