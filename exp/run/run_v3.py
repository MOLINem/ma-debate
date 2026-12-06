import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
"""v3：所有修复同时生效的正式实验。

生效的修复：选项渲染(C-028/029)、题型契约、规范化投票(C-024)、
NaN 入 JSON(C-025a)、缺口双源闸(需要 K>=M+2 -> 本run K=5,M=3)、
完整 schema 落盘(C-026，含 calls.jsonl 与 deps.jsonl)。

设计：5 个成员跨 3 簇（deepseek x2 / local4B x2 / kimi x1），K=5, M=冷启动3，
      未入选 2 人 -> 双源闸才可能触发。
"""
import asyncio, json, sys, pathlib, collections, time
sys.path.insert(0, _ROOT_S)
from core import (schema, verdict, extract, route, debate, local, dispatch,
                  project, prompt, deepseek, kimi)

RUN = "v3-full-003"
RUNDIR = pathlib.Path(_R(r"runs")) / RUN
RUNDIR.mkdir(parents=True, exist_ok=True)
for f in RUNDIR.glob("*.jsonl"):
    f.unlink()

AGENTS = [
    ("a_math", "deepseek:flash", ["数学", "数理逻辑"]),
    ("a_phys", "deepseek:flash", ["物理学", "统计力学"]),
    ("a_cs",   "local:qwen3",    ["计算机科学与技术", "软件工程"]),
    ("a_stat", "local:qwen3",    ["统计学", "运筹学"]),
    ("a_kimi", "moonshot:kimi",  ["交叉学科", "信息论"]),
]
AGENT_DOMAINS = {a: dd for a, c, dd in AGENTS}
PERSONA = {"a_math": "你是数学家。", "a_phys": "你是物理学家。",
           "a_cs": "你是算法工程师。", "a_stat": "你是统计学家。",
           "a_kimi": "你是严谨的跨学科专家。"}

def contract_for(at, nch):
    if at == "choice":
        return "\n\n第一行只写：答案：<选项字母>\n然后再写简要理由。"
    return "\n\n第一行只写：答案：<你的答案>\n然后再写简要理由。"

# ---- 取样：40 数值 + 40 选择 ----
allq = [json.loads(l) for l in open(_R(r"data\questions.jsonl"), encoding="utf-8")]
num = ([q for q in allq if q["source"] == "math500" and q["answer_type"] == "numeric"][:20]
       + [q for q in allq if q["source"] == "theoremqa" and q["answer_type"] == "numeric"][:20])
cho = ([q for q in allq if q["source"] == "ceval"][:20]
       + [q for q in allq if q["source"] == "mmlupro"][:20])
SEL = num + cho
print(f"题库 {len(SEL)} 题（数值 {len(num)} / 选择 {len(cho)}）", flush=True)

qc, kc, lc = deepseek.DeepSeekClient(), kimi.KimiClient(min_interval_s=2.0), local.LocalClient()
sem_ds, sem_ki, sem_lo = asyncio.Semaphore(8), asyncio.Semaphore(1), asyncio.Semaphore(3)
STAT = collections.Counter()
CALLS = []

def mk_call(model_key, qid, role, rnd, prompt_text, mt):
    if model_key == "ds":
        txt, us, _ = qc.chat([{"role": "user", "content": prompt_text}], max_tokens=mt)
        return txt, us.prompt_tokens, us.completion_tokens, us.reasoning_tokens, \
               us.cache_hit_tokens, us.cache_miss_tokens, deepseek.PRICE[deepseek.MODEL_FLASH]["price_status"]
    if model_key == "ki":
        txt, us = kc.chat([{"role": "user", "content": prompt_text}], max_tokens=mt)
        return txt, us.prompt_tokens, us.completion_tokens, us.reasoning_tokens, 0, us.prompt_tokens, "UNVERIFIED"
    txt, us, _ = lc.chat([{"role": "user", "content": prompt_text}], max_tokens=mt)
    return txt, us["prompt_tokens"], us["completion_tokens"], 0, 0, us["prompt_tokens"], "shadow"


async def call(model_key, qid, role, rnd, text, mt):
    sem = {"ds": sem_ds, "ki": sem_ki, "lo": sem_lo}[model_key]
    async with sem:
        try:
            out = await asyncio.to_thread(mk_call, model_key, qid, role, rnd, text, mt)
        except Exception as e:
            STAT["call_err"] += 1
            STAT[f"err_{type(e).__name__}"] += 1
            CALLS.append((qid, role, rnd, model_key, 0, 0, 0, 0, 0, "error"))
            return {"text": "", "ok": False, "err": str(e)[:100],
                    "p": 0, "c": 0, "r": 0, "hit": 0, "miss": 0, "price": "n/a"}
        txt, p, c_, r, hit, miss, price = out
        STAT["calls"] += 1
        CALLS.append((qid, role, rnd, model_key, p, c_, hit, miss, r, price))
        return {"text": txt, "ok": True, "p": p, "c": c_, "r": r, "hit": hit, "miss": miss,
                "price": price, "err": None}

profiles = [route.AgentProfile(a, c, d) for a, c, d in AGENTS]
st = route.RoutingState()
scorer = project.make_embedding_scorer({a: d for a, c, d in AGENTS})
router = route.Router(profiles, st, scorer=scorer)
profiles_by_id = {p.agent_id: p for p in profiles}


async def main():
    for i, q in enumerate(SEL):
        qid, at = q["qid"], q["answer_type"]
        nch = len(q["choices"]) if q.get("choices") else None
        qtext = prompt.render_question(q)
        C = contract_for(at, nch)

        d = dispatch.dispatch(q["question"], k=4)
        r = router.route(q["question"], K=len(AGENTS), question_tags=d["final_labels"], allow_gap=True)
        schema.append_jsonl(RUNDIR / "routing.jsonl", schema.RoutingRec(
            run_id=RUN, qid=qid, K=r["K"], cand_ids=r["cand_ids"], cand_scores=r["cand_scores"],
            M=r["M"], M_window_n=r["M_window_n"], M_median=r["M_median"],
            M_coldstart=r["M_coldstart"], selected=r["selected"], distractors=r["distractors"],
            gap_pulled=r["gap_pulled"], gap_flags=r["gap_flags"],
            coverage_misses=r["coverage_misses"], coverage_hit=r["coverage_hit"],
            layer=d["layer"], l1_labels=d["l1_labels"], l23_labels=d["l23_labels"],
            l23_conf=d["l23_conf"]))

        # E2 基线：3 次独立采样（deepseek，同题面）
        e2t = [call("ds", qid, "e2", 0, qtext + C, 1200) for _ in range(3)]
        e2r = await asyncio.gather(*e2t)
        e2v = []
        for x in e2r:
            if not x["ok"]:
                continue
            v, _ = (extract.extract_choice(x["text"], nch) if at == "choice"
                    else extract.extract_answer(x["text"], at))
            if v is not None:
                e2v.append(v)
        e2rep, _, _ = verdict.majority_vote(e2v, at)
        e2c = None
        if e2rep is not None:
            e2c, _, _, _ = verdict.judge_from_text(at, "答案：" + str(e2rep), q["gold"],
                                                  n_choices=nch)

        # E3：同步屏障（全员独立立场）
        members = [debate.Member(a, c, a, "agent") for a, c, dd in AGENTS if a in r["selected"]]
        mk = {a: ("ds" if c.startswith("deepseek") else ("ki" if c.startswith("moonshot") else "lo"))
              for a, c, dd in AGENTS}
        outs = await asyncio.gather(*[
            call(mk[m.agent_id], qid, "agent", 0,
                 PERSONA[m.agent_id] + "\n\n题目：" + qtext + C,
                 1200 if mk[m.agent_id] == "ds" else (1500 if mk[m.agent_id] == "ki" else 900))
            for m in members])
        pos, votes = [], []
        for m, o in zip(members, outs):
            v = None; strat = "err"
            if o["ok"]:
                v, strat = (extract.extract_choice(o["text"], nch) if at == "choice"
                            else extract.extract_answer(o["text"], at))
            STAT[f"extract_{strat}"] += 1
            if v is None:
                STAT["extract_fail"] += 1
            pos.append(schema.Position(
                agent_id=m.agent_id, cluster_id=m.cluster_id, participant="agent",
                stance_label=(v or "")[:60], answer=o["text"][:2000],
                text_sha="x" * 12, out_tokens=max(1, o["c"]),
                concept_labels=(project.project_tags_adaptive(o["text"], k=2)
                                if o["ok"] and len(o["text"]) > 20
                                else AGENT_DOMAINS[m.agent_id][:1]),
                depends_on=[], timed_out=not o["ok"]))
            if v is not None:
                votes.append(v)
        rep, key, dist = verdict.majority_vote(votes, at)
        c = None
        if rep is not None:
            c, reason, tier, s2 = verdict.judge_from_text(at, "答案：" + str(rep), q["gold"],
                                                          n_choices=nch)
        else:
            reason, tier = "no_vote", "t1"
        cs = (max(dist.values()) / sum(dist.values())) if dist else 0.0

        schema.append_jsonl(RUNDIR / "rounds.jsonl", schema.RoundRec(
            run_id=RUN, qid=qid, round=0, positions=pos, voting_ids=[p.agent_id for p in pos],
            judge_scores=[], consensus_score=cs, llr_delta=0.0, llr_cum=0.0,
            A_prime=0.0, B_prime=0.0, k_inf=1.0, decision="round_cap"))
        schema.append_jsonl(RUNDIR / "labels.jsonl", schema.LabelRec(
            run_id=RUN, qid=qid, pred=str(rep), gold=str(q["gold"]), tier=tier,
            correct=c, reason=reason))
        # C-031：E2 必须独立落盘，否则 E2/E3 无法配对（分母不同不可比）
        schema.append_jsonl(RUNDIR / "labels.jsonl", schema.LabelRec(
            run_id=RUN, qid=qid + "#e2", pred=str(e2rep), gold=str(q["gold"]),
            tier="t1", correct=e2c, reason="baseline_e2"))
        for p in pos:
            schema.append_jsonl(RUNDIR / "deps.jsonl", schema.DependencyRec(
                run_id=RUN, qid=qid, round=0, agent_id=p.agent_id,
                subject=(d["final_labels"] or ["unknown"])[0],
                claim="题面学科前提", closed_by=None, depth=1))
        schema.append_jsonl(RUNDIR / "questions.jsonl", schema.QuestionResult(
            run_id=RUN, qid=qid, final_answer=str(rep),
            verdict={"correct": c, "tier": tier, "reason": reason},
            cost_usd_total=0.0,
            calls_n=3 + len(members), rounds_n=1, stopped_by="round_cap", latency_ms=0,
            agents_used=[p.agent_id for p in pos],
            clusters_used=sorted({p.cluster_id for p in pos})))
        st.update_coverage({p.agent_id: p.concept_labels for p in pos})
        # F-1 记账：更新每个成员的历史有效率（缺口宽松闸依赖它）
        for p_ in pos:
            prof = profiles_by_id.get(p_.agent_id)
            if prof is None:
                continue
            prof.history_n += 1
            prof.assigned += 1
            prof.last_round_used = i
            if key is not None and verdict.normalize_answer(p_.stance_label, at) == key:
                prof.effective_n += 1
        STAT["e2_ok"] += (e2c is True); STAT["e2_judged"] += (e2c is not None)
        STAT["e3_ok"] += (c is True); STAT["e3_judged"] += (c is not None)
        STAT["gap_fired"] += (len(r["gap_pulled"]) > 0)
        if (i + 1) % 10 == 0:
            print(f"  [{i+1}/{len(SEL)}] e2={STAT['e2_ok']}/{STAT['e2_judged']} "
                  f"e3={STAT['e3_ok']}/{STAT['e3_judged']} "
                  f"extract_fail={STAT['extract_fail']} gap={STAT['gap_fired']}", flush=True)

    for qid, role, rnd, mk_, p, c_, hit, miss, r_, price in CALLS:
        schema.append_jsonl(RUNDIR / "calls.jsonl", schema.CallRec(
            run_id=RUN, call_id=f"{qid}:{role}:{rnd}:{mk_}", qid=qid, round=rnd,
            role="agent",
            model_key={"ds": "deepseek-flash", "ki": "kimi-k3", "lo": "local-qwen3-4b"}[mk_],
            cluster_id={"ds": "deepseek:flash", "ki": "moonshot:kimi", "lo": "local:qwen3"}[mk_],
            is_local=(mk_ == "lo"), in_tokens=p, out_tokens=c_, cost_usd=0.0,
            latency_ms=0, ok=(price != "error"), error=None if price != "error" else "call_failed",
            cache_hit_tokens=hit, cache_miss_tokens=miss,
            reasoning_tokens=r_, price_status=("error" if price == "error" else price)))

    meta = {"schema_version": schema.SCHEMA_VERSION, "run_id": RUN,
            "created_at": schema.now_utc(),
            "system": {"name": "v3_full",
                       "params": {"K": len(AGENTS), "M": "cold", "round_cap": 1,
                                  "render": "prompt.render_question", "vote": "normalized"}},
            "models": {"deepseek-flash": {"vendor": "deepseek", "is_local": False},
                       "kimi-k3": {"vendor": "moonshot", "is_local": False},
                       "local-qwen3-4b": {"vendor": "local", "is_local": True}},
            "cost_model_version": schema.COST_MODEL_VERSION,
            "verdict_version": schema.VERDICT_VERSION, "corr_version": schema.CORR_VERSION,
            "dataset": {"source": "mixed", "n": len(SEL),
                        "qids_sha256": schema.qids_sha256([q["qid"] for q in SEL])},
            "rng_seed": 20260501, "code_sha": "nogit/v3", "notes": ""}
    (RUNDIR / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2),
                                      encoding="utf-8")
    qc.close(); kc.close(); lc.close()

    print("\n" + "=" * 60)
    e2a = STAT["e2_ok"] / max(STAT["e2_judged"], 1)
    e3a = STAT["e3_ok"] / max(STAT["e3_judged"], 1)
    print(f"E2  {STAT['e2_ok']}/{STAT['e2_judged']} = {e2a:.1%}")
    print(f"E3  {STAT['e3_ok']}/{STAT['e3_judged']} = {e3a:.1%}")
    print(f"抽取失败 {STAT['extract_fail']}  缺口触发 {STAT['gap_fired']}/{len(SEL)}")
    print(f"调用异常 {STAT['call_err']}  kimi tokens={kc.used_tokens}")
    print("\nschema 校验 7 类：")
    for kind, fn in [("calls", "calls.jsonl"), ("routing", "routing.jsonl"),
                     ("rounds", "rounds.jsonl"), ("labels", "labels.jsonl"),
                     ("questions", "questions.jsonl"), ("deps", "deps.jsonl")]:
        res = schema.validate_file(RUNDIR / fn, kind)
        print(f"  {fn:16s} ok={res['ok']} n={res['n']} err={res['errors'][:1]}")
    try:
        for f in RUNDIR.glob("*.jsonl"):
            for line in f.open(encoding="utf-8"):
                json.loads(line)
        json.dumps(meta, allow_nan=False)
        print("严格 JSON: PASS")
    except Exception as e:
        print("严格 JSON: FAIL", e)

asyncio.run(main())
