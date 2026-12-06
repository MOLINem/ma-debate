import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
import asyncio, json, re, sys, pathlib
sys.path.insert(0, _ROOT_S)
from core import deepseek
exec(open(_R(r"exp\eval\v8_decompose.py"), encoding="utf-8-sig").read().split("cli = deepseek.DeepSeekClient()")[0])
import math

cli = deepseek.DeepSeekClient()
async def ask(sem, tag, disc, text):
    async with sem:
        t, us, _ = await asyncio.to_thread(
            lambda: cli.chat([{"role":"user","content":f"你是{disc}专家。\n\n"+text}], max_tokens=1400))
        return tag, t

async def one_round(idx):
    sem = asyncio.Semaphore(3)
    res = await asyncio.gather(*[ask(sem, t, d, p) for t, d, p in SUB])
    g = {t: x for t, x in res}
    g1 = parse_bool(g["G1"]); g2 = parse_num(g["G2"], "dT"); g3 = parse_k(g["G3"])
    if g1 is None or g2 is None or g3 is None:
        return idx, g1, g2, g3, None, None
    if not g1:
        return idx, g1, g2, g3, 0, bin_half(g2)
    b = bin_half(g2)
    thr = g3 * (b/2.5)
    bad = sum(1 for e in E if e > thr)
    rate = 100*(25-bad)/25
    return idx, g1, g2, g3, int(rate//5), b

async def main():
    outs = []
    for i in range(4):
        r = await one_round(i+1)
        outs.append(r)
        print(f"  run{i+1}: G1={r[1]}  dT={r[2]}  k={r[3]}  档={r[5]}  得分={r[4]}  {'✓' if str(r[4])=='17' else '✗'}", flush=True)
    cli.close()
    ok = sum(1 for r in outs if str(r[4]) == "17")
    print(f"\n  稳定率: {ok}/4")

asyncio.run(main())
