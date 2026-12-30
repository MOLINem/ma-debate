"""云模型信号（100 题子集）的六类门控评估：3 固定规则 + 3 特征 + ALL（+ C1 行为对照）。

输入：runs/probe_cloud_signals/{subset100.json,consensus.jsonl,confnum.jsonl,reflect.jsonl}
      runs/arm600-c1-k8/{questions,samples}.jsonl / runs/arm600-c2-k8/questions.jsonl
输出：runs/analysis/probe_cloud_signals_eval.json
"""
from __future__ import annotations

import collections
import json
import math
import sys
from collections import Counter
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import StratifiedKFold
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

NBOOT = 10000


def jl(p):
    p = ROOT / p
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()] if p.exists() else []


def mcnemar(b, c):
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    return min(1.0, 2 * sum(math.comb(n, i) * 0.5 ** n for i in range(k + 1)))


def policy(trig, ok1, ok2, idx):
    trig = np.asarray(trig, dtype=bool)
    if trig.sum() == 0:
        return {"trigger_rate": 0.0, "delta_pt": 0.0, "ci95_pt": [0.0, 0.0], "mcnemar_p": 1.0}
    used = np.where(trig, ok2, ok1)
    acc = used.mean()
    b = int(((ok1 == 1) & (used == 0)).sum())
    c = int(((ok1 == 0) & (used == 1)).sum())
    bs = used[idx].mean(1) - ok1[idx].mean(1)
    lo, hi = np.percentile(bs, [2.5, 97.5])
    return {"trigger_rate": round(float(trig.mean()), 3),
            "delta_pt": round(float(acc - ok1.mean()) * 100, 2),
            "ci95_pt": [round(float(lo) * 100, 2), round(float(hi) * 100, 2)],
            "mcnemar_p": round(float(mcnemar(b, c)), 4), "b": b, "c": c}


def main():
    sub = json.loads((ROOT / "runs/probe_cloud_signals/subset100.json").read_text(encoding="utf-8"))["qids"]
    c1 = {d["qid"]: d for d in jl("runs/arm600-c1-k8/questions.jsonl")}
    c2 = {d["qid"]: d for d in jl("runs/arm600-c2-k8/questions.jsonl")}
    smp = collections.defaultdict(list)
    for d in jl("runs/arm600-c1-k8/samples.jsonl"):
        smp[d["qid"]].append(d)
    ks = [q for q in sub if q in c1 and q in c2]
    n = len(ks)

    def c1feat(q):
        ss = sorted(smp[q], key=lambda x: x.get("slot", 0))
        ans = [str(s.get("extracted")) if s.get("extracted") is not None else None for s in ss]
        valid = [a for a in ans if a is not None]; cnt = Counter(valid); nv = len(valid)
        top = cnt.most_common(); t1 = top[0][1] if top else 0; t2 = top[1][1] if len(top) > 1 else 0
        ent = 0.0
        for c in cnt.values():
            p = c / nv; ent -= p * math.log(p)
        ent /= math.log(max(2, nv)) if nv else 1
        f4 = [a for a in ans[:4] if a is not None]
        return {"c1_ms": t1 / nv if nv else 0, "c1_gap": (t1 - t2) / nv if nv else 0,
                "c1_ncls": len(cnt), "c1_ent": ent, "c1_none": 1 - nv / 8,
                "c1_tie": 1.0 if c1[q].get("tie") else 0.0,
                "c1_f4": (Counter(f4).most_common(1)[0][1] / len(f4)) if f4 else 0}

    cons = collections.defaultdict(list)
    for d in jl("runs/probe_cloud_signals/consensus.jsonl"):
        cons[d["qid"]].append(d)
    conf = {d["qid"]: d for d in jl("runs/probe_cloud_signals/confnum.jsonl")}
    refl = {d["qid"]: d for d in jl("runs/probe_cloud_signals/reflect.jsonl")}

    def consfeat(q):
        rs = cons.get(q, [])
        if not rs:
            return None
        ans = [str(r.get("norm_answer")) if r.get("norm_answer") is not None else None for r in rs]
        valid = [a for a in ans if a is not None]; cnt = Counter(valid); nv = len(valid)
        top = cnt.most_common(); t1 = top[0][1] if top else 0
        ent = 0.0
        for c in cnt.values():
            p = c / nv; ent -= p * math.log(p)
        ent /= math.log(max(2, nv)) if nv else 1
        return {"cl_ms": t1 / nv if nv else 0.0, "cl_ncls": len(cnt), "cl_ent": ent, "cl_none": 1 - nv / len(rs),
                "cl_acc_desc": sum(1 for r in rs if r.get("correct") is True) / len(rs)}

    feats = {}
    for q in ks:
        f = c1feat(q)
        co = consfeat(q) or {"cl_ms": 0.0, "cl_ncls": 0, "cl_ent": 0.0, "cl_none": 1.0, "cl_acc_desc": 0.0}
        f.update({k: co[k] for k in ("cl_ms", "cl_ncls", "cl_ent", "cl_none")})
        f["cl_acc_desc"] = co["cl_acc_desc"]
        x = conf.get(q, {})
        f["conf100"] = float(x.get("confidence_100") or 0)
        f["debate100"] = float(x.get("debate_need_100") or 0)
        rr = refl.get(q, {})
        same = (rr.get("revised_answer") is not None and
                str(rr.get("revised_answer")).strip() == str(rr.get("answer")).strip())
        f["r_changed"] = 0.0 if (rr.get("revised_answer") in (None, "") or same) else 1.0
        f["r_rev_ok_desc"] = 1.0 if rr.get("revised_correct") is True else 0.0
        feats[q] = f

    y = np.array([0.0 if c1[q].get("correct") is True else 1.0 for q in ks])
    ok1 = 1 - y
    ok2 = np.array([1.0 if c2[q].get("correct") is True else 0.0 for q in ks])
    rng = np.random.default_rng(20261229)
    idx = rng.integers(0, n, size=(NBOOT, n))

    def oof_logit(cols):
        M = np.array([[feats[q][c] for c in cols] for q in ks], dtype=float)
        skf = StratifiedKFold(5, shuffle=True, random_state=42); oof = np.zeros(n)
        for tr, va in skf.split(M, y):
            sc = StandardScaler().fit(M[tr]); clf = LogisticRegression(max_iter=3000).fit(sc.transform(M[tr]), y[tr])
            oof[va] = clf.predict_proba(sc.transform(M[va]))[:, 1]
        return oof

    groups = {
        "F1_consensus": ["cl_ms", "cl_ncls", "cl_ent", "cl_none"],
        "F2_confnum": ["conf100", "debate100"],
        "F3_reflect": ["r_changed"],
        "C1_behav": ["c1_ms", "c1_gap", "c1_ncls", "c1_ent", "c1_none", "c1_tie", "c1_f4"],
        "ALL": ["c1_ms", "c1_gap", "c1_ncls", "c1_ent", "c1_none", "c1_tie", "c1_f4",
                "cl_ms", "cl_ncls", "cl_ent", "cl_none", "conf100", "debate100", "r_changed"],
    }
    out = {"n": n, "subset_seed": 20261230,
           "base_c1_acc": round(float(ok1.mean()), 3), "base_c2_acc": round(float(ok2.mean()), 3),
           "feature_gates": {}, "fixed_gates": {}, "univariate_auc": {}, "desc": {}}

    for c in ("cl_ms", "cl_ncls", "cl_ent", "cl_none", "cl_acc_desc", "conf100", "debate100",
              "r_changed", "r_rev_ok_desc", "c1_ms", "c1_tie"):
        v = np.array([feats[q][c] for q in ks], dtype=float)
        out["univariate_auc"][c] = round(float(roc_auc_score(y, v)), 3) if len(set(v)) > 1 else None
    out["desc"] = {"cl_acc_mean": round(float(np.mean([feats[q]["cl_acc_desc"] for q in ks])), 3),
                   "conf100_mean": round(float(np.mean([feats[q]["conf100"] for q in ks])), 1),
                   "debate100_mean": round(float(np.mean([feats[q]["debate100"] for q in ks])), 1),
                   "r_changed_rate": round(float(np.mean([feats[q]["r_changed"] for q in ks])), 3),
                   "r_rev_ok_rate": round(float(np.mean([feats[q]["r_rev_ok_desc"] for q in ks])), 3)}

    fixed = {
        "R1_consensus_disagree(cl_ms<1)": np.array([feats[q]["cl_ms"] < 1 for q in ks]),
        "R2_confnum_low(conf100<=50)": np.array([feats[q]["conf100"] <= 50 for q in ks]),
        "R3_reflect_changed": np.array([feats[q]["r_changed"] == 1 for q in ks]),
    }
    for nm, trig in fixed.items():
        out["fixed_gates"][nm] = policy(trig, ok1, ok2, idx)

    for nm, cols in groups.items():
        oof = oof_logit(cols)
        rec = {"cols": cols, "auc": round(float(roc_auc_score(y, oof)), 3), "tau": {}}
        for tau in (0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8):
            trig = oof >= tau
            if trig.sum() == 0:
                continue
            rec["tau"][str(tau)] = policy(trig, ok1, ok2, idx)
        out["feature_gates"][nm] = rec
    print(json.dumps(out, ensure_ascii=False, indent=1))
    (ROOT / "runs/analysis/probe_cloud_signals_eval.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()