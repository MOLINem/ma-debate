import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
"""合并 v4-250 + v4b-50 = 300 题，做配对检验（未加权 / 能力加权）。"""
import sys, json, pathlib, collections
from math import comb
sys.path.insert(0, _ROOT_S)
import numpy as np
from core import verdict

RUNS = ["v4-250", "v4b-50"]
qmap = {}
for line in open(_R(r"data\questions.jsonl"), encoding="utf-8"):
    q = json.loads(line); qmap[q["qid"]] = q

e2, rounds = {}, {}
for run in RUNS:
    R = pathlib.Path(_R(r"runs")) / run
    if not (R / "labels.jsonl").exists():
        print(f"  跳过 {run}（无 labels）"); continue
    L = [json.loads(l) for l in (R / "labels.jsonl").open(encoding="utf-8")]
    for x in L:
        if x["qid"].endswith("#e2"):
            e2[x["qid"].replace("#e2", "")] = x
    for l in (R / "rounds.jsonl").open(encoding="utf-8"):
        j = json.loads(l); rounds[j["qid"]] = j
print(f"合并：E2 {len(e2)} 题，E3 {len(rounds)} 题")

recs, memacc = [], collections.defaultdict(lambda: [0, 0])
for qid, rd in rounds.items():
    q = qmap.get(qid)
    if not q: continue
    at = q["answer_type"]; nch = len(q["choices"]) if q.get("choices") else None
    mem = []
    for p in rd["positions"]:
        v = p["stance_label"] or None
        c = None
        if v:
            c, _, _, _ = verdict.judge_from_text(at, "答案：" + str(v), q["gold"], n_choices=nch)
        if c is not None:
            memacc[p["agent_id"]][1] += 1; memacc[p["agent_id"]][0] += (c is True)
        mem.append({"a": p["agent_id"], "v": v})
    recs.append({"qid": qid, "at": at, "gold": q["gold"], "nch": nch, "mem": mem})
W = {a: v[0] / max(v[1], 1) for a, v in memacc.items()}
print("成员准确率: " + "  ".join(f"{a}={v:.1%}" for a, v in sorted(W.items(), key=lambda x: -x[1])))

def vote(mem, weighted):
    vals = [(m["v"], m) for m in mem if m["v"]]
    if not vals: return None
    if not weighted:
        rep, _, _ = verdict.majority_vote([v for v, _ in vals], "numeric"); return rep
    sc, rp = collections.defaultdict(float), {}
    for v, m in vals:
        a = min(max(W.get(m["a"], 0.5), 0.05), 0.95)
        k = verdict.normalize_answer(v, "numeric")
        sc[k] += float(np.log(a / (1 - a))); rp.setdefault(k, v)
    return rp[max(sc, key=sc.get)]

print("\n" + "=" * 84)
print(f"{'聚合':10s}{'n':>6s}{'E2':>9s}{'E3':>9s}{'Δ':>10s}{'不一致':>8s}{'比':>10s}{'p':>10s}")
print("=" * 84)
summary = {}
for tag, w in (("未加权", False), ("能力加权", True)):
    det = {}
    per = collections.defaultdict(lambda: [0, 0])
    for r in recs:
        pick = vote(r["mem"], w)
        if pick is None: continue
        c, _, _, _ = verdict.judge_from_text(r["at"], "答案：" + str(pick), r["gold"],
                                             n_choices=r["nch"])
        if c is None: continue
        det[r["qid"]] = c
        per[r["at"]][1] += 1; per[r["at"]][0] += (c is True)
    pairs = [(e2[q]["correct"], det[q]) for q in det if q in e2 and e2[q]["correct"] is not None]
    b2 = sum(1 for a, b in pairs if a); b3 = sum(1 for a, b in pairs if b)
    o2 = sum(1 for a, b in pairs if a and not b); o3 = sum(1 for a, b in pairs if b and not a)
    nd = o2 + o3
    p = 1.0 if nd == 0 else min(1.0, 2*sum(comb(nd,i) for i in range(min(o2,o3)+1))/2**nd)
    ratio = f"{o2}:{o3}"
    print(f"{tag:10s}{len(pairs):>6d}{b2/len(pairs):>9.1%}{b3/len(pairs):>9.1%}"
          f"{100*(b3-b2)/len(pairs):>+9.1f}pt{nd:>8d}{ratio:>10s}{p:>10.4f}")
    summary[tag] = dict(n=len(pairs), e2=b2/len(pairs), e3=b3/len(pairs),
                        delta=b3/len(pairs)-b2/len(pairs), nd=nd, o2=o2, o3=o3, p=p,
                        per_at={k: v[0]/max(v[1],1) for k, v in per.items()})
print("=" * 84)

print("\n分题型（能力加权）:")
for k, v in summary["能力加权"]["per_at"].items():
    print(f"  {k:8s} {v:.1%}")

d = summary["未加权"]["delta"]; p = summary["未加权"]["p"]
print(f"\n主结论（未加权）：Δ = {100*d:+.1f}pt, p = {p:.4f}, "
      f"{'显著' if p < 0.05 else '仍未达显著'}")
dw = summary["能力加权"]["delta"]; pw = summary["能力加权"]["p"]
print(f"加权后：Δ = {100*dw:+.1f}pt, p = {pw:.4f} -> "
      f"{'打平(未显著)' if pw > 0.05 else '显著差异'}")

pathlib.Path(_R(r"runs\pooled300.json")).write_text(
    json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
print("\nsaved -> runs/pooled300.json")
