import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
"""协作出题 第①轮：每个学科提出一个"必须由我决定的承重环节" """
import asyncio, json, sys, pathlib
sys.path.insert(0, _ROOT_S)
from core import deepseek

BRIEF = """我们要共同设计**一道尽可能难的跨学科题**（单一数值答案）。设计原则（已由讨论确定）：

1. 最终答案必须是单一数值，且**对每个承重中间量的误差敏感**：答错任何一环就整题错。
2. 错误路径与正确解的差异 ≥ 报告精度 3 倍；但正确解不得卡在两个可能报告值的中点。
3. **承重学科上限 4 个**，其余只做背景/读题载体。
4. 信息论类环节的正确用法是**输出对别的环节的约束（不等式）**，不能是并列加数。
5. 读题承重点应做成**"定义冲突"**（两个看似都对的表述，其一与后文不自洽），不要靠藏隐含条件。
6. 必须排除**成对补偿**：不允许"A 错 +5%、B 错 −5%"互相抵消。

你的任务：**只提出你这个学科能贡献的那一个承重环节**，要求：
- 给出具体的量、数值范围、以及它如何约束下游；
- 说明"去掉它答案会变成什么"（即证明它承重）；
- 直接指出该环节**最容易出的错**是什么（这将是错误路径之一）；
- 若有更狠的版本（让它和其他学科耦合更紧），一并给出。
不要复述整个题目，不要写完整解答，只给这一环。控制在 300 字内。"""

PERSONAS = [
 ("信息论", "你是信息论与编码方向研究者。"),
 ("化学", "你是物理化学/分析化学家。"),
 ("物理", "你是流体力学与热传导方向实验物理学家。"),
 ("生理学", "你是人体生理学与生物制品稳定性研究者。"),
 ("统计学", "你是数理统计学家（估计与假设检验）。"),
 ("运筹优化", "你是运筹学与约束优化专家。"),
 ("经济学", "你是应用经济学与风险定价专家。"),
 ("法规标准", "你是标准化与合规判定专家。"),
 ("语义学", "你是现代汉语语义学与逻辑学教师。"),
 ("数值分析", "你是数值分析与误差传播专家。"),
]

cli = deepseek.DeepSeekClient()
async def ask(sem, name, persona):
    async with sem:
        try:
            t, us, _ = await asyncio.to_thread(
                lambda: cli.chat([{"role":"user","content":persona+"\n\n"+BRIEF}], max_tokens=700))
            return name, t
        except Exception as e:
            return name, f"ERR {type(e).__name__}: {e}"

async def main():
    sem = asyncio.Semaphore(5)
    res = await asyncio.gather(*[ask(sem, n, p) for n, p in PERSONAS])
    cli.close()
    p = pathlib.Path(_R(r"runs\codesign_r1.jsonl"))
    with p.open("w", encoding="utf-8") as f:
        for name, txt in res:
            f.write(json.dumps({"persona": name, "text": txt}, ensure_ascii=False) + "\n")
    print(f"saved round1 -> {p}  ({len(res)} personas)")
    for name, txt in res:
        print(f"  {name:10s} {len(txt):5d} chars")

asyncio.run(main())
