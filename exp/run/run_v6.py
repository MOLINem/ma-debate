import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
"""v6：R=2 真实辩论 + SPRT 真执行 + 干扰项/缺口真调用（一次补三个缺口）。
   回合1：全体（selected + distractors + gap_pulled）独立作答（同步屏障）
   回合2：selected+gap 看到他人的答案与理由后更新立场
   终止：每回合后算 vote_share，跑 SPRT（经验似然比，边界按 ICC=0.336 膨胀）
"""
import asyncio, json, sys, pathlib, collections, random
sys.path.insert(0, _ROOT_S)
from core import (schema, verdict, extract, route, local, dispatch, project, prompt,
                  deepseek, kimi, stop, corr)

RUN = "v6-r2"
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
CMAP = {a: c for a, c, _ in AGENTS}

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
random.seed(20260504); random.shuffle(num); random.shuffle(cho)
SEL = num[:30] + cho[:30]; random.shuffle(SEL)
print(f"v6 题库 {len(SEL)}（数值 30 / 选择 30），排除 {len(used)} 题", flush=True)

qc, lc, kc = deepseek.DeepSeekClient(), local.LocalClient(), kimi.KimiClient()
sem = {"ds": asyncio.Semaphore(8), "lo": asyncio.Semaphore(3), "km": asyncio.Semaphore(2)}
STAT = collections.Counter(); CALLS = []

def _do(mk_, text, mt):
    if mk_ == "ds":
        t, us, _ = qc.chat([{"role": "user", "content": text}], max_tokens=mt)
        return t, us.prompt_tokens, us.completion_tokens, us.cache_hit_tokens, us.cache_miss_tokens
    if mk_ == "km":
        t, us, _ = kc.chat([{"role": "user", "content": text}], max_tokens=mt)
        return t, us["prompt_tokens"], us["completion_tokens"], 0, us["prompt_tokens"]
    t, us, _ = lc.chat([{"role": "user", "content": text}], max_tokens=mt)
    return t, us["prompt_tokens"], us["completion_tokens"], 0, us["prompt_tokens"]

async def call(mk_, qid, rnd, role, text, mt):
    async with sem[mk_]:
        try:
            out = await asyncio.to_thread(_do, mk_, text, mt)
        except Exception:
            STAT["err"] += 1
            return {"ok": False, "text": "", "c": 0}
        t, p, c_, hit, miss = out
        STAT["calls"] += 1
        CALLS.append((qid, rnd, role, mk_, p, c_, hit, miss))
        return {"ok": True, "text": t, "c": c_}

profiles = [route.AgentProfile(a, c, d) for a, c, d in AGENTS]
st = route.RoutingState()
router = route.Router(profiles, st, scorer=project.make_embedding_scorer({a: d for a, c, d in AGENTS}))

def fit_lr_from_existing():
    """从已有真实 run 的 (consensus_score, correct) 拟合 Beta 似然比。"""
    base = pathlib.Path(_R(r"runs"))
    sc, lb = [], []
    for run in ("v3-full-003", "v4-250", "v4b-50"):
        R = base / run
        if not (R / "rounds.jsonl").exists():
            continue
        rounds = {}
        for l in (R / "rounds.jsonl").open(encoding="utf-8"):
            j = json.loads(l); rounds[j["qid"]] = j
        labs = {}
        for l in (R / "labels.jsonl").open(encoding="utf-8"):
            j = json.loads(l)
            if not j["qid"].endswith("#e2") and not j["qid"].endswith("#R1") and not j["qid"].endswith("#R2"):
                labs[j["qid"]] = j
        for qid, rd in rounds.items():
            lab = labs.get(qid)
            if not lab or lab["correct"] is None:
                continue
            sc.append(float(rd["consensus_score"])); lb.append(int(lab["correct"]))
    return stop.fit_beta_lr(sc, lb, min_n=100), len(sc)

LR, NPTS = fit_lr_from_existing()
print(f"似然比拟合：n={NPTS} fitted={LR.fitted} "
      f"useful Beta({getattr(LR,'a1',0):.2f},{getattr(LR,'b1',0):.2f}) "
      f"notuseful Beta({getattr(LR,'a0',0):.2f},{getattr(LR,'b0',0):.2f})", flush=True)
ICC = 0.336
bd = corr.inflate_boundaries(0.05, 0.10, 3, ICC)
A, B, KINF = bd["A_prime"], bd["B_prime"], bd["k_inf"]
print(f"SPRT: A'={A:.3f} B'={B:.3f} k_inf={KINF:.3f} (ICC={ICC})", flush=True)

def parse(o, at, nch):
    if not o["ok"]: return None
    v, _ = (extract.extract_choice(o["text"], nch) if at == "choice"
            else extract.extract_answer(o["text"], at))
    return v

def js(at, rep, gold, nch):
    if rep is None: return None
    c, _, _, _ = verdict.judge_from_text(at, "答案：" + str(rep), gold, n_choices=nch)
    return c

async def main():
    for i, q in enumerate(SEL):
        qid, at = q["qid"], q["answer_type"]
        nch = len(q["choices"]) if q.get("choices") else None
        qtext = prompt.render_question(q); C = contract(at)
        d = dispatch.dispatch(q["question"], k=5)
        r = router.route(q["question"], K=5, question_tags=d["final_labels"], allow_gap=True)
        sel = list(r["selected"])
        dist = [m for m in r["distractors"]]
        gap = [m for m in r["gap_pulled"] if m not in sel]
        voters = sel + gap
        allm = sel + [m for m in dist + gap if m not in sel]
        if gap: STAT["q_gap"] += 1
        STAT["n_dist"] += len(dist)

        # ---- 回合 1：同步屏障，全体独立作答 ----
        o1 = await asyncio.gather(*[call(MK[m], qid, 0, "sel" if m in sel else ("gap" if m in gap else "dist"),
                                        PERSONA[m] + "\n\n题目：" + qtext + C,
                                        1000 if MK[m] != "lo" else 800) for m in allm])
        V1, T1 = {}, {}
        for m, o in zip(allm, o1):
            V1[m] = parse(o, at, nch); T1[m] = o["text"]
        v1 = [V1[m] for m in voters if V1[m]]
        rep1, _, dist1 = verdict.majority_vote(v1, at)
        cs1 = (max(dist1.values()) / sum(dist1.values())) if dist1 else 0.0
        llr1 = LR.llr(cs1)
        dec1 = "accept" if llr1 >= A else ("reject" if llr1 <= B else "continue")

        # ---- 回合 2：看到他人答案与理由后更新 ----
        peers = "\n".join(f"- {m}：答案 {V1[m]}。理由：{(T1[m] or '')[:160]}"
                          for m in allm if V1.get(m))
        msg2 = (PERSONA[None] if False else "") + (
            "题目：" + qtext + "\n\n其他成员的回答：\n" + peers +
            "\n\n请判断你是否修正自己的答案。" + C)
        o2 = await asyncio.gather(*[call(MK[m], qid, 1, "sel" if m in sel else "gap",
                                         PERSONA[m] + "\n\n" + msg2,
                                         1000 if MK[m] != "lo" else 800) for m in voters])
        V2, T2 = {}, {}
        for m, o in zip(voters, o2):
            V2[m] = parse(o, at, nch); T2[m] = o["text"]
        v2 = [V2[m] for m in voters if V2[m]]
        rep2, _, dist2 = verdict.majority_vote(v2, at)
        cs2 = (max(dist2.values()) / sum(dist2.values())) if dist2 else 0.0
        llr2 = llr1 + LR.llr(cs2)
        dec2 = "accept" if llr2 >= A else ("reject" if llr2 <= B else "round_cap")

        c1 = js(at, rep1, q["gold"], nch); c2 = js(at, rep2, q["gold"], nch)
        STOP_MAP = {"accept": "sprt_accept", "reject": "sprt_reject",
                    "continue": "round_cap", "round_cap": "round_cap"}
        changed = sum(1 for m in voters if V1.get(m) and V2.get(m) and V1[m] != V2[m])
        STAT["changed"] += changed; STAT["voters"] += len(voters)
        STAT["R1_ok"] += (c1 is True); STAT["R1_j"] += (c1 is not None)
        STAT["R2_ok"] += (c2 is True); STAT["R2_j"] += (c2 is not None)

        # 日志
        schema.append_jsonl(RUNDIR / "routing.jsonl", schema.RoutingRec(
            run_id=RUN, qid=qid, K=r["K"], cand_ids=r["cand_ids"], cand_scores=r["cand_scores"],
            M=r["M"], M_window_n=r["M_window_n"], M_median=r["M_median"],
            M_coldstart=r["M_coldstart"], selected=sel, distractors=dist, gap_pulled=gap,
            gap_flags=r["gap_flags"], coverage_misses=r["coverage_misses"],
            coverage_hit=r["coverage_hit"], layer=d["layer"], l1_labels=d["l1_labels"],
            l23_labels=d["l23_labels"], l23_conf=d["l23_conf"]))
        for rnd, (VV, TT, cs, llr, dec) in enumerate([
                (V1, T1, cs1, llr1, dec1), (V2, T2, cs2, llr2, dec2)]):
            POS = [schema.Position(agent_id=m, cluster_id=CMAP[m], participant="agent",
                                   stance_label=(VV.get(m) or "")[:60],
                                   answer=(TT.get(m) or "")[:2000], text_sha="x" * 12,
                                   out_tokens=1,
                                   concept_labels=project.project_tags_adaptive(TT.get(m) or "", k=2),
                                   depends_on=[], timed_out=not bool(TT.get(m)))
                   for m in (allm if rnd == 0 else voters)]
            schema.append_jsonl(RUNDIR / "rounds.jsonl", schema.RoundRec(
                run_id=RUN, qid=qid, round=rnd, positions=POS, voting_ids=voters,
                judge_scores=[cs], consensus_score=cs, llr_delta=LR.llr(cs),
                llr_cum=llr, A_prime=A, B_prime=B, k_inf=KINF, decision=dec))
        for tag, rep, c in (("R1", rep1, c1), ("R2", rep2, c2)):
            schema.append_jsonl(RUNDIR / "labels.jsonl", schema.LabelRec(
                run_id=RUN, qid=f"{qid}#{tag}", pred=str(rep), gold=str(q["gold"]),
                tier="t1", correct=c, reason=f"arm_{tag}"))
        schema.append_jsonl(RUNDIR / "questions.jsonl", schema.QuestionResult(
            run_id=RUN, qid=qid, final_answer=str(rep2), verdict={"correct": c2},
            cost_usd_total=0.0, calls_n=len(allm) + len(voters), rounds_n=2,
            stopped_by=STOP_MAP[dec2], latency_ms=0, agents_used=allm,
            clusters_used=sorted({CMAP[m] for m in allm})))
        st.update_coverage({m: project.project_tags_adaptive(T2.get(m, ""), k=2) for m in voters})
        if (i + 1) % 10 == 0:
            print(f"  [{i+1}/{len(SEL)}] R1={STAT['R1_ok']}/{STAT['R1_j']} "
                  f"R2={STAT['R2_ok']}/{STAT['R2_j']} 改判={STAT['changed']}/{STAT['voters']} "
                  f"gap题={STAT['q_gap']} err={STAT['err']}", flush=True)

    for qid, rnd, role, mk_, p, c_, hit, miss in CALLS:
        schema.append_jsonl(RUNDIR / "calls.jsonl", schema.CallRec(
            run_id=RUN, call_id=f"{qid}:r{rnd}:{role}:{mk_}", qid=qid, round=rnd, role="agent",
            model_key={"ds": "deepseek-flash", "lo": "local-qwen3-4b", "km": "kimi-k3"}[mk_],
            cluster_id=CMAP.get({v: k for k, v in MK.items()}[mk_], "local:qwen3"),
            is_local=(mk_ == "lo"), in_tokens=p, out_tokens=c_, cost_usd=0.0, latency_ms=0,
            ok=True, cache_hit_tokens=hit, cache_miss_tokens=miss, reasoning_tokens=0,
            price_status="UNVERIFIED"))
    (RUNDIR / "meta.json").write_text(json.dumps({
        "schema_version": schema.SCHEMA_VERSION, "run_id": RUN, "created_at": schema.now_utc(),
        "system": {"name": "v6_r2_real", "params": {"K": 5, "M": "cold", "R_max": 2,
                   "execute_distractors": True, "sprt": True, "icc": ICC}},
        "models": {"deepseek-flash": {"vendor": "deepseek"},
                   "local-qwen3-4b": {"vendor": "local"}, "kimi-k3": {"vendor": "moonshot"}},
        "cost_model_version": schema.COST_MODEL_VERSION, "verdict_version": schema.VERDICT_VERSION,
        "corr_version": schema.CORR_VERSION,
        "dataset": {"source": "mixed", "n": len(SEL),
                    "qids_sha256": schema.qids_sha256([q["qid"] for q in SEL])},
        "rng_seed": 20260504, "code_sha": "nogit/v6", "notes": "first true R=2 debate"},
        ensure_ascii=False, indent=2), encoding="utf-8")
    qc.close(); lc.close(); kc.close()
    print(f"\nR1 {STAT['R1_ok']}/{STAT['R1_j']} = {STAT['R1_ok']/max(STAT['R1_j'],1):.1%}")
    print(f"R2 {STAT['R2_ok']}/{STAT['R2_j']} = {STAT['R2_ok']/max(STAT['R2_j'],1):.1%}")
    print(f"立场改变 {STAT['changed']}/{STAT['voters']} = {STAT['changed']/max(STAT['voters'],1):.1%}")
    print(f"缺口触发题 {STAT['q_gap']}；干扰项累计 {STAT['n_dist']}；调用 {STAT['calls']}；异常 {STAT['err']}")
    for kind, fn in [("calls","calls.jsonl"),("routing","routing.jsonl"),("rounds","rounds.jsonl"),
                     ("labels","labels.jsonl"),("questions","questions.jsonl")]:
        res = schema.validate_file(RUNDIR / fn, kind)
        print(f"  {fn:16s} ok={res['ok']} n={res['n']} err={res['errors'][:1]}")

asyncio.run(main())
