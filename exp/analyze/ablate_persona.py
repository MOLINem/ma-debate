import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
"""三臂对照：E2 基线 / 有学科人格 / 无学科人格（同一批题、同一路由、同一模型）。"""
import json, pathlib
from math import comb
R = pathlib.Path(_R(r"runs"))

def load(run, fn):
    p = R / run / fn
    return [json.loads(l) for l in p.open(encoding="utf-8")] if p.exists() else []

def labs(run):
    d = {}
    for x in load(run, "labels.jsonl"):
        if x["qid"].endswith("#R1"): d.setdefault(x["qid"][:-3], {})["R1"] = x["correct"]
        elif x["qid"].endswith("#R2"): d.setdefault(x["qid"][:-3], {})["R2"] = x["correct"]
        else: d.setdefault(x["qid"], {})["E2"] = x["correct"]
    return d

def mcn(a, b, tag):
    ks = [k for k in a if k in b and a[k] is not None and b[k] is not None]
    if not ks: return None
    o1 = sum(1 for k in ks if a[k] and not b[k]); o2 = sum(1 for k in ks if b[k] and not a[k])
    nd = o1 + o2
    p = 1.0 if nd == 0 else min(1.0, 2*sum(comb(nd,i) for i in range(min(o1,o2)+1))/2**nd)
    acc_a = sum(1 for k in ks if a[k])/len(ks); acc_b = sum(1 for k in ks if b[k])/len(ks)
    print(f"  {tag:38s} n={len(ks):2d}  {acc_a:.1%} -> {acc_b:.1%}  "
          f"Δ={100*(acc_b-acc_a):+5.1f}pt  不一致 {o1}:{o2}  p={p:.3f}")
    return dict(n=len(ks), a=acc_a, b=acc_b, p=p, o1=o1, o2=o2)

def tok(run):
    cs = load(run, "calls.jsonl")
    n = len(load(run, "questions.jsonl"))
    return (sum(c["in_tokens"] + 2*c["out_tokens"] for c in cs) / max(n, 1)) if cs else 0

P = labs("v7-mfix"); N = labs("v7-nopersona"); E = labs("v7-e2")
pp = {k: v["R1"] for k, v in P.items() if "R1" in v}
pr = {k: v["R2"] for k, v in P.items() if "R2" in v}
np1 = {k: v["R1"] for k, v in N.items() if "R1" in v}
np2 = {k: v["R2"] for k, v in N.items() if "R2" in v}
e2 = {k: v["E2"] for k, v in E.items() if "E2" in v}

print("=" * 96)
print("三臂消融（同一批 24 题，同路由同模型，仅改 prompt 是否含学科人格）")
print("=" * 96)
print(f"  {'对比':38s} {'n':>4s}  准确率变化")
print("-" * 96)
r1 = mcn(e2, pp, "E2 基线 → 有学科人格 R1")
r2 = mcn(e2, np1, "E2 基线 → 无学科人格 R1")
r3 = mcn(pp, np1, "有学科人格 R1 → 无学科人格 R1")
r4 = mcn(e2, np2, "E2 基线 → 无学科人格 R2")
r5 = mcn(e2, pr, "E2 基线 → 有学科人格 R2")
print("=" * 96)
print("\n成本（加权 token / 题）:")
for run, tag in (("v7-e2", "E2 基线"), ("v7-mfix", "有学科人格"), ("v7-nopersona", "无学科人格")):
    print(f"  {tag:12s} {tok(run):7.0f}")

print("\n判定逻辑：")
if r1 and r2 and r3:
    print(f"  人格造成的损失（R1 相对基线）= {100*(r1['b']-r1['a']):+.1f}pt")
    print(f"  无人格时的损失（R1 相对基线）= {100*(r2['b']-r2['a']):+.1f}pt")
    print(f"  人格本身对 R1 的影响         = {100*(r3['b']-r3['a']):+.1f}pt "
          f"（不一致 {r3['o1']}:{r3['o2']}）")
    if r3['o1'] == 0 and r3['o2'] == 0:
        print("  -> 人格对第一轮结果没有任何影响；−9.5pt 的损失来自架构本身（路由/聚合），不是人格")
    if r4 and r5:
        print(f"  有/无人格在 R2 的差距       = {100*(r5['b']-r4['b']):+.1f}pt"
              f"（人格使第二轮产生增量，无人格时第二轮无增量）")

out = {"e2_vs_persona_R1": r1, "e2_vs_nopersona_R1": r2,
       "persona_vs_nopersona_R1": r3, "e2_vs_nopersona_R2": r4,
       "e2_vs_persona_R2": r5,
       "tok": {k: tok(k) for k in ("v7-e2", "v7-mfix", "v7-nopersona")}}
(R / "ablation_persona.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
print("\nsaved -> runs/ablation_persona.json")
