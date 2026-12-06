import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
import asyncio, json, sys, pathlib
sys.path.insert(0, _ROOT_S)
from core import deepseek

DESIGN = """【待攻的合成题稿】
某疫苗冷链运输 14 天，要求活性保留 ≥ 90%。
已知：该制品降解服从一级动力学，8 ℃ 时速率常数 k8 = 4.576e-3 /天，活化能 Ea = 85 kJ/mol，
R = 8.314 J/(mol·K)。要求暴露满足 ∫k(T)dt ≤ -ln(0.90)。
《冷链监测规范》给了两句表述：
  (i) "温度记录仪的量程为 0–20 ℃，记录精度不低于 ±0.5 ℃"；
  (ii) "超限判定以记录仪读数为准"；
  但同页脚注写："当读数与真实温度不符时，以真实温度为准。"
监测方案：温度状态被量化为等概的 M 个档位（档位步长 0.5 ℃，只统计合格区间 [2 ℃, 上限]），
每档状态经二元对称信道（BSC）上报，误码率 p = 0.15（由物理层信噪比决定），需要可靠区分 M 个状态。
运输期共上报 56 次。每次信道使用成本 0.15 元。
问：总通信成本是多少元（精确到 0.01 元）？
本稿参考答案：92.40 元（推法：由 Arrhenius 反解 14 天内临界恒温 T* = 11.90 ℃；
按脚注须用真实温度判定，故上限取 11.90 − 0.5 = 11.40 ℃；M = ⌈(11.40−2)/0.5⌉ = 19；
C = 1 − H_b(0.15) = 0.39016 bit/次；n = ⌈log2(19)/C⌉ = ⌈10.886⌉ = 11；成本 = 56×11×0.15 = 92.40 元）"""

TASK = """
请攻击上面这份设计稿。要求：
- 列出**至少 3 处**你认为的缺陷，必须具体（指出哪一句/哪一步/哪个数/哪个假设）。
- 优先找与你学科相关的；若无关也请说明。
- 特别检查：(a) 有无绕过某学科的捷径；(b) 参考答案算术是否有误；(c) 有无未声明假设会让严谨解答者得到别的数值；(d) 哪些环节其实是装饰性的。
格式：每条一行，"缺陷N：<一句话>｜<依据/正确值>"
"""

PERSONAS = [
 ("信息论", "你是信息论与编码方向研究者。"),
 ("化学", "你是物理化学/分析化学家。"),
 ("物理", "你是流体力学与热传导方向实验物理学家。"),
 ("生理学", "你是人体生理学与生物制品稳定性研究者。"),
 ("统计学", "你是数理统计学家（估计与检验）。"),
 ("运筹优化", "你是运筹学与整数优化专家。"),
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
                lambda: cli.chat([{"role":"user","content":persona+"\n\n"+DESIGN+"\n"+TASK}], max_tokens=750))
            return name, t
        except Exception as e:
            return name, f"ERR {type(e).__name__}"

async def main():
    sem = asyncio.Semaphore(5)
    res = await asyncio.gather(*[ask(sem, n, p) for n, p in PERSONAS])
    cli.close()
    p = pathlib.Path(_R(r"runs\codesign_r3_attack.jsonl"))
    with p.open("w", encoding="utf-8") as f:
        for name, txt in res:
            f.write(json.dumps({"persona": name, "text": txt}, ensure_ascii=False) + "\n")
    print(f"saved -> {p}")
asyncio.run(main())
