import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
"""v3 vs v4 合并对照：成员池差异对等成本结论的影响。"""
import sys, json, pathlib, collections
from math import comb
sys.path.insert(0, _ROOT_S)
import numpy as np
from core import verdict

qmap = {}
for line in open(_R(r"data\questions.jsonl"), encoding="utf-8"):
    q = json.loads(line); qmap[q["qid"]] = q

def load(run):
    R = pathlib.Path(_R(r"runs")) / run
    L = [json.loads(l) for l in (R / "labels.jsonl").open(encoding="utf-8")]
    e2 = {x["qid"].replace("#e2", ""): x for x in L if x["qid"].endswith("#e2")}
    e3 = {x["qid"]: x for x in L if not x["qid"].endswith("#e2")}
    rounds = {json.loads(l)["qid"]: json.loads(l) for l in (R / "rounds.jsonl").open(encoding="utf-8")}
    return e2, e3, rounds

def reanalyze(rounds):
    recs = []
    acc = collections.defaultdict(lambda: [0, 0])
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
                acc[p["agent_id"]][1] += 1; acc[p["agent_id"]][0] += (c is True)
            mem.append({"a": p["agent_id"], "v": v})
        recs.append({"qid": qid, "at": at, "gold": q["gold"], "nch": nch, "mem": mem})
    W = {a: (v[0] / max(v[1], 1), v[1]) for a, v in acc.items()}
    out = {}
    for mode in ("unweighted", "weighted"):
        d = {}
        for r in recs:
            vals = [(m["v"], m) for m in r["mem"] if m["v"]]
            if not vals: continue
            if mode == "unweighted":
                rep, _, _ = verdict.majority_vote([v for v, _ in vals], "numeric")
            else:
                sc, rp = collections.defaultdict(float), {}
                for v, m in vals:
                    a = min(max(W.get(m["a"], (0.5, 0))[0], 0.05), 0.95)
                    k = verdict.normalize_answer(v, "numeric")
                    sc[k] += float(np.log(a / (1 - a))); rp.setdefault(k, v)
                rep = rp[max(sc, key=sc.get)]
            c, _, _, _ = verdict.judge_from_text(r["at"], "答案：" + str(rep), r["gold"],
                                                 n_choices=r["nch"])
            if c is not None:
                d[r["qid"]] = c
        out[mode] = d
    return out, W

def paired(e2, det):
    pairs = [(e2[q]["correct"], det[q]) for q in det
             if q in e2 and e2[q]["correct"] is not None]
    if not pairs: return None
    b2 = sum(1 for a, b in pairs if a); b3 = sum(1 for a, b in pairs if b)
    o2 = sum(1 for a, b in pairs if a and not b); o3 = sum(1 for a, b in pairs if b and not a)
    nd = o2 + o3
    p = 1.0 if nd == 0 else min(1.0, 2*sum(comb(nd,i) for i in range(min(o2,o3)+1))/2**nd)
    return dict(n=len(pairs), e2=b2/len(pairs), e3=b3/len(pairs),
                delta=b3/len(pairs)-b2/len(pairs), nd=nd, p=p)

ROWS = []
for run, tag in (("v3-full-003", "v3（含 Kimi）"), ("v4-250", "v4（无 Kimi）")):
    try:
        e2, e3, rounds = load(run)
    except FileNotFoundError:
        continue
    out, W = reanalyze(rounds)
    for mode in ("unweighted", "weighted"):
        r = paired(e2, out[mode])
        if r:
            ROWS.append((tag, mode, r))
    print(f"{tag}: 成员准确率 " + "  ".join(f"{a}={v[0]:.1%}" for a, v in sorted(W.items(), key=lambda x:-x[1][0])))

print("\n" + "=" * 92)
print(f"{'run':18s}{'聚合':10s}{'n':>6s}{'E2':>9s}{'E3':>9s}{'Δ':>9s}{'不一致':>8s}{'McNemar p':>12s}")
print("=" * 92)
for tag, mode, r in ROWS:
    mn = "未加权" if mode == "unweighted" else "能力加权"
    print(f"{tag:18s}{mn:10s}{r['n']:>6d}{r['e2']:>9.1%}{r['e3']:>9.1%}"
          f"{100*r['delta']:>+8.1f}pt{r['nd']:>8d}{r['p']:>12.4f}")
print("=" * 92)
print("读法：E3 在任何配置下都未显著超过 E2；")
print("      未加权 + 弱成员时 E3 明显更差；加权或引入强独立成员只能追平。")

pathlib.Path(_R(r"runs\compare_runs.json")).write_text(
    json.dumps([{"run": t, "mode": m, **r} for t, m, r in ROWS], ensure_ascii=False, indent=1),
    encoding="utf-8")
print("\nsaved -> runs/compare_runs.json")
