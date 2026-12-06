import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
"""v5：K=5、M=3，**真正调用**干扰项与缺口拉入，测量二者是否改变结果。
   三臂离线可比：
     A = 仅 selected（此前所有 run 的实际行为）
     B = selected + gap_pulled（拉入者进投票）
     C = 与 B 相同，但干扰项的概念标签也进覆盖表（影响后续路由）
"""
import asyncio, json, sys, pathlib, collections, random
sys.path.insert(0, _ROOT_S)
from core import (schema, verdict, extract, route, local, dispatch, project, prompt,
                  deepseek, kimi)

RUN = "v5-real"
RUNDIR = pathlib.Path(_R(r"runs")) / RUN
RUNDIR.mkdir(parents=True, exist_ok=True)
for f in RUNDIR.glob("*.jsonl"):
    f.unlink()

AGENTS = [("a_math", "deepseek:flash", ["数学", "数理逻辑"]),
          ("a_phys", "deepseek:flash", ["物理学", "统计力学"]),
          ("a_cs",   "local:qwen3",    ["计算机科学与技术", "软件工程"]),
          ("a_stat", "local:qwen3",    ["统计学", "运筹学"]),
          ("a_kimi", "moonshot:kimi",  ["经济学", "管理学"])]
PERSONA = {"a_math": "你是数学家。", "a_phys": "你是物理学家。", "a_cs": "你是算法工程师。",
           "a_stat": "你是统计学家。", "a_kimi": "你是跨学科分析师。"}
MK = {"a_math": "ds", "a_phys": "ds", "a_cs": "lo", "a_stat": "lo", "a_kimi": "km"}

def contract(at):
    return ("\n\n第一行只写：答案：<选项字母>\n然后再写简要理由。" if at == "choice"
            else "\n\n第一行只写：答案：<你的答案>\n然后再写简要理由。")

allq = [json.loads(l) for l in open(_R(r"data\questions.jsonl"), encoding="utf-8")]
used = set()
for r in ("v4-250", "v4b-50"):
    p = pathlib.Path(_R(r"runs")) / r / "questions.jsonl"
    if p.exists():
        used |= {json.loads(l)["qid"] for l in p.open(encoding="utf-8")}
num = [q for q in allq if q["answer_type"] == "numeric" and q["qid"] not in used]
cho = [q for q in allq if q["answer_type"] == "choice" and q["qid"] not in used]
random.seed(20260503); random.shuffle(num); random.shuffle(cho)
SEL = num[:30] + cho[:30]; random.shuffle(SEL)
print(f"v5 题库 {len(SEL)}（数值 30 / 选择 30），排除已用 {len(used)} 题", flush=True)

qc, lc, kc = deepseek.DeepSeekClient(), local.LocalClient(), kimi.KimiClient()
sem = {"ds": asyncio.Semaphore(8), "lo": asyncio.Semaphore(3), "km": asyncio.Semaphore(2)}
STAT = collections.Counter()
CALLS = []

def _do(mk_, text, mt):
    if mk_ == "ds":
        t, us, _ = qc.chat([{"role": "user", "content": text}], max_tokens=mt)
        return t, us.prompt_tokens, us.completion_tokens, us.cache_hit_tokens, us.cache_miss_tokens
    if mk_ == "km":
        t, us, _ = kc.chat([{"role": "user", "content": text}], max_tokens=mt)
        return t, us["prompt_tokens"], us["completion_tokens"], 0, us["prompt_tokens"]
    t, us, _ = lc.chat([{"role": "user", "content": text}], max_tokens=mt)
    return t, us["prompt_tokens"], us["completion_tokens"], 0, us["prompt_tokens"]

async def call(mk_, qid, role, text, mt):
    async with sem[mk_]:
        try:
            out = await asyncio.to_thread(_do, mk_, text, mt)
        except Exception as e:
            STAT[f"err_{role}"] += 1
            return {"ok": False, "text": "", "c": 0}
        t, p, c_, hit, miss = out
        STAT["calls"] += 1
        CALLS.append((qid, role, mk_, p, c_, hit, miss))
        return {"ok": True, "text": t, "c": c_}

profiles = [route.AgentProfile(a, c, d) for a, c, d in AGENTS]
st = route.RoutingState()
scorer = project.make_embedding_scorer({a: d for a, c, d in AGENTS})
router = route.Router(profiles, st, scorer=scorer)
CMAP = dict((a, c) for a, c, _ in AGENTS)

def parse(o, at, nch):
    if not o["ok"]: return None
    v, _ = (extract.extract_choice(o["text"], nch) if at == "choice"
            else extract.extract_answer(o["text"], at))
    return v

def vote_of(vals, at):
    if not vals: return None
    rep, _, _ = verdict.majority_vote(vals, at)
    return rep

def judge(at, rep, gold, nch):
    if rep is None: return None, "no_vote"
    c, reason, _, _ = verdict.judge_from_text(at, "答案：" + str(rep), gold, n_choices=nch)
    return c, reason

async def main():
    for i, q in enumerate(SEL):
        qid, at = q["qid"], q["answer_type"]
        nch = len(q["choices"]) if q.get("choices") else None
        qtext = prompt.render_question(q); C = contract(at)
        d = dispatch.dispatch(q["question"], k=5)
        r = router.route(q["question"], K=5, question_tags=d["final_labels"], allow_gap=True)
        sel = [m for m in r["selected"]]
        dist = [m for m in r["distractors"]]
        gap = [m for m in r["gap_pulled"] if m not in sel]
        allm = sel + [m for m in dist + gap if m not in sel]
        STAT[f"n_dist"] += len(dist); STAT[f"n_gap"] += len(gap)
        if gap: STAT["q_with_gap"] += 1
        if dist: STAT["q_with_dist"] += 1

        outs = await asyncio.gather(*[
            call(MK[m], qid, ("sel" if m in sel else ("gap" if m in gap else "dist")),
                 PERSONA[m] + "\n\n题目：" + qtext + C, 1000 if MK[m] != "lo" else 800)
            for m in allm])
        V, POS, LAB = {}, [], {}
        for m, o in zip(allm, outs):
            v = parse(o, at, nch)
            V[m] = v
            lab = project.project_tags_adaptive(o["text"], k=2) if o["ok"] else []
            LAB[m] = lab
            POS.append(schema.Position(
                agent_id=m, cluster_id=CMAP[m], participant=("agent"),
                stance_label=(v or "")[:60], answer=o["text"][:2000], text_sha="x" * 12,
                out_tokens=max(1, o.get("c", 1)), concept_labels=lab,
                depends_on=[], timed_out=not o["ok"]))

        votesA = [V[m] for m in sel if V[m]]
        votesB = [V[m] for m in sel + gap if V[m]]
        repA = vote_of(votesA, at); repB = vote_of(votesB, at)
        cA, _ = judge(at, repA, q["gold"], nch)
        cB, _ = judge(at, repB, q["gold"], nch)

        schema.append_jsonl(RUNDIR / "routing.jsonl", schema.RoutingRec(
            run_id=RUN, qid=qid, K=r["K"], cand_ids=r["cand_ids"], cand_scores=r["cand_scores"],
            M=r["M"], M_window_n=r["M_window_n"], M_median=r["M_median"],
            M_coldstart=r["M_coldstart"], selected=sel, distractors=dist,
            gap_pulled=gap, gap_flags=r["gap_flags"],
            coverage_misses=r["coverage_misses"], coverage_hit=r["coverage_hit"],
            layer=d["layer"], l1_labels=d["l1_labels"], l23_labels=d["l23_labels"],
            l23_conf=d["l23_conf"]))
        schema.append_jsonl(RUNDIR / "rounds.jsonl", schema.RoundRec(
            run_id=RUN, qid=qid, round=0, positions=POS, voting_ids=sel + gap,
            judge_scores=[], consensus_score=0.0, llr_delta=0.0, llr_cum=0.0,
            A_prime=0.0, B_prime=0.0, k_inf=1.0, decision="round_cap"))
        for tag, rep, c, vs in (("A", repA, cA, votesA), ("B", repB, cB, votesB)):
            schema.append_jsonl(RUNDIR / "labels.jsonl", schema.LabelRec(
                run_id=RUN, qid=f"{qid}#{tag}", pred=str(rep), gold=str(q["gold"]),
                tier="t1", correct=c, reason=f"arm_{tag}"))
        schema.append_jsonl(RUNDIR / "questions.jsonl", schema.QuestionResult(
            run_id=RUN, qid=qid, final_answer=str(repB),
            verdict={"correct": cB}, cost_usd_total=0.0,
            calls_n=len(allm), rounds_n=1, stopped_by="round_cap", latency_ms=0,
            agents_used=allm, clusters_used=sorted({CMAP[m] for m in allm})))
        # C 臂：干扰项标签也进覆盖表
        st.update_coverage({m: LAB[m] for m in allm})
        STAT["A_ok"] += (cA is True); STAT["A_j"] += (cA is not None)
        STAT["B_ok"] += (cB is True); STAT["B_j"] += (cB is not None)
        if (i + 1) % 10 == 0:
            print(f"  [{i+1}/{len(SEL)}] A={STAT['A_ok']}/{STAT['A_j']} "
                  f"B={STAT['B_ok']}/{STAT['B_j']} gap题={STAT['q_with_gap']} "
                  f"dist总={STAT['n_dist']} err={STAT['err_sel']+STAT['err_gap']+STAT['err_dist']}",
                  flush=True)

    for qid, role, mk_, p, c_, hit, miss in CALLS:
        schema.append_jsonl(RUNDIR / "calls.jsonl", schema.CallRec(
            run_id=RUN, call_id=f"{qid}:{role}:{mk_}", qid=qid, round=0, role="agent",
            model_key={"ds": "deepseek-flash", "lo": "local-qwen3-4b", "km": "kimi-k3"}[mk_],
            cluster_id={"ds": "deepseek:flash", "lo": "local:qwen3", "km": "moonshot:kimi"}[mk_],
            is_local=(mk_ == "lo"), in_tokens=p, out_tokens=c_, cost_usd=0.0, latency_ms=0,
            ok=True, cache_hit_tokens=hit, cache_miss_tokens=miss, reasoning_tokens=0,
            price_status="UNVERIFIED"))
    (RUNDIR / "meta.json").write_text(json.dumps({
        "schema_version": schema.SCHEMA_VERSION, "run_id": RUN, "created_at": schema.now_utc(),
        "system": {"name": "v5_real_distractor_gap",
                   "params": {"K": 5, "M": "cold", "execute_distractors": True,
                              "execute_gap_pull": True}},
        "models": {"deepseek-flash": {"vendor": "deepseek"},
                   "local-qwen3-4b": {"vendor": "local"}, "kimi-k3": {"vendor": "moonshot"}},
        "cost_model_version": schema.COST_MODEL_VERSION, "verdict_version": schema.VERDICT_VERSION,
        "corr_version": schema.CORR_VERSION,
        "dataset": {"source": "mixed", "n": len(SEL),
                    "qids_sha256": schema.qids_sha256([q["qid"] for q in SEL])},
        "rng_seed": 20260503, "code_sha": "nogit/v5", "notes": "first run executing distractors"},
        ensure_ascii=False, indent=2), encoding="utf-8")
    qc.close(); lc.close(); kc.close()
    print(f"\nA(仅selected) {STAT['A_ok']}/{STAT['A_j']} = {STAT['A_ok']/max(STAT['A_j'],1):.1%}")
    print(f"B(+gap拉入)  {STAT['B_ok']}/{STAT['B_j']} = {STAT['B_ok']/max(STAT['B_j'],1):.1%}")
    print(f"缺口触发题 {STAT['q_with_gap']}；干扰项累计 {STAT['n_dist']}；"
          f"调用 {STAT['calls']}；异常 {STAT['err_sel']+STAT['err_gap']+STAT['err_dist']}")
    for kind, fn in [("calls","calls.jsonl"),("routing","routing.jsonl"),("rounds","rounds.jsonl"),
                     ("labels","labels.jsonl"),("questions","questions.jsonl")]:
        res = schema.validate_file(RUNDIR / fn, kind)
        print(f"  {fn:16s} ok={res['ok']} n={res['n']} err={res['errors'][:1]}")

asyncio.run(main())
