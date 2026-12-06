import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
"""2x2 因子实验：选项有无 x 契约是否指明字母，度量对抽取成功率的影响。"""
import asyncio, json, sys, collections
sys.path.insert(0, _ROOT_S)
from core import extract, local, prompt

allq = [json.loads(l) for l in open(_R(r"data\questions.jsonl"), encoding="utf-8")]
cev = [q for q in allq if q["source"] == "ceval"][:10]
PERSONA = ["你是数学家。", "你是物理学家。", "你是算法工程师。"]
C_GENERIC = "\n\n第一行只写：答案：<你的答案>\n然后再写简要理由。"
C_LETTER = "\n\n第一行只写：答案：<选项字母>\n然后再写简要理由。"

cli = local.LocalClient()
sem = asyncio.Semaphore(3)


def call(t):
    txt, us, _ = cli.chat([{"role": "user", "content": t}], max_tokens=400)
    return txt


async def one(t):
    async with sem:
        return await asyncio.to_thread(call, t)


async def arm(label, opts, contract):
    ok = fail = 0
    strata = collections.Counter()
    for q in cev:
        qt = prompt.render_question(q, with_options=opts)
        outs = await asyncio.gather(*[one(p + "\n\n题目：" + qt + contract) for p in PERSONA])
        for o in outs:
            v, s = extract.extract_choice(o, len(q["choices"]))
            strata[s] += 1
            ok += (v is not None); fail += (v is None)
    n = ok + fail
    print(f"  [{label}] 成功 {ok}/{n} = {ok/n:.1%}  策略={dict(strata)}", flush=True)
    return ok / n, strata


async def main():
    print("2x2 因子实验（10 道 C-Eval × 3 人格 = 30 次调用/臂）\n")
    a, _ = await arm("A 无选项 + 泛化契约", False, C_GENERIC)
    b, _ = await arm("B 有选项 + 泛化契约", True, C_GENERIC)
    c, _ = await arm("C 无选项 + 字母契约", False, C_LETTER)
    d, _ = await arm("D 有选项 + 字母契约", True, C_LETTER)
    print("\n" + "=" * 58)
    print(f"{'':22s}{'泛化契约':>12s}{'字母契约':>12s}")
    print(f"{'无选项':22s}{a:>11.1%}{c:>12.1%}")
    print(f"{'有选项':22s}{b:>11.1%}{d:>12.1%}")
    print("=" * 58)
    print(f"\n契约主效应（无选项->有选项取平均）: {a:.1%}~{b:.1%} -> {c:.1%}~{d:.1%}")
    print(f"  契约效应 = {((c+d)/2)-((a+b)/2):+.1%}")
    print(f"  选项效应 = {((b+d)/2)-((a+c)/2):+.1%}")
    cli.close()

asyncio.run(main())
