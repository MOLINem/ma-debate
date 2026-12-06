import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
"""同题对照：M 失控版（v7-full）vs 逆 Simpson 修正版（v7-mfix）。"""
import json, pathlib, collections
from math import comb

R = pathlib.Path(_R(r"runs"))
def load(run, fn):
    p = R / run / fn
    return [json.loads(l) for l in p.open(encoding="utf-8")] if p.exists() else []

def wtok(cs):
    return sum(c["in_tokens"] + 2 * c["out_tokens"] for c in cs)

def lab_map(run):
    d = {}
    for x in load(run, "labels.jsonl"):
        if x["qid"].endswith("#R1"): d.setdefault(x["qid"][:-3], {})["R1"] = x["correct"]
        if x["qid"].endswith("#R2"): d.setdefault(x["qid"][:-3], {})["R2"] = x["correct"]
    return d

def mcn(a, b):
    ks = [k for k in a if k in b and a[k] is not None and b[k] is not None]
    if not ks: return None
    o1 = sum(1 for k in ks if a[k] and not b[k]); o2 = sum(1 for k in ks if b[k] and not a[k])
    nd = o1 + o2
    p = 1.0 if nd == 0 else min(1.0, 2*sum(comb(nd,i) for i in range(min(o1,o2)+1))/2**nd)
    return dict(n=len(ks), a=sum(1 for k in ks if a[k])/len(ks),
                b=sum(1 for k in ks if b[k])/len(ks), only_a=o1, only_b=o2, p=p)

print("=" * 88)
print(f"{'run':12s}{'题':>4s}{'调用':>6s}{'加权token':>11s}{'tok/题':>9s}"
      f"{'M范围':>12s}{'R1':>8s}{'R2':>8s}")
print("=" * 88)
res = {}
for run in ("v7-full", "v7-mfix"):
    rt, cl, lb = load(run, "routing.jsonl"), load(run, "calls.jsonl"), lab_map(run)
    if not rt: 
        print(f"{run:12s} 尚未完成"); continue
    n = len(rt); tok = wtok(cl)
    ms = [x["M"] for x in rt]
    r1 = [lb[k]["R1"] for k in lb if "R1" in lb[k] and lb[k]["R1"] is not None]
    r2 = [lb[k]["R2"] for k in lb if "R2" in lb[k] and lb[k]["R2"] is not None]
    res[run] = dict(n=n, calls=len(cl), tok=tok, per_q=tok/max(n,1), ms=ms, lb=lb)
    print(f"{run:12s}{n:>4d}{len(cl):>6d}{tok:>11d}{tok/max(n,1):>9.0f}"
          f"{f'{min(ms)}-{max(ms)}':>12s}{sum(r1)/max(len(r1),1):>8.1%}"
          f"{sum(r2)/max(len(r2),1):>8.1%}")
print("=" * 88)

if "v7-full" in res and "v7-mfix" in res:
    a = {k: v["R2"] for k, v in res["v7-full"]["lb"].items() if "R2" in v}
    b = {k: v["R2"] for k, v in res["v7-mfix"]["lb"].items() if "R2" in v}
    m = mcn(a, b)
    print("\n同题配对（R2 准确率，M失控 vs M修正）：")
    if m:
        print(f"  n={m['n']}  失控版={m['a']:.1%}  修正版={m['b']:.1%}  Δ={100*(m['b']-m['a']):+.1f}pt  "
              f"不一致 {m['only_a']}:{m['only_b']}  p={m['p']:.3f}")
    ca, cb = res["v7-full"]["tok"], res["v7-mfix"]["tok"]
    print(f"\n成本：失控版 {ca} 加权token（{ca/res['v7-full']['n']:.0f}/题）；"
          f"修正版 {cb}（{cb/res['v7-mfix']['n']:.0f}/题）；降低 {100*(1-cb/max(ca,1)):.0f}%")
    e2 = load("v7-e2", "calls.jsonl")
    if e2:
        t2 = wtok(e2) / max(len(load("v7-e2", "labels.jsonl")), 1)
        print(f"      E2 基线 {t2:.0f}/题 → 修正版相对 E2 = {res['v7-mfix']['per_q']/max(t2,1):.1f}x"
              f"（失控版 {res['v7-full']['per_q']/max(t2,1):.1f}x）")
    out = {"full": {k: v for k, v in res["v7-full"].items() if k != "lb"},
           "mfix": {k: v for k, v in res["v7-mfix"].items() if k != "lb"},
           "paired_R2": m}
    (R / "v7_mfix_compare.json").write_text(json.dumps(out, ensure_ascii=False, indent=1),
                                            encoding="utf-8")
    print("\nsaved -> runs/v7_mfix_compare.json")
