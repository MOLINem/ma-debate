import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
"""v9d：纯算术链题目的直编路径
   LLM 只把题面规则编译成结构化算术步骤（JSON），算数全部由代码执行。
"""
import asyncio, json, math, re, sys, pathlib
sys.path.insert(0, _ROOT_S)
from core import deepseek

Q = pathlib.Path(sys.argv[1]).read_text(encoding="utf-8")
GOLD = sys.argv[2] if len(sys.argv) > 2 else None

P = """把下面这道题的计算规则编译成**结构化算术步骤**。

只允许使用：数字、+ - * / **、括号、floor(...)、ceil(...)、变量名。
变量名必须与题面符号一致（可去掉上下标，如 Φ₀ -> phi0，N₀ -> N0）。

严格输出 JSON：
{"vars":{"<变量名>":<数值>, ...},
 "steps":[{"var":"<新变量名>","expr":"<只含已定义变量与数字的算式>"}, ...],
 "answer":"<最终变量名>"}

规则：
S1 每个 step 的 expr 中出现的变量，必须在此前已定义（在 vars 或更早的 steps 中）。
S2 不得使用除 floor/ceil 之外的任何函数。
S3 answer 必须是某个已定义变量。
S4 只输出 JSON，不得有其它字符。

题目：
---
""" + Q + "\n---"

cli = deepseek.DeepSeekClient()
def call(p, mt=1500):
    t, us, _ = cli.chat([{"role":"user","content":p}], max_tokens=mt)
    return t

def ev(expr, env):
    if not re.fullmatch(r"[0-9A-Za-z_.+\-*/()\s,]*", expr):
        raise ValueError(f"非法字符: {expr}")
    return eval(expr, {"__builtins__": {}}, {"floor": math.floor, "ceil": math.ceil, **env})

async def main():
    plan = None
    for i in range(3):
        raw = await asyncio.to_thread(call, P, 1500)
        m = re.search(r"\{.*\}", raw, re.S)
        try:
            plan = json.loads(m.group(0)); break
        except Exception:
            print(f"  解析失败 第{i+1}次")
    if not plan:
        print("  编译失败"); cli.close(); return

    env = {}
    for k, v in plan["vars"].items():
        env[k] = float(v)
    print("  初始变量:", {k: env[k] for k in env})
    for s in plan["steps"]:
        try:
            env[s["var"]] = ev(s["expr"], env)
            print(f"  {s['var']} = {s['expr']} = {env[s['var']]:g}")
        except Exception as e:
            print(f"  !! {s['var']} = {s['expr']} 失败: {e}")
            cli.close(); return
    ans = plan["answer"]
    val = env.get(ans)
    out = str(int(val)) if val is not None and abs(val - round(val)) < 1e-9 else (f"{val:g}" if val is not None else None)
    print("="*70)
    print(f"  直编结果 = {out}" + (f"   gold = {GOLD}   {'✓' if out==str(GOLD) else '✗'}" if GOLD else ""))
    print("="*70)
    pathlib.Path(_R(r"runs\v9d_direct.json")).write_text(
        json.dumps({"plan": plan, "env": env, "answer": out, "gold": GOLD}, ensure_ascii=False, indent=1),
        encoding="utf-8")
    cli.close()

asyncio.run(main())
