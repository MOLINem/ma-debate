import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
"""v8：Conductor 分解 -> 各学科只答自己那一环 -> 确定性合成"""
import asyncio, json, re, sys, pathlib
sys.path.insert(0, _ROOT_S)
from core import deepseek

Q = pathlib.Path(_R(r"data\design_final_q.md")).read_text(encoding="utf-8")
GOLD = "17"

# ---- 主控分解（Conductor）：这一步由我固定，作为"已知正确分解"，
#      目的是测"分解 + 分工"这条路本身能不能通 ----
SUB = [
 ("G1", "数理逻辑与组合数学", """顾问团任务（只答这一问，控制在 120 字内）：
5 名检测员，每人各抽查 3 个不同批次（是"每人各抽"，不是"共同抽同一批"）。
规范要求：每个被覆盖的批次，至少被 2 名检测员抽查。
请按顺序回答三小步：
(1) 总抽查次数 = 5 × 3 = ?
(2) 若每个被覆盖批次至少占 2 次抽查，则被覆盖批次数最多为 (1) 的结果除以 2 后向下取整，等于 ?
(3) (2) 的结果是否 ≥ 6 ?
最后一行必须严格写成：可达性：能  或  可达性：不能"""),
    ("G2", "传热学", """顾问团任务（只答这一问，不要解其他步骤）：
圆管层流、恒定热流密度加热。已知（SI 单位，已核对）：
  D_h = 2.00e-4 m
  L   = 8.00e-3 m
  Re  = 800
  Pr  = 6.13
  k_f = 0.598 W/(m*K)
  q'' = 5.24e4 W/m^2
必用公式（不得替换）：
  Gz = (D_h/L) * Re * Pr
  Nu = 3.66 + 0.0668*Gz / (1 + 0.04*Gz^(2/3))
  dT = q'' * D_h / (k_f * Nu)
请依次算出 Gz、Nu、dT（dT 单位 K，保留三位小数）。
最后一行只写：dT = <数值> K"""),
 ("G3", "数理统计", """顾问团任务（只答这一问，不要解其他步骤）：
对标准件独立复测 n = 6 次，样本均值 xbar = 0.400，样本标准差 s = 0.535。
检验 H0: mu = 0 对 单侧 H1: mu > 0，显著性水平 alpha = 0.05（用 t 检验，勿用 z）。
若不拒绝 H0 取 k = 1.00；若拒绝 H0 取 k = 1.04。
请给出 t 统计量、自由度、临界值，并判断是否拒绝。
最后一行只写：k = <1.00 或 1.04>"""),
]

def parse_bool(t):
    m = re.findall(r"可达性\s*[:：]\s*(不能|能)", t)
    if m:
        return m[-1] == "能"
    # 兜底：看是否出现明确否定/肯定
    if re.search(r"(不能|无法|不可达|不可能)", t) and not re.search(r"(能覆盖|可以达到|可达 7|可达7)", t):
        return False
    if re.search(r"(能覆盖|可以达到|可达 7|可达7|可以实现)", t):
        return True
    return None

def parse_num(t, key):
    m = re.findall(rf"{key}\s*=\s*([-\d.eE+]+)", t)
    return float(m[-1]) if m else None

def parse_k(t):
    m = re.findall(r"k\s*=\s*(1\.0[04])", t)
    return float(m[-1]) if m else None

def bin_half(x):
    """逆像：属于 (0.5(m-1), 0.5m] 则报 0.5m"""
    import math
    m = math.ceil(x/0.5)
    lo = 0.5*(m-1); hi = 0.5*m
    return 0.5*m if lo < x <= hi else None

E = [0.95,0.97,0.99,0.96,0.98,1.00,0.94,0.93,0.99,0.97,
     0.96,0.98,0.95,0.99,0.97,0.96,0.94,0.98,0.99,0.95,
     0.97,0.96,1.01,1.015,1.02]

cli = deepseek.DeepSeekClient()
async def ask(sem, tag, disc, text):
    async with sem:
        t, us, _ = await asyncio.to_thread(
            lambda: cli.chat([{"role":"user","content":f"你是{disc}专家。\n\n"+text}], max_tokens=1400))
        return tag, t

async def main():
    sem = asyncio.Semaphore(3)
    res = await asyncio.gather(*[ask(sem, t, d, p) for t, d, p in SUB])
    cli.close()
    got = {t: txt for t, txt in res}

    g1 = parse_bool(got["G1"])
    g2 = parse_num(got["G2"], "dT")
    g3 = parse_k(got["G3"])
    print("="*80)
    for t in ("G1","G2","G3"):
        last = [l for l in got[t].strip().split("\n") if l.strip()][-1]
        print(f"  {t}: {last[:90]}")
    print("="*80)
    print("  解析: G1=", g1, " G2=", g2, " G3=", g3)

    verdict = None
    if g1 is None or g2 is None or g3 is None:
        print("  !! 解析失败，需要重跑")
    else:
        if not g1:
            verdict = 0
            print("  门1 不通过 -> 0 档")
        else:
            b = bin_half(g2)
            print(f"  门2: dT={g2} -> 逆像档 {b}")
            thr = g3 * (b/2.5)          # 判据: E_i <= k*(dT报告/2.5)
            bad = sum(1 for e in E if e > thr)
            rate = 100*(25-bad)/25
            score = int(rate//5)
            print(f"  主环: k={g3} 不合格={bad} 合格率={rate:.1f}% -> 得分 {score}")
            verdict = score
    print("="*80)
    print(f"  合成结果 = {verdict}   (gold {GOLD})   {'✓ 正确' if str(verdict)==GOLD else '✗ 错'}")
    json.dump({"G1": g1, "G2": g2, "G3": g3, "verdict": verdict,
               "raw": {k: v for k, v in got.items()}},
              open(_R(r"runs\v8_decompose.json"),"w",encoding="utf-8"),
              ensure_ascii=False, indent=1)

asyncio.run(main())
