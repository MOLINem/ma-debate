import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
"""用 deepseek 测自拟题的三个能力：
   Q1 从零求解（能否走完全链）
   Q2 审查一个「误判限量」的错误解（能否捕获上游错误 = 交叉验证能力）
   Q3 审查一个「忽略弹簧」的错误解
"""
import asyncio, json, sys, pathlib
sys.path.insert(0, _ROOT_S)
from core import deepseek

PROB = """在 25.0 ℃ 的恒温环境中，一个横截面积 A = 20.0 cm²、内壁光滑的气缸水平放置，
右端开口，装有一个无质量、无摩擦的活塞。活塞通过一根劲度系数 k = 500 N/m 的弹簧与气缸左端内壁相连。
弹簧处于自然长度时，活塞恰好位于气缸中部，此时缸内气体体积 V₀ = 2.00 L。气缸左右两端都足够长。

初始时缸内是 1.000 atm、25.0 ℃ 的干燥空气，弹簧处于自然长度（活塞在中部）。
现在通过气缸底部的密封小孔，向缸内投入 2.00 g 碳酸钙粉末，并注入 30.0 mL 1.00 mol/L 的稀盐酸，
随即密封小孔。盐酸与碳酸钙充分反应：
  CaCO₃ + 2HCl → CaCl₂ + H₂O + CO₂↑
生成的 CO₂ 全部进入气相。

假设：过程足够缓慢，缸内气体始终与环境等温（25.0 ℃）；忽略液体的体积；忽略水的蒸气压（气相按干气处理）；
活塞与弹簧质量忽略；活塞与缸壁无摩擦。
已知：CaCO₃ 相对分子质量 100；R = 8.314 J/(mol·K)；1 atm = 1.013×10⁵ Pa；1 L = 10⁻³ m³。
取向右（气体膨胀方向）为正。

求：反应完全并重新达到平衡后，活塞相对初始位置移动了多少厘米？
（保留到 0.01 cm，并说明方向）
"""

WRONG_LIMIT = """下面是某同学对这道题的解答，请判断它的最终数值是否正确。
如果错误，请指出错在哪一步、正确值应为多少。

某同学的解答：
① 碳酸钙的物质的量 n(CaCO₃) = 2.00 / 100 = 0.0200 mol。
   由反应式 1 mol CaCO₃ 生成 1 mol CO₂，故 n(CO₂) = 0.0200 mol。
② 初始空气 n₀ = pV₀/(RT) = 1.013e5 × 2.00e-3 / (8.314 × 298.15) = 0.0817 mol。
   反应后总物质的量 n = 0.0817 + 0.0200 = 0.1017 mol。
③ 活塞平衡：p·A = p_atm·A + k·x，即 p = p_atm + kx/A。
   代入气体方程 p(V₀ + Ax) = nRT，整理得
   k x² + (p_atm·A + k·V₀/A) x + (p_atm·V₀ − nRT) = 0
④ 代入数值：500x² + 702.6x + (202.6 − 0.1017×2478.8) = 0
   即 500x² + 702.6x − 49.5 = 0
   解得 x = (−702.6 + √(702.6² + 4×500×49.5)) / 1000 = 0.0674 m
⑤ 答：活塞向右移动 6.74 cm。
"""

WRONG_SPRING = """下面是某同学对这道题的解答，请判断它的最终数值是否正确。
如果错误，请指出错在哪一步、正确值应为多少。

某同学的解答：
① n(CaCO₃) = 0.0200 mol，n(HCl) = 0.0300 mol。因 HCl 限量，n(CO₂) = 0.0300/2 = 0.0150 mol。
② n₀ = 0.0817 mol，反应后 n = 0.0817 + 0.0150 = 0.0967 mol。
③ 因过程等温等压（活塞可自由移动），V = nRT/p_atm = 0.0967×2478.8/1.013e5 = 2.366e-3 m³
④ 体积增量 ΔV = 2.366e-3 − 2.00e-3 = 3.66e-4 m³
⑤ 活塞位移 x = ΔV/A = 3.66e-4 / 2.00e-3 = 0.183 m
⑥ 答：活塞向右移动 18.3 cm。
"""

cli = deepseek.DeepSeekClient()
async def ask(sem, prompt, tag, mt=3000):
    async with sem:
        try:
            t, us, _ = await asyncio.to_thread(
                lambda: cli.chat([{"role":"user","content":prompt}], max_tokens=mt))
            return tag, t, us.completion_tokens
        except Exception as e:
            return tag, f"ERR {type(e).__name__}: {e}", 0

async def main():
    sem = asyncio.Semaphore(3)
    jobs = [
        ask(sem, PROB, "Q1 从零求解"),
        ask(sem, PROB + "\n" + WRONG_LIMIT, "Q2 审查[误判限量 6.74cm]"),
        ask(sem, PROB + "\n" + WRONG_SPRING, "Q3 审查[忽略弹簧 18.3cm]"),
    ]
    res = await asyncio.gather(*jobs)
    cli.close()
    out = pathlib.Path(_R(r"runs\design_test.jsonl"))
    with out.open("w", encoding="utf-8") as f:
        for tag, txt, ct in res:
            print("="*90); print(tag); print("="*90)
            print(txt[:2200])
            print()
            f.write(json.dumps({"tag": tag, "answer": txt, "completion_tokens": ct},
                               ensure_ascii=False) + "\n")
    print("saved ->", out)

asyncio.run(main())
