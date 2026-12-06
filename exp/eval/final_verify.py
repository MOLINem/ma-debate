import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
"""最终核对：从日志重算每个要报的数字，与论文声称逐条比对。"""
import sys, json, pathlib, collections
from math import comb
sys.path.insert(0, _ROOT_S)
from core import schema

R = pathlib.Path(_R(r"runs"))
def load(run, fn):
    p = R / run / fn
    return [json.loads(l) for l in p.open(encoding="utf-8")] if p.exists() else []
def tok(cs): return sum(c["in_tokens"] + 2*c["out_tokens"] for c in cs)

OK = FAIL = 0
def check(name, got, want, tol=0.0):
    global OK, FAIL
    if isinstance(want, str):
        good = str(got) == want
    elif isinstance(want, (int, float)):
        good = abs(float(got) - float(want)) <= tol
    else:
        good = got == want
    OK += good; FAIL += (not good)
    print(f"  {'PASS' if good else 'FAIL'}  {name:46s} 实测={got}  声称={want}")

print("=" * 100)
print("一、v7-mfix（全机制终版，论文 §5.1b 主表）")
print("=" * 100)
rt = load("v7-mfix", "routing.jsonl"); cl = load("v7-mfix", "calls.jsonl")
lb = load("v7-mfix", "labels.jsonl"); qs = load("v7-mfix", "questions.jsonl")
r1 = {x["qid"][:-3]: x["correct"] for x in lb if x["qid"].endswith("#R1")}
r2 = {x["qid"][:-3]: x["correct"] for x in lb if x["qid"].endswith("#R2")}
check("题数", len(qs), 24)
check("调用次数", len(cl), 178)
check("加权 token 合计", tok(cl), 99060)
check("加权 token / 题", round(tok(cl)/len(qs)), 4128, 2)
check("M 最小值", min(x["M"] for x in rt), 2)
check("M 最大值", max(x["M"] for x in rt), 3)
a1 = [v for v in r1.values() if v is not None]; a2 = [v for v in r2.values() if v is not None]
check("R1 正确/可判定", f"{sum(a1)}/{len(a1)}", "17/21")
check("R2 正确/可判定", f"{sum(a2)}/{len(a2)}", "19/21")
check("R1 准确率", round(sum(a1)/len(a1)*100, 1), 81.0, 0.05)
check("R2 准确率", round(sum(a2)/len(a2)*100, 1), 90.5, 0.05)

print("\n" + "=" * 100)
print("二、v7-e2（同题基线）")
print("=" * 100)
e2l = load("v7-e2", "labels.jsonl"); e2c = load("v7-e2", "calls.jsonl")
e2 = {x["qid"]: x["correct"] for x in e2l}
check("基线题数", len(e2l), 24)
check("基线调用", len(e2c), 72)
check("基线 tok / 题", round(tok(e2c)/len(e2l)), 1078, 2)
em = [v for v in e2.values() if v is not None]
check("E2 边缘准确率（全部可判定）", round(sum(em)/len(em)*100, 1), 86.4, 0.05)
ks = [k for k in e2 if k in r2 and e2[k] is not None and r2[k] is not None]
check("配对 n（E2 vs v7 R2）", len(ks), 21)
pe = sum(1 for k in ks if e2[k]); pv = sum(1 for k in ks if r2[k])
check("配对 E2 准确率", round(pe/len(ks)*100, 1), 90.5, 0.05)
check("配对 v7 准确率", round(pv/len(ks)*100, 1), 90.5, 0.05)
check("成本倍数（v7/E2）", round(tok(cl)/len(qs) / (tok(e2c)/len(e2l)), 1), 3.8, 0.05)

print("\n" + "=" * 100)
print("三、v7-full（M 失控版，对照）")
print("=" * 100)
fcl = load("v7-full", "calls.jsonl"); frt = load("v7-full", "routing.jsonl")
flb = load("v7-full", "labels.jsonl")
check("调用次数", len(fcl), 491)
check("tok / 题", round(tok(fcl)/24), 18963, 2)
check("M 最大", max(x["M"] for x in frt), 14)
check("成本倍数（相对 E2）", round(tok(fcl)/24 / (tok(e2c)/24), 1), 17.6, 0.1)

print("\n" + "=" * 100)
print("四、v7-nopersona（人格消融）")
print("=" * 100)
nl = load("v7-nopersona", "labels.jsonl"); nc = load("v7-nopersona", "calls.jsonl")
n1 = {x["qid"][:-3]: x["correct"] for x in nl if x["qid"].endswith("#R1")}
n2 = {x["qid"][:-3]: x["correct"] for x in nl if x["qid"].endswith("#R2")}
check("调用次数", len(nc), 170)
b1 = [v for v in n1.values() if v is not None]; b2 = [v for v in n2.values() if v is not None]
check("R1 准确率", round(sum(b1)/len(b1)*100, 1), 81.0, 0.05)
check("R2 准确率", round(sum(b2)/len(b2)*100, 1), 81.0, 0.05)
kk = [k for k in r1 if k in n1 and r1[k] is not None and n1[k] is not None]
disc = sum(1 for k in kk if r1[k] != n1[k])
check("人格 R1 vs 无人格 R1 不一致对数", disc, 0)

print("\n" + "=" * 100)
print("五、15 项机制审计（v7-mfix + 强制超时测试）")
print("=" * 100)
rd = load("v7-mfix", "rounds.jsonl")
tt = load("v7-timeout-test", "rounds.jsonl")
check("① round 集合", sorted({x["round"] for x in rd}), [0, 1])
check("② A_prime", round(rd[0]["A_prime"], 3), 3.737, 0.002)
check("② accept 次数", sum(1 for x in rd if x["decision"] == "accept"), 15)
check("③ timed_out 合计（含强制测试）",
      sum(1 for x in rd for p in x["positions"] if p["timed_out"]) +
      sum(1 for x in tt for p in x["positions"] if p["timed_out"]), 49)
check("⑤ K", sorted({x["K"] for x in rt}), [30])
check("⑥ 干扰项违规数", sum(1 for x in rt for d in x["distractors"] if d in set(x["selected"])), 0)
check("⑦ 干扰项调用", sum(1 for c in cl if ":dist:" in c["call_id"]), 24)
check("⑧ 缺口调用", sum(1 for c in cl if ":gap:" in c["call_id"] or ":unclosed:" in c["call_id"]), 56, 6)
check("⑨ depends_on 立场数", sum(1 for x in rd for p in x["positions"] if p["depends_on"]), 131)
check("⑫ 扩散命中题数", sum(1 for x in rt if (x["gap_flags"] or {}).get("diffusion_hit")), 24)
check("⑬ explored 题数", sum(1 for x in rt if (x["gap_flags"] or {}).get("explored")), 24)

print("\n" + "=" * 100)
print("六、schema 校验（全部关键 run）")
print("=" * 100)
KINDS = [("calls","calls.jsonl"),("routing","routing.jsonl"),("rounds","rounds.jsonl"),
         ("labels","labels.jsonl"),("questions","questions.jsonl")]
for run in ("v7-mfix","v7-e2","v7-full","v7-nopersona","v7-timeout-test","v4-250","v4b-50"):
    bad = []
    for kind, fn in KINDS:
        if not (R/run/fn).exists(): continue
        res = schema.validate_file(R/run/fn, kind)
        if not res["ok"]: bad.append(f"{fn}:{res['errors'][:1]}")
    check(f"{run} 全部 schema", "pass" if not bad else bad[:1], "pass")

print("\n" + "=" * 100)
print(f"核对结果：PASS {OK}   FAIL {FAIL}")
print("=" * 100)
