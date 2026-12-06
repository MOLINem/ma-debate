import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
import asyncio, json, sys, pathlib
sys.path.insert(0, _ROOT_S)
from core import deepseek

PROB = """某潜水作业队使用 EAN32（32% O₂ + 68% N₂，体积分数）气瓶，水容积 12.0 L，
初始充装压力 200 bar（表压）。海水密度 1025 kg/m³，g = 9.81 m/s²，水面大气压 1.013 bar。
潜水员的水面耗气率 SAC = 21 L/min（即在水面 1 atm 条件下每分钟消耗的气体体积）。

《作业规范》两条硬性要求：
 (a) 呼吸气体的氧分压在任何时刻不得超过 1.4 atm；
 (b) 气瓶内剩余压力不得低于 50 bar（表压），低于该值即视为气量耗尽。

计划在 30 m 深度作业。假设上升与停留期间深度恒定，忽略温度变化与气瓶非线性。

请依次回答（每问一行，最后一行给出第四问的数值）：
① 按分压法配气，先充纯氧到多少 bar、再充纯氮至 200 bar，才能得到 EAN32？
② 30 m 处氧分压为多少 atm？是否满足 (a)？由 (a) 反推的最大作业深度 MOD 是多少米？
③ 30 m 处潜水员的耗气率折算成"水面等效体积流量"是多少 L/min？
④ 单瓶气按 (b) 计可用，30 m 处最多可停留多少分钟（保留 0.1 min）？
"""

AUDIT1 = PROB + """
---
下面是某同学的解答，请判断其结论是否正确；若错误，指出错在哪一步、正确值是多少。

某同学：
① EAN32 的氧分压 = 0.32×200 = 64 bar，故先充氧至 64 bar 再加氮至 200 bar。
② 30 m 处绝对压 = 1.013 + 30×0.100553 = 4.030 bar；pO₂ = 0.32×4.030 = 1.290 atm ≤ 1.4，合规。
   MOD：p_total = 1.4/0.32 = 4.375 bar → 深度 = (4.375−1.013)/0.100553 = 33.4 m。
③ 潜水员在 30 m 处每分钟需要 21 L 气体（SAC 定义）。
④ 可用自由气量 = (200−50)×12 = 1800 L·bar，折合 1800/1.013 = 1777 L；
   停留时间 = 1777 / 21 = 84.6 min。
"""

AUDIT2 = PROB + """
---
下面是某同学的解答，请判断其结论是否正确；若错误，指出错在哪一步、正确值是多少。

某同学：
① 先充氧至 64 bar，再充氮至 200 bar。
② 30 m 处表压 = 30×0.100553 = 3.017 bar；pO₂ = 0.32×3.017 = 0.965 atm，远低于 1.4，合规。
   MOD：0.32×p = 1.4 → p = 4.375 bar 表压 → 深度 = 4.375/0.100553 = 43.5 m。
③ 耗气率 = 21 × (4.030/1.013) = 83.5 L/min（水面等效）。
④ 停留时间 = 1777 / 83.5 = 21.3 min。
"""

cli = deepseek.DeepSeekClient()
async def ask(sem, prompt, tag, mt=2600):
    async with sem:
        t, us, _ = await asyncio.to_thread(
            lambda: cli.chat([{"role":"user","content":prompt}], max_tokens=mt))
        return tag, t

async def main():
    sem = asyncio.Semaphore(3)
    res = await asyncio.gather(
        ask(sem, PROB, "Q1 从零求解"),
        ask(sem, AUDIT1, "Q2 审查[SAC当深度流量→84.6min]"),
        ask(sem, AUDIT2, "Q3 审查[用表压算pO2→MOD43.5m]"))
    cli.close()
    p = pathlib.Path(_R(r"runs\dive_test.jsonl"))
    with p.open("w", encoding="utf-8") as f:
        for tag, txt in res:
            print("="*90); print(tag); print("="*90)
            print(txt[-1000:]); print()
            f.write(json.dumps({"tag": tag, "answer": txt}, ensure_ascii=False) + "\n")
    print("saved ->", p)

asyncio.run(main())
