import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
"""离线重算 v3：未加权 vs 能力加权投票，看 K1 结论是否变化。"""
import sys, json, pathlib, collections
sys.path.insert(0, _ROOT_S)
import numpy as np
from core import verdict

RUN = pathlib.Path(_R(r"runs\v3-full-003"))
qmap = {}
for line in open(_R(r"data\questions.jsonl"), encoding="utf-8"):
    q = json.loads(line); qmap[q["qid"]] = q

rounds = [json.loads(l) for l in (RUN / "rounds.jsonl").open(encoding="utf-8")]
labels = [json.loads(l) for l in (RUN / "labels.jsonl").open(encoding="utf-8")]
e2 = {x["qid"].replace("#e2", ""): x for x in labels if x["qid"].endswith("#e2")}

# 每题每成员的答案与正确性
recs = []
for rd in rounds:
    qid = rd["qid"]; q = qmap.get(qid)
    if not q: continue
    at = q["answer_type"]; nch = len(q["choices"]) if q.get("choices") else None
    mem = []
    for p in rd["positions"]:
        v = p["stance_label"] or None
        c = None
        if v:
            c, _, _, _ = verdict.judge_from_text(at, "答案：" + str(v), q["gold"], n_choices=nch)
        mem.append({"agent": p["agent_id"], "val": v, "correct": c})
    recs.append({"qid": qid, "at": at, "gold": q["gold"], "nch": nch, "mem": mem})

# 成员在 v3 上的准确率（仅用可判定样本）
acc = {}
for a in {m["agent"] for r in recs for m in r["mem"]}:
    v = [m["correct"] for r in recs for m in r["mem"] if m["agent"] == a and m["correct"] is not None]
    acc[a] = (sum(1 for x in v if x) / len(v), len(v))
print("v3 上的成员准确率:")
for a, (v, k) in sorted(acc.items(), key=lambda x: -x[1][0]):
    print(f"  {a:8s} {v:.1%}  (n={k})")

def vote(mem, mode):
    vals = [(m["val"], m) for m in mem if m["val"]]
    if not vals:
        return None
    if mode == "unweighted":
        rep, _, _ = verdict.majority_vote([v for v, _ in vals], "numeric")
        return rep
    # 能力加权：按 logit(acc) 聚合，取加权和最大的答案键
    from collections import defaultdict
    score = defaultdict(float); rep_of = {}
    for v, m in vals:
        a = acc[m["agent"]][0]
        a = min(max(a, 0.05), 0.95)
        w = float(np.log(a / (1 - a)))
        key = verdict.normalize_answer(v, "numeric")
        score[key] += w
        rep_of.setdefault(key, v)
    key = max(score, key=score.get)
    return rep_of[key]

res = {}
for mode in ("unweighted", "weighted"):
    ok = jud = 0
    per_at = collections.defaultdict(lambda: [0, 0])
    for r in recs:
        pick = vote(r["mem"], mode)
        if pick is None:
            continue
        c, _, _, _ = verdict.judge_from_text(r["at"], "答案：" + str(pick), r["gold"],
                                             n_choices=r["nch"])
        if c is None:
            continue
        jud += 1; ok += (c is True)
        per_at[r["at"]][1] += 1; per_at[r["at"]][0] += (c is True)
    res[mode] = (ok, jud, ok / max(jud, 1), {k: (v[0] / max(v[1], 1), v[1]) for k, v in per_at.items()})

e2ok = sum(1 for x in e2.values() if x["correct"] is True)
e2j = sum(1 for x in e2.values() if x["correct"] is not None)
print(f"\nE2 自一致性: {e2ok}/{e2j} = {e2ok/max(e2j,1):.1%}")
for mode in ("unweighted", "weighted"):
    ok, jud, a, pat = res[mode]
    print(f"E3 {mode:10s}: {ok}/{jud} = {a:.1%}   分题型: " +
          "  ".join(f"{k}={v[0]:.1%}(n={v[1]})" for k, v in pat.items()))

# 配对检验（同题都判定）
print("\n配对 McNemar（E2 vs E3-weighted）:")
from math import comb
pairs = []
for r in recs:
    q = r["qid"]
    if q not in e2 or e2[q]["correct"] is None: continue
    pick = vote(r["mem"], "weighted")
    if pick is None: continue
    c, _, _, _ = verdict.judge_from_text(r["at"], "答案：" + str(pick), r["gold"],
                                         n_choices=r["nch"])
    if c is None: continue
    pairs.append((e2[q]["correct"], c))
b2 = sum(1 for a, b in pairs if a); b3 = sum(1 for a, b in pairs if b)
o2 = sum(1 for a, b in pairs if a and not b); o3 = sum(1 for a, b in pairs if b and not a)
nd = o2 + o3
p = 1.0 if nd == 0 else min(1.0, 2 * sum(comb(nd, i) for i in range(min(o2, o3) + 1)) / 2 ** nd)
print(f"  n={len(pairs)}  E2={b2} ({b2/len(pairs):.1%})  E3w={b3} ({b3/len(pairs):.1%})")
print(f"  E2独对={o2}  E3w独对={o3}  p={p:.4f}  Δ={100*(b3-b2)/len(pairs):+.1f}pt")

# 未加权的同一配对，便于对照
pairs_u = []
for r in recs:
    q = r["qid"]
    if q not in e2 or e2[q]["correct"] is None: continue
    pick = vote(r["mem"], "unweighted")
    if pick is None: continue
    c, _, _, _ = verdict.judge_from_text(r["at"], "答案：" + str(pick), r["gold"],
                                         n_choices=r["nch"])
    if c is None: continue
    pairs_u.append((e2[q]["correct"], c))
b2u = sum(1 for a, b in pairs_u if a); b3u = sum(1 for a, b in pairs_u if b)
print(f"\n对照 E2 vs E3-unweighted: n={len(pairs_u)} E2={b2u} ({b2u/len(pairs_u):.1%}) "
      f"E3u={b3u} ({b3u/len(pairs_u):.1%}) Δ={100*(b3u-b2u)/len(pairs_u):+.1f}pt")

pathlib.Path(_R(r"runs\v3_revote.json")).write_text(json.dumps(
    {"acc": {k: v[0] for k, v in acc.items()},
     "e2": [e2ok, e2j],
     "unweighted": [res["unweighted"][0], res["unweighted"][1]],
     "weighted": [res["weighted"][0], res["weighted"][1]],
     "paired_weighted": {"n": len(pairs), "e2": b2, "e3": b3, "p": p},
     "paired_unweighted": {"n": len(pairs_u), "e2": b2u, "e3": b3u}},
    ensure_ascii=False, indent=1), encoding="utf-8")
print("\nsaved -> runs/v3_revote.json")
