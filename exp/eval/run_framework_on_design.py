import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
"""把定稿题喂给 v7 框架：分发 -> 选池 -> 两轮 -> 投票 -> 判分"""
import asyncio, json, sys, pathlib, collections
sys.path.insert(0, _ROOT_S)
from core import (verdict, extract, local, dispatch, project, prompt, deepseek, pool)
from core.gaphead import GapHead

Q = pathlib.Path(_R(r"data\design_final_q.md")).read_text(encoding="utf-8")
GOLD = "17"
RUN = pathlib.Path(_R(r"runs\framework_on_design")); RUN.mkdir(parents=True, exist_ok=True)

MK = {"deepseek:flash": "ds", "local:qwen3": "lo", "moonshot:kimi": "km"}
CONTRACT = "\n\n第一行只写：答案：<你的答案>\n第二行只写：依赖：<所需学科，顿号分隔；无则写 无>\n然后用三句话内给关键中间量。"

print("="*90); print("题目长度 %d 字符" % len(Q)); print("="*90)

d = dispatch.dispatch(Q, k=5)
print("\n【三层分发】")
print("  layer =", d.get("layer"))
for k in ("l1_labels", "l23_labels", "final_labels"):
    print(f"  {k:14s} = {d.get(k)}")

P = pool.DisciplinePool()
qv = project.embed([Q])[0]
M = 3; K = 30
pick = P.pick(qv, M=M, K=K, diffused={}, n_dist=1)
sel, dist, cand = pick["selected"], pick["distractors"], pick["cand"]
print(f"\n【学科池】K={K} 选中 M={len(sel)}")
print("  入选:", sel)
print("  干扰项:", dist)
print("  候选 top8:", cand[:8])
print("  分数:", {k: round(v,3) for k,v in list(pick["cand_scores"].items())[:6]})

gh = GapHead.get()
gd, gs = gh.predict(Q, top=3)
print("\n【缺口头】", gd, {k: round(v,3) for k,v in list(gs.items())[:4]})

qc = deepseek.DeepSeekClient(); lc = local.LocalClient()
sem = {"ds": asyncio.Semaphore(8), "lo": asyncio.Semaphore(3), "km": asyncio.Semaphore(2)}

def _do(mk, text, mt):
    if mk == "ds":
        t, us, _ = qc.chat([{"role":"user","content":text}], max_tokens=mt)
        return t
    t, us, _ = lc.chat([{"role":"user","content":text}], max_tokens=mt)
    return t

async def call(mk, text, mt=1200):
    async with sem[mk]:
        try:
            return await asyncio.to_thread(_do, mk, text, mt)
        except Exception as e:
            return ""

def persona(lab): return f"你是{lab}领域的专家。\n\n"

async def main():
    party = sel + dist
    print("\n【回合 1】各学科独立作答")
    outs = await asyncio.gather(*[call(MK[P.cluster[m]], persona(m)+"题目：\n"+Q+CONTRACT,
                                       1200 if MK[P.cluster[m]]=="ds" else 900) for m in party])
    V1 = {}
    for m, o in zip(party, outs):
        v, _ = extract.extract_answer(o, "numeric")
        V1[m] = v
        print(f"  {m[:16]:16s} -> {str(v)[:40]!r}")
        print(f"       {o[:160].replace(chr(10),' ')}")
    votes = [V1[m] for m in sel if V1[m]]
    rep1, _, dist1 = verdict.majority_vote(votes, "numeric")
    c1, _, _, _ = verdict.judge_from_text("numeric", "答案："+str(rep1), GOLD)
    print(f"  => R1 表决 {rep1}  (gold {GOLD})  correct={c1}")

    print("\n【回合 2】看他人结论后修正")
    peers = "\n".join(f"- {m}: {V1[m]}" for m in party if V1[m])
    outs2 = await asyncio.gather(*[call(MK[P.cluster[m]],
        persona(m)+"题目：\n"+Q+"\n\n其他成员答案：\n"+peers+"\n\n请判断是否修正。"+CONTRACT,
        1200 if MK[P.cluster[m]]=="ds" else 900) for m in sel])
    V2 = {}
    for m, o in zip(sel, outs2):
        v, _ = extract.extract_answer(o, "numeric")
        V2[m] = v
        print(f"  {m[:16]:16s} -> {str(v)[:40]!r}  {'(改判)' if V2[m]!=V1[m] else ''}")
    v2 = [V2[m] for m in sel if V2[m]] or votes
    rep2, _, _ = verdict.majority_vote(v2, "numeric")
    c2, _, _, _ = verdict.judge_from_text("numeric", "答案："+str(rep2), GOLD)
    print(f"  => R2 表决 {rep2}  correct={c2}")

    print("\n" + "="*90)
    print(f"框架输出: R1={rep1} (correct={c1})   R2={rep2} (correct={c2})   标准答案={GOLD}")
    print("="*90)
    json.dump({"q_len": len(Q), "layer": d.get("layer"), "final_labels": d.get("final_labels"),
               "selected": sel, "distractors": dist, "gaphead": gd,
               "V1": V1, "V2": V2, "R1": rep1, "R2": rep2, "gold": GOLD,
               "c1": c1, "c2": c2},
              open(RUN/"result.json","w",encoding="utf-8"), ensure_ascii=False, indent=1)
    qc.close(); lc.close()

asyncio.run(main())
