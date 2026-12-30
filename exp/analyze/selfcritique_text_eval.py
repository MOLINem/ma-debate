"""self-critique 文本特征评估（iMAD 式思路的极简版）：从 reflect 的自评文本抽特征 → AUC。

数据：runs/probe_cloud_signals/reflect.jsonl（100 题，云）与 runs/probe4b_signals/reflect.jsonl（600 题，4b）
用法：python exp\analyze\selfcritique_text_eval.py
输出：runs\analysis\selfcritique_text_eval.json
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import StratifiedKFold
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

HEDGE = ["可能", "也许", "或许", "不确定", "如果", "假设", "大概", "也许", "怀疑", "？", "?"]
WRONG = ["错", "误", "问题", "漏洞", "不成立", "重新"]
REV = ["改", "修正", "应为", "应该是"]


def jl(p):
    p = ROOT / p
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()] if p.exists() else []


def feats_of(r):
    t = str(r.get("self_critique") or "")
    d = {"len": len(t),
         "n_hedge": sum(t.count(w) for w in HEDGE),
         "n_wrong": sum(t.count(w) for w in WRONG),
         "n_rev": sum(t.count(w) for w in REV),
         "has_q": 1.0 if ("?" in t or "？" in t) else 0.0,
         "r_changed": 1.0 if (r.get("revised_answer") not in (None, "") and
                              str(r.get("revised_answer")).strip() != str(r.get("answer")).strip()) else 0.0}
    return d


def cv_auc(X, y):
    if len(set(y)) < 2:
        return None
    skf = StratifiedKFold(5, shuffle=True, random_state=42)
    oof = np.zeros(len(y))
    for tr, va in skf.split(X, y):
        sc = StandardScaler().fit(X[tr])
        clf = LogisticRegression(max_iter=2000).fit(sc.transform(X[tr]), y[tr])
        oof[va] = clf.predict_proba(sc.transform(X[va]))[:, 1]
    return round(float(roc_auc_score(y, oof)), 3)


def main():
    c1 = {d["qid"]: d for d in jl("runs/arm600-c1-k8/questions.jsonl")}
    out = {}

    for tag, path in (("cloud_reflect", "runs/probe_cloud_signals/reflect.jsonl"),
                      ("b4_reflect", "runs/probe4b_signals/reflect.jsonl")):
        rows = [r for r in jl(path) if r.get("qid") in c1]
        if not rows:
            out[tag] = None
            continue
        F = [feats_of(r) for r in rows]
        y = np.array([0 if c1[r["qid"]].get("correct") is True else 1 for r in rows])
        y_own = np.array([0 if r.get("correct") is True else 1 for r in rows])
        names = list(F[0].keys())
        X = np.array([[f[k] for k in names] for f in F], dtype=float)
        rec = {"n": len(rows), "auc_vs_c1wrong": {}, "auc_vs_ownwrong": {}}
        for i, k in enumerate(names):
            if len(set(X[:, i])) > 1:
                rec["auc_vs_c1wrong"][k] = round(float(roc_auc_score(y, X[:, i])), 3)
                rec["auc_vs_ownwrong"][k] = round(float(roc_auc_score(y_own, X[:, i])), 3)
        rec["cv_auc_allfeat_vs_c1wrong"] = cv_auc(X, y)
        rec["cv_auc_allfeat_vs_ownwrong"] = cv_auc(X, y_own)
        out[tag] = rec
    print(json.dumps(out, ensure_ascii=False, indent=1))
    (ROOT / "runs/analysis/selfcritique_text_eval.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()