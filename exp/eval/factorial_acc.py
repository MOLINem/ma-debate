import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
"""2x2 的准确率维度：抽取成功 ≠ 答对。没看到选项却吐字母 = 瞎猜。"""
import asyncio, json, sys, collections
sys.path.insert(0, _ROOT_S)
from core import extract, local, prompt, verdict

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
    ext_ok = corr_ok = judged = 0
    for q in cev:
        qt = prompt.render_question(q, with_options=opts)
        outs = await asyncio.gather(*[one(p + "\n\n题目：" + qt + contract) for p in PERSONA])
        for o in outs:
            v, s = extract.extract_choice(o, len(q["choices"]))
            ext_ok += (v is not None)
            if v is None:
                continue
            c, _, _, _ = verdict.judge_from_text("choice", "答案：" + v, q["gold"],
                                                 n_choices=len(q["choices"]))
            if c is None:
                continue
            judged += 1
            corr_ok += (c is True)
    n = len(cev) * len(PERSONA)
    print(f"  [{label}] 抽取 {ext_ok}/{n}={ext_ok/n:.0%}  "
          f"可判定 {judged}/{n}  准确率(全体) {corr_ok/n:.1%}  "
          f"准确率(可判定) {corr_ok/max(judged,1):.1%}", flush=True)
    return ext_ok / n, judged / n, corr_ok / n


async def main():
    print("2x2 + 准确率（10 道 C-Eval × 3 人格 = 30 次调用/臂）\n")
    A = await arm("A 无选项+泛化契约", False, C_GENERIC)
    B = await arm("B 有选项+泛化契约", True, C_GENERIC)
    C = await arm("C 无选项+字母契约", False, C_LETTER)
    D = await arm("D 有选项+字母契约", True, C_LETTER)
    print("\n" + "=" * 74)
    print(f"{'':22s}{'抽取率':>10s}{'可判定率':>10s}{'准确率(全体)':>14s}")
    for nm, r in (("A 无选项+泛化", A), ("B 有选项+泛化", B),
                  ("C 无选项+字母", C), ("D 有选项+字母", D)):
        print(f"{nm:22s}{r[0]:>10.1%}{r[1]:>10.1%}{r[2]:>14.1%}")
    print("=" * 74)
    print(f"\n关键对比：C 抽取率 {C[0]:.0%} 但准确率仅 {C[2]:.1%}")
    print(f"          D 抽取率 {D[0]:.0%} 且准确率 {D[2]:.1%}")
    print("=> 只看抽取率会把 C 误判为'已修好'，实际是让模型瞎猜字母。")
    cli.close()

asyncio.run(main())
