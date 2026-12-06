import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
"""真实对照：同一批 ceval 选择题，渲染选项前 vs 后，抽取成功率。"""
import asyncio, json, sys, collections
sys.path.insert(0, _ROOT_S)
from core import extract, local, prompt

allq = [json.loads(l) for l in open(_R(r"data\questions.jsonl"), encoding="utf-8")]
cev = [q for q in allq if q["source"] == "ceval"][:10]
print(f"样本 {len(cev)} 道 ceval 选择题")
q0 = cev[0]
print("\n渲染效果（有无选项对比）:")
print("  无选项:", repr(prompt.render_question(q0, with_options=False)[:70]))
print("  有选项:", repr(prompt.render_question(q0)[:160]))

cli = local.LocalClient()
sem = asyncio.Semaphore(3)
CONTRACT = "\n\n第一行只写：答案：<选项字母>\n然后再写简要理由。"
PERSONA = ["你是数学家。", "你是物理学家。", "你是算法工程师。"]


def call(t):
    txt, us, _ = cli.chat([{"role": "user", "content": t}], max_tokens=400)
    return txt


async def one(t):
    async with sem:
        return await asyncio.to_thread(call, t)


async def run(label, with_options):
    ok = fail = 0
    strata = collections.Counter()
    for q in cev:
        qt = prompt.render_question(q, with_options=with_options)
        outs = await asyncio.gather(*[one(p + "\n\n题目：" + qt + CONTRACT) for p in PERSONA])
        for o in outs:
            v, s = extract.extract_choice(o, len(q["choices"]))
            strata[s] += 1
            if v is None:
                fail += 1
            else:
                ok += 1
    n = ok + fail
    print(f"\n[{label}] 抽取成功 {ok}/{n} = {ok/n:.1%}   失败 {fail}")
    print(f"  策略分布: {dict(strata)}")
    return ok / n


async def main():
    a = await run("无选项（旧）", False)
    b = await run("有选项（新）", True)
    print(f"\n抽取成功率: {a:.1%} -> {b:.1%}  (提升 {100*(b-a):+.1f}pt)")
    cli.close()

asyncio.run(main())
