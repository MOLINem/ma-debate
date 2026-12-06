import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
"""在 v7 的同一批题上跑 E2 基线（deepseek N=3），用于等成本对照。"""
import asyncio, json, sys, pathlib, collections
sys.path.insert(0, _ROOT_S)
from core import schema, verdict, extract, prompt, deepseek

import os
RUN = os.environ.get("MA_E2_RUN", "v7-e2")
NE2 = int(os.environ.get("MA_E2_N", "3"))
RUNDIR = pathlib.Path(_R(r"runs")) / RUN
RUNDIR.mkdir(parents=True, exist_ok=True)
for f in RUNDIR.glob("*.jsonl"):
    f.unlink()

qids = [json.loads(l)["qid"] for l in
        open(_R(r"runs\v7-mfix\questions.jsonl"), encoding="utf-8")]
qmap = {}
for line in open(_R(r"data\questions.jsonl"), encoding="utf-8"):
    q = json.loads(line); qmap[q["qid"]] = q
qs = [qmap[q] for q in qids if q in qmap]
print(f"基线题数 {len(qs)}，N={NE2}", flush=True)

def contract(at):
    return ("\n\n第一行只写：答案：<选项字母>\n然后再写简要理由。" if at == "choice"
            else "\n\n第一行只写：答案：<你的答案>\n然后再写简要理由。")

cli = deepseek.DeepSeekClient()
sem = asyncio.Semaphore(8)
STAT = collections.Counter(); CALLS = []

def _do(text, mt):
    t, us, _ = cli.chat([{"role": "user", "content": text}], max_tokens=mt)
    return t, us.prompt_tokens, us.completion_tokens, us.cache_hit_tokens, us.cache_miss_tokens

async def call(qid, text, mt):
    async with sem:
        try:
            out = await asyncio.to_thread(_do, text, mt)
        except Exception:
            STAT["err"] += 1
            return {"ok": False, "text": ""}
        t, p, c_, hit, miss = out
        STAT["calls"] += 1
        CALLS.append((qid, p, c_, hit, miss))
        return {"ok": True, "text": t}

async def main():
    for i, q in enumerate(qs):
        qid, at = q["qid"], q["answer_type"]
        nch = len(q["choices"]) if q.get("choices") else None
        txt = prompt.render_question(q) + contract(at)
        outs = await asyncio.gather(*[call(qid, txt, 1200) for _ in range(NE2)])
        vals = []
        for o in outs:
            if not o["ok"]: continue
            v, _ = (extract.extract_choice(o["text"], nch) if at == "choice"
                    else extract.extract_answer(o["text"], at))
            if v is not None: vals.append(v)
        rep, _, _ = verdict.majority_vote(vals, at)
        c = None
        if rep is not None:
            c, reason, tier, _ = verdict.judge_from_text(at, "答案：" + str(rep), q["gold"],
                                                        n_choices=nch)
        else:
            reason, tier = "no_vote", "t1"
        schema.append_jsonl(RUNDIR / "labels.jsonl", schema.LabelRec(
            run_id=RUN, qid=qid, pred=str(rep), gold=str(q["gold"]), tier=tier,
            correct=c, reason=reason))
        STAT["ok"] += (c is True); STAT["j"] += (c is not None)
        if (i + 1) % 10 == 0:
            print(f"  [{i+1}/{len(qs)}] {STAT['ok']}/{STAT['j']}", flush=True)
    for qid, p, c_, hit, miss in CALLS:
        schema.append_jsonl(RUNDIR / "calls.jsonl", schema.CallRec(
            run_id=RUN, call_id=f"{qid}:e2:ds", qid=qid, round=0, role="judge",
            model_key="deepseek-flash", cluster_id="deepseek:flash", is_local=False,
            in_tokens=p, out_tokens=c_, cost_usd=0.0, latency_ms=0, ok=True,
            cache_hit_tokens=hit, cache_miss_tokens=miss, reasoning_tokens=0,
            price_status="UNVERIFIED"))
    cli.close()
    print(f"\nE2 {STAT['ok']}/{STAT['j']} = {STAT['ok']/max(STAT['j'],1):.1%}")
    for kind, fn in [("calls","calls.jsonl"),("labels","labels.jsonl")]:
        res = schema.validate_file(RUNDIR / fn, kind)
        print(f"  {fn:14s} ok={res['ok']} n={res['n']}")

asyncio.run(main())
