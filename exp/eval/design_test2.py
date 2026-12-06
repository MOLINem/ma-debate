import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
"""决定性测试：如果强制「独立重算中间量」，能否捕获之前漏掉的限量错误？"""
import asyncio, json, sys, pathlib
sys.path.insert(0, _ROOT_S)
from core import deepseek

BASE = """一道题的部分条件如下（25.0 ℃、1 atm，气缸横截面积 A=20.0 cm²，初始气体 2.00 L 空气）：
向缸内投入 2.00 g 碳酸钙粉末，并注入 30.0 mL 1.00 mol/L 的稀盐酸，反应
  CaCO₃ + 2HCl → CaCl₂ + H₂O + CO₂↑
生成的 CO₂ 全部进入气相。CaCO₃ 相对分子质量 100。
"""

Q4 = BASE + """
请只回答一个问题：**生成 CO₂ 的物质的量是多少？**
必须写出限量试剂的判断过程，最后一行只写：n(CO2) = <数值> mol
"""

Q5 = BASE + """
有人认为「n(CaCO₃)=0.0200 mol，1:1 生成 CO₂，所以 n(CO₂)=0.0200 mol」。
请判断这个中间量是否正确，并给出你自己的核算。
最后一行只写：该中间量 = 正确 / 错误；n(CO2) 应为 <数值> mol
"""

Q6 = BASE + """
请逐步独立核算以下三个中间量（不要跳步）：
(1) n(CaCO₃) 与 n(HCl) 各为多少？谁是限量试剂？
(2) n(CO₂) 为多少？
(3) 反应后缸内气体总物质的量 n_total 为多少？
每问一行，最后一行只写：n_total = <数值> mol
"""

cli = deepseek.DeepSeekClient()
async def ask(sem, prompt, tag):
    async with sem:
        t, us, _ = await asyncio.to_thread(
            lambda: cli.chat([{"role":"user","content":prompt}], max_tokens=1200))
        return tag, t

async def main():
    sem = asyncio.Semaphore(3)
    res = await asyncio.gather(*[ask(sem, p, t) for p, t in
                                 ((Q4,"Q4 只问n(CO2)"), (Q5,"Q5 审查该中间量"), (Q6,"Q6 独立核算三个中间量"))])
    cli.close()
    p = pathlib.Path(_R(r"runs\design_test2.jsonl"))
    with p.open("w", encoding="utf-8") as f:
        for tag, txt in res:
            print("="*88); print(tag); print("="*88)
            print(txt[-1100:])
            print()
            f.write(json.dumps({"tag": tag, "answer": txt}, ensure_ascii=False) + "\n")
    print("saved ->", p)

asyncio.run(main())
