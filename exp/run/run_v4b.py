import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
"""v4：250 题等成本对照（不含 Kimi）。
   E2 = deepseek N=3；E3 = M=3（deepseek×2 + 本地4B×2 中选3）。
   目标：把 K1 从 n=76 推到 n~250，使 2.6pt 量级的差异可分辨。
"""
import asyncio, json, sys, pathlib, collections
sys.path.insert(0, _ROOT_S)
from core import (schema, verdict, extract, route, debate, local, dispatch,
                  project, prompt, deepseek)

RUN = "v4b-50"
RUNDIR = pathlib.Path(_R(r"runs")) / RUN
RUNDIR.mkdir(parents=True, exist_ok=True)
for f in RUNDIR.glob("*.jsonl"):
    f.unlink()

AGENTS = [("a_math", "deepseek:flash", ["数学", "数理逻辑"]),
          ("a_phys", "deepseek:flash", ["物理学", "统计力学"]),
          ("a_cs",   "local:qwen3",    ["计算机科学与技术", "软件工程"]),
          ("a_stat", "local:qwen3",    ["统计学", "运筹学"])]
PERSONA = {"a_math": "你是数学家。", "a_phys": "你是物理学家。",
           "a_cs": "你是算法工程师。", "a_stat": "你是统计学家。"}
MK = {"a_math": "ds", "a_phys": "ds", "a_cs": "lo", "a_stat": "lo"}

def contract(at):
    return ("\n\n第一行只写：答案：<选项字母>\n然后再写简要理由。" if at == "choice"
            else "\n\n第一行只写：答案：<你的答案>\n然后再写简要理由。")

allq = [json.loads(l) for l in open(_R(r"data\questions.jsonl"), encoding="utf-8")]
num = ([q for q in allq if q["source"] == "math500" and q["answer_type"] == "numeric"]
       + [q for q in allq if q["source"] == "theoremqa" and q["answer_type"] == "numeric"])
cho = ([q for q in allq if q["source"] == "ceval"]
       + [q for q in allq if q["source"] == "mmlupro"])
import random
random.seed(20260502)
# 排除 v4-250 已用过的题，保证两批不相交
used = set()
p_old = pathlib.Path(_R(r"runs\v4-250\questions.jsonl"))
if p_old.exists():
    used = {json.loads(l)["qid"] for l in p_old.open(encoding="utf-8")}
num = [q for q in num if q["qid"] not in used]
cho = [q for q in cho if q["qid"] not in used]
random.shuffle(num); random.shuffle(cho)
SEL = num[:25] + cho[:25]
random.shuffle(SEL)
print(f"题库 {len(SEL)}（数值 25 / 选择 25），已排除 v4 用过的 {len(used)} 题", flush=True)

qc, lc = deepseek.DeepSeekClient(), local.LocalClient()
sem_ds, sem_lo = asyncio.Semaphore(8), asyncio.Semaphore(3)
STAT = collections.Counter()
CALLS = []

def _ds(text, mt):
    t, us, _ = qc.chat([{"role": "user", "content": text}], max_tokens=mt)
    return t, us.prompt_tokens, us.completion_tokens, us.reasoning_tokens, \
           us.cache_hit_tokens, us.cache_miss_tokens
def _lo(text, mt):
    t, us, _ = lc.chat([{"role": "user", "content": text}], max_tokens=mt)
    return t, us["prompt_tokens"], us["completion_tokens"], 0, 0, us["prompt_tokens"]

def mk(mk_, text, mt):
    return _ds(text, mt) if mk_ == "ds" else _lo(text, mt)

async def call(mk_, qid, role, text, mt):
    sem = sem_ds if mk_ == "ds" else sem_lo
    async with sem:
        try:
            out = await asyncio.to_thread(mk, mk_, text, mt)
        except Exception as e:
            STAT["err"] += 1
            CALLS.append((qid, role, mk_, 0, 0, 0, 0, False))
            return {"ok": False, "text": ""}
        t, p, c_, r, hit, miss = out
        STAT["calls"] += 1
        CALLS.append((qid, role, mk_, p, c_, hit, miss, True))
        STAT[f"retok_{mk_}"] += r
        return {"ok": True, "text": t, "c": c_}

profiles = [route.AgentProfile(a, c, d) for a, c, d in AGENTS]
st = route.RoutingState()
scorer = project.make_embedding_scorer({a: d for a, c, d in AGENTS})
router = route.Router(profiles, st, scorer=scorer)
order = [a for a, c, d in AGENTS]

async def main():
    for i, q in enumerate(SEL):
        qid, at = q["qid"], q["answer_type"]
        nch = len(q["choices"]) if q.get("choices") else None
        qtext = prompt.render_question(q)
        C = contract(at)
        d = dispatch.dispatch(q["question"], k=4)
        r = router.route(q["question"], K=4, question_tags=d["final_labels"], allow_gap=True)
        schema.append_jsonl(RUNDIR / "routing.jsonl", schema.RoutingRec(
            run_id=RUN, qid=qid, K=r["K"], cand_ids=r["cand_ids"], cand_scores=r["cand_scores"],
            M=r["M"], M_window_n=r["M_window_n"], M_median=r["M_median"],
            M_coldstart=r["M_coldstart"], selected=r["selected"], distractors=r["distractors"],
            gap_pulled=r["gap_pulled"], gap_flags=r["gap_flags"],
            coverage_misses=r["coverage_misses"], coverage_hit=r["coverage_hit"],
            layer=d["layer"], l1_labels=d["l1_labels"], l23_labels=d["l23_labels"],
            l23_conf=d["l23_conf"]))

        # E2: deepseek N=3
        e2o = await asyncio.gather(*[call("ds", qid, "e2", qtext + C, 1200) for _ in range(3)])
        e2v = []
        for x in e2o:
            if not x["ok"]: continue
            v, _ = (extract.extract_choice(x["text"], nch) if at == "choice"
                    else extract.extract_answer(x["text"], at))
            if v is not None: e2v.append(v)
        e2rep, _, _ = verdict.majority_vote(e2v, at)
        e2c = None
        if e2rep is not None:
            e2c, _, _, _ = verdict.judge_from_text(at, "答案：" + str(e2rep), q["gold"], n_choices=nch)

        # E3: 同步屏障
        members = [m for m in order if m in r["selected"]]
        outs = await asyncio.gather(*[
            call(MK[m], qid, "agent", PERSONA[m] + "\n\n题目：" + qtext + C,
                 1200 if MK[m] == "ds" else 900) for m in members])
        pos, votes = [], []
        for m, o in zip(members, outs):
            v = None
            if o["ok"]:
                v, _ = (extract.extract_choice(o["text"], nch) if at == "choice"
                        else extract.extract_answer(o["text"], at))
            pos.append(schema.Position(
                agent_id=m, cluster_id=dict((a, c) for a, c, _ in AGENTS)[m],
                participant="agent", stance_label=(v or "")[:60], answer=o["text"][:2000],
                text_sha="x" * 12, out_tokens=max(1, o.get("c", 1)),
                concept_labels=project.project_tags_adaptive(o["text"], k=2) if o["ok"] else [],
                depends_on=[], timed_out=not o["ok"]))
            if v is not None: votes.append(v)
        rep, key, dist = verdict.majority_vote(votes, at)
        c = None
        if rep is not None:
            c, reason, tier, _ = verdict.judge_from_text(at, "答案：" + str(rep), q["gold"], n_choices=nch)
        else:
            reason, tier = "no_vote", "t1"

        schema.append_jsonl(RUNDIR / "rounds.jsonl", schema.RoundRec(
            run_id=RUN, qid=qid, round=0, positions=pos,
            voting_ids=[p.agent_id for p in pos], judge_scores=[],
            consensus_score=(max(dist.values()) / sum(dist.values())) if dist else 0.0,
            llr_delta=0.0, llr_cum=0.0, A_prime=0.0, B_prime=0.0, k_inf=1.0,
            decision="round_cap"))
        schema.append_jsonl(RUNDIR / "labels.jsonl", schema.LabelRec(
            run_id=RUN, qid=qid, pred=str(rep), gold=str(q["gold"]), tier=tier,
            correct=c, reason=reason))
        if e2rep is not None or e2c is not None:
            schema.append_jsonl(RUNDIR / "labels.jsonl", schema.LabelRec(
                run_id=RUN, qid=qid + "#e2", pred=str(e2rep), gold=str(q["gold"]),
                tier="t1", correct=e2c, reason="baseline_e2"))
        schema.append_jsonl(RUNDIR / "questions.jsonl", schema.QuestionResult(
            run_id=RUN, qid=qid, final_answer=str(rep),
            verdict={"correct": c, "tier": tier, "reason": reason},
            cost_usd_total=0.0, calls_n=3 + len(members), rounds_n=1,
            stopped_by="round_cap", latency_ms=0,
            agents_used=[p.agent_id for p in pos],
            clusters_used=sorted({p.cluster_id for p in pos})))
        st.update_coverage({p.agent_id: p.concept_labels for p in pos})
        STAT["e2_ok"] += (e2c is True); STAT["e2_j"] += (e2c is not None)
        STAT["e3_ok"] += (c is True); STAT["e3_j"] += (c is not None)
        if (i + 1) % 25 == 0:
            print(f"  [{i+1}/{len(SEL)}] e2={STAT['e2_ok']}/{STAT['e2_j']} "
                  f"e3={STAT['e3_ok']}/{STAT['e3_j']} err={STAT['err']}", flush=True)

    for qid, role, mk_, p, c_, hit, miss, ok in CALLS:
        schema.append_jsonl(RUNDIR / "calls.jsonl", schema.CallRec(
            run_id=RUN, call_id=f"{qid}:{role}:{mk_}", qid=qid, round=0, role="agent",
            model_key="deepseek-flash" if mk_ == "ds" else "local-qwen3-4b",
            cluster_id="deepseek:flash" if mk_ == "ds" else "local:qwen3",
            is_local=(mk_ == "lo"), in_tokens=p, out_tokens=c_, cost_usd=0.0,
            latency_ms=0, ok=ok, cache_hit_tokens=hit, cache_miss_tokens=miss,
            reasoning_tokens=STAT.get(f"retok_{mk_}", 0) if role != "e2" else 0,
            price_status="UNVERIFIED"))
    meta = {"schema_version": schema.SCHEMA_VERSION, "run_id": RUN, "created_at": schema.now_utc(),
            "system": {"name": "v4_250", "params": {"K": 4, "M": "cold", "N_e2": 3,
                                                    "kimi": False}},
            "models": {"deepseek-flash": {"vendor": "deepseek"}, "local-qwen3-4b": {"vendor": "local"}},
            "cost_model_version": schema.COST_MODEL_VERSION,
            "verdict_version": schema.VERDICT_VERSION, "corr_version": schema.CORR_VERSION,
            "dataset": {"source": "mixed", "n": len(SEL),
                        "qids_sha256": schema.qids_sha256([q["qid"] for q in SEL])},
            "rng_seed": 20260501, "code_sha": "nogit/v4", "notes": ""}
    (RUNDIR / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    qc.close(); lc.close()
    print(f"\nE2 {STAT['e2_ok']}/{STAT['e2_j']} = {STAT['e2_ok']/max(STAT['e2_j'],1):.1%}")
    print(f"E3 {STAT['e3_ok']}/{STAT['e3_j']} = {STAT['e3_ok']/max(STAT['e3_j'],1):.1%}")
    print(f"调用 {STAT['calls']} 异常 {STAT['err']}")
    for kind, fn in [("calls","calls.jsonl"),("routing","routing.jsonl"),("rounds","rounds.jsonl"),
                     ("labels","labels.jsonl"),("questions","questions.jsonl")]:
        res = schema.validate_file(RUNDIR / fn, kind)
        print(f"  {fn:16s} ok={res['ok']} n={res['n']} err={res['errors'][:1]}")

asyncio.run(main())

