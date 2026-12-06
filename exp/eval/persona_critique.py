import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
"""10 个学科人格对同一道题给批评，测多样性（复用本项目 ρ/φ 的度量方式）"""
import asyncio, json, sys, pathlib
sys.path.insert(0, _ROOT_S)
from core import deepseek

PROB = """【待评审的题目】
某医药冷链仓库有 3 个温度传感器 A、B、C，每 10 分钟各上报一个整数温度（°C）。
数据经有噪声信道传回：每个上报值以概率 p=0.1 被翻转为相邻整数（±1，等概率），以 0.9 保持正确，翻转独立。
现有 12 个时刻的三路读数：
t: (A,B,C) = 1:(5,5,6) 2:(3,4,3) 3:(9,8,9) 4:(6,6,6) 5:(1,2,2) 6:(7,7,8)
             7:(4,5,4) 8:(10,9,9) 9:(2,2,3) 10:(6,7,6) 11:(0,1,1) 12:(8,8,7)
规范：真实温度 T 合格 ⇔ 2 ≤ T ≤ 8（整数）。
译码规则（题面写死）：① 三路先做多数表决得 m_t；② 对 m_t 做最大似然译码，
   题面称"因翻转模型对称，等价于取使三路读数与 T 的绝对差之和最小的整数"；
   ③ 统计译码后 T_t 不在 [2,8] 的时刻数。
参考答案：3 个（t=3, 8, 11）。"""

TASK = """
请从**你所属的学科视角**评审这道题。要求：
- 列出**至少 3 处**你认为的缺陷，必须具体（指出哪一句/哪一步/哪个数）。
- 优先找与你学科直接相关的缺陷；若你的学科与本题无关，请明确说"本题未使用我学科的承重环节"。
- 不要复述题目，不要给修改后的完整题目，只给缺陷清单。
格式：每条一行，"缺陷N：<一句话>｜<依据>"
"""

PERSONAS = [
 ("化学家", "你是有机/分析化学家，关注计量关系、检出限、浓度与摩尔换算是否自洽。"),
 ("物理学家", "你是实验物理学家，关注量纲、单位制、测量模型、信噪与温度标定。"),
 ("数学家", "你是概率论方向数学家，关注似然函数、等价变换是否真的等价、边界条件。"),
 ("信息论专家", "你是信息论方向研究者，关注信源/信道模型、译码准则、熵与容量的实际作用。"),
 ("生理学家", "你是生理学/医学研究者，关注 2–8°C 的生理意义、温度对生物制品的影响是否被正确使用。"),
 ("可靠性工程师", "你是可靠性工程师，关注传感器失效模式、独立性假设、冗余设计的有效性。"),
 ("标准化/法规专家", "你是标准化与法规专家，关注判据的可执行性、限值定义、放行规则的合规性。"),
 ("语言学教师", "你是现代汉语/语义学教师，关注题面表述的歧义、定义冲突、隐含前提是否被明确。"),
 ("经济学家", "你是应用经济学家，关注成本、风险与判据之间的经济含义是否被正确处理。"),
 ("统计学家", "你是统计学家，关注估计量、最大似然与最小绝对偏差的区别、样本量与置信。"),
]

cli = deepseek.DeepSeekClient()
async def ask(sem, name, persona):
    prompt = persona + "\n\n" + PROB + "\n" + TASK
    async with sem:
        try:
            t, us, _ = await asyncio.to_thread(
                lambda: cli.chat([{"role":"user","content":prompt}], max_tokens=800))
            return name, t
        except Exception as e:
            return name, f"ERR {type(e).__name__}"

async def main():
    sem = asyncio.Semaphore(5)
    res = await asyncio.gather(*[ask(sem, n, p) for n, p in PERSONAS])
    cli.close()
    p = pathlib.Path(_R(r"runs\persona_critique.jsonl"))
    with p.open("w", encoding="utf-8") as f:
        for name, txt in res:
            f.write(json.dumps({"persona": name, "text": txt}, ensure_ascii=False) + "\n")
    print(f"saved {len(res)} critiques -> {p}")
    for name, txt in res:
        print(f"  {name:16s} {len(txt)} chars")

asyncio.run(main())
