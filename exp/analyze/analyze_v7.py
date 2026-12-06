import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
"""v7 全机制终版分析：R1 vs R2（辩论增量）、R2 vs E2（等成本对照）、机制激活统计。"""
import json, pathlib, collections
from math import comb
import numpy as np

R = pathlib.Path(_R(r"runs"))
def load(run, fn):
    p = R / run / fn
    return [json.loads(l) for l in p.open(encoding="utf-8")] if p.exists() else []

def mcnemar(a, b):
    """a,b: dict qid->bool，取共同可判定。"""
    ks = [k for k in a if k in b and a[k] is not None and b[k] is not None]
    if not ks: return None
    o1 = sum(1 for k in ks if a[k] and not b[k])
    o2 = sum(1 for k in ks if b[k] and not a[k])
    n = len(ks); nd = o1 + o2
    p = 1.0 if nd == 0 else min(1.0, 2 * sum(comb(nd, i) for i in range(min(o1, o2) + 1)) / 2 ** nd)
    return dict(n=n, a=sum(1 for k in ks if a[k]) / n, b=sum(1 for k in ks if b[k]) / n,
                only_a=o1, only_b=o2, p=p)

lab = load("v7-full", "labels.jsonl")
R1 = {x["qid"][:-3]: x["correct"] for x in lab if x["qid"].endswith("#R1")}
R2 = {x["qid"][:-3]: x["correct"] for x in lab if x["qid"].endswith("#R2")}
e2l = load("v7-e2", "labels.jsonl")
E2 = {x["qid"]: x["correct"] for x in e2l}

print("=" * 84)
print("A. 机制激活统计（v7-full）")
print("=" * 84)
rt = load("v7-full", "routing.jsonl"); rd = load("v7-full", "rounds.jsonl")
cl = load("v7-full", "calls.jsonl"); qs = load("v7-full", "questions.jsonl")
print(f"  题数 {len(qs)}  轮次记录 {len(rd)}  调用 {len(cl)}")
print(f"  M 取值 {dict(sorted(collections.Counter(x['M'] for x in rt).items()))}")
print(f"  K 取值 {dict(collections.Counter(x['K'] for x in rt))}")
print(f"  缺口触发题 {sum(1 for x in rt if x['gap_pulled'])}/{len(rt)}；"
      f"缺口拉入合计 {sum(len(x['gap_pulled']) for x in rt)}")
print(f"  依赖声明立场 {sum(1 for x in rd for p in x['positions'] if p['depends_on'])}")
print(f"  超时立场 {sum(1 for x in rd for p in x['positions'] if p['timed_out'])}")
print(f"  干扰项调用 {sum(1 for c in cl if ':dist:' in c['call_id'])}；"
      f"缺口/闭合调用 {sum(1 for c in cl if ':gap:' in c['call_id'] or ':unclosed:' in c['call_id'])}")
print(f"  SPRT 决策 {dict(collections.Counter(x['decision'] for x in rd))}")
print(f"  stopped_by {dict(collections.Counter(x['stopped_by'] for x in qs))}")
print(f"  延迟 P50={int(np.percentile([c['latency_ms'] for c in cl if c['latency_ms']>0],50))}ms "
      f"P95={int(np.percentile([c['latency_ms'] for c in cl if c['latency_ms']>0],95))}ms"
      if any(c['latency_ms'] > 0 for c in cl) else "  延迟未记录")

print("\n" + "=" * 84)
print("B. R1 vs R2：第二轮辩论带来什么")
print("=" * 84)
m = mcnemar(R1, R2)
if m:
    print(f"  n={m['n']}  R1(单轮)={m['a']:.1%}  R2(两轮)={m['b']:.1%}  "
          f"Δ={100*(m['b']-m['a']):+.1f}pt")
    print(f"  R1独对={m['only_a']}  R2独对={m['only_b']}  McNemar p={m['p']:.4f}")
else:
    print("  数据不足")

print("\n" + "=" * 84)
print("C. R2 vs E2：全机制系统 vs 自一致性（等成本）")
print("=" * 84)
m2 = mcnemar(E2, R2) if E2 else None
if m2:
    print(f"  n={m2['n']}  E2={m2['a']:.1%}  v7={m2['b']:.1%}  Δ={100*(m2['b']-m2['a']):+.1f}pt")
    print(f"  E2独对={m2['only_a']}  v7独对={m2['only_b']}  McNemar p={m2['p']:.4f}")
else:
    print("  v7-e2 基线尚未运行（跑 exp/run/run_v7_e2.py）")

def wtok(rs, pred=lambda c: True):
    return sum(c["in_tokens"] + 2 * c["out_tokens"] for c in rs if pred(c))
if cl:
    sys_c = wtok(cl)
    e2c = [c for c in load("v7-e2", "calls.jsonl")]
    e2_c = wtok(e2c) if e2c else 0
    n = max(len(qs), 1)
    print(f"\n  成本：v7 {sys_c} 加权token（{sys_c/n:.0f}/题）；"
          f"E2 {e2_c}（{e2_c/n:.0f}/题）；比值 {sys_c/max(e2_c,1):.2f}x")

out = {"mech": {"n": len(qs), "M": dict(collections.Counter(x['M'] for x in rt)),
                "gap_q": sum(1 for x in rt if x['gap_pulled']),
                "gap_n": sum(len(x['gap_pulled']) for x in rt),
                "dep_pos": sum(1 for x in rd for p in x['positions'] if p['depends_on']),
                "timeout": sum(1 for x in rd for p in x['positions'] if p['timed_out']),
                "dist_calls": sum(1 for c in cl if ':dist:' in c['call_id']),
                "sprt": dict(collections.Counter(x['decision'] for x in rd))},
       "R1_vs_R2": m, "E2_vs_R2": m2}
(R / "v7_analysis.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
print("\nsaved -> runs/v7_analysis.json")
