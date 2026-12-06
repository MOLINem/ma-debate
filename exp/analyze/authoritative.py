import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
"""权威重算：E2 / E3 / E3+kimi 全部走同一套规范化投票 + 同一判定器 + 配对交集。"""
import sys, json, pathlib
sys.path.insert(0, _ROOT_S)
from core import verdict
from math import comb
from collections import Counter

V2E2 = pathlib.Path(_R(r"runs\v2\e2"))
V2E3 = pathlib.Path(_R(r"runs\v2\e3"))
KIMI = pathlib.Path(_R(r"runs\kimi120"))

e2 = {json.loads(f.read_text(encoding="utf-8"))["qid"]: json.loads(f.read_text(encoding="utf-8"))
      for f in V2E2.glob("*.json")}
e3 = {json.loads(f.read_text(encoding="utf-8"))["qid"]: json.loads(f.read_text(encoding="utf-8"))
      for f in V2E3.glob("*.json")}
ki = {json.loads(f.read_text(encoding="utf-8"))["qid"]: json.loads(f.read_text(encoding="utf-8"))
      for f in KIMI.glob("*.json")}

def J(v, gold, at="numeric", nch=None):
    if v is None:
        return None
    c, _, _, _ = verdict.judge_from_text(at, "答案：" + str(v), gold, n_choices=nch)
    return c

def vote(vals, at="numeric", tie=None):
    rep, key, dist = verdict.majority_vote(vals, at, tie_prefer=tie)
    return rep, dist

rows = []
for qid in sorted(set(e2) & set(e3) & set(ki)):
    gold = e3[qid]["gold"]
    # E2：对 per_sample 做规范化投票
    ps = e2[qid].get("per_sample") or []
    rep2, d2 = vote(ps)
    c2 = J(rep2, gold)
    # E3：对 per_agent vals 做规范化投票
    vals = [d.get("val") for d in (e3[qid].get("per_agent") or {}).values() if d.get("val")]
    rep3, d3 = vote(vals)
    c3 = J(rep3, gold)
    rows.append({"qid": qid, "gold": gold, "e2": c2, "e3": c3,
                 "e2_n": len(d2), "e3_n": len(d3),
                 "e2_d": d2, "e3_d": d3})

def run(name, getter, base=None):
    sub = rows if base is None else [r for r in rows if getter(r) is not None]
    v = [getter(r) for r in sub if getter(r) is not None]
    return sum(1 for x in v if x) / len(v) if v else float("nan"), len(v)

print("=" * 72)
print("权威重算（全部用规范化投票 + 同一判定器）")
print("=" * 72)
a2, n2 = run("E2", lambda r: r["e2"])
a3, n3 = run("E3", lambda r: r["e3"])
print(f"  E2 自一致性 N=3 : 可判定 {n2}/120  准确率 {a2:.1%}")
print(f"  E3 架构 M=3     : 可判定 {n3}/120  准确率 {a3:.1%}")

def mcnemar(a, b):
    e2o = sum(1 for r in a if r["e2"] and not r["e3"])
    e3o = sum(1 for r in a if r["e3"] and not r["e2"])
    nd = e2o + e3o
    if nd == 0:
        return e2o, e3o, 1.0
    p = min(1.0, 2 * sum(comb(nd, i) for i in range(0, min(e2o, e3o) + 1)) / 2 ** nd)
    return e2o, e3o, p

both = [r for r in rows if r["e2"] is not None and r["e3"] is not None]
b2 = sum(1 for r in both if r["e2"]); b3 = sum(1 for r in both if r["e3"])
e2o, e3o, p = mcnemar(both, both)
print(f"\n  配对 n={len(both)}  E2={b2} ({b2/len(both):.1%})  E3={b3} ({b3/len(both):.1%})")
print(f"  E2独对={e2o}  E3独对={e3o}  McNemar p={p:.4f}  Δ={100*(b3-b2)/len(both):+.1f}pt")

# 一致性诊断：为什么之前脚本给出 68.3%
print("\n  --- 诊断：E3 未判定样本 ---")
und = [r for r in rows if r["e3"] is None]
print(f"  E3 未判定 {len(und)} 题")
for r in und[:6]:
    j = e3[r["qid"]]
    vals = [d.get("val") for d in (j.get("per_agent") or {}).values() if d.get("val")]
    rep, dist = vote(vals)
    print(f"    {r['qid'][:24]:26s} vals={vals} vote={rep!r} dist={dist}")

# 存权威结果
out = pathlib.Path(_R(r"runs\authoritative.json"))
out.write_text(json.dumps({
    "n": len(rows), "e2": {"acc": a2, "judged": n2}, "e3": {"acc": a3, "judged": n3},
    "paired": {"n": len(both), "e2": b2, "e3": b3, "e2_only": e2o, "e3_only": e3o,
               "mcnemar_p": p},
}, ensure_ascii=False, indent=2), encoding="utf-8")
print("\nsaved ->", out)
