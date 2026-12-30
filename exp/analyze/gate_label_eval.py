"""评估 4b 自报的 need_debate 标签能不能当门控（触发→用 C2，否则用 C1）。

用法：
  python exp\analyze\gate_label_eval.py
输出：runs\analysis\gate_eval_needdebate.json
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def jl(p):
    return [json.loads(l) for l in (ROOT / p).read_text(encoding="utf-8").splitlines() if l.strip()]


def mcnemar(b, c):
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    return min(1.0, 2 * sum(math.comb(n, i) * 0.5 ** n for i in range(k + 1)))


def main():
    rows = {d["qid"]: d for d in jl("runs/gate_probe4b/results.jsonl")}
    c1 = {d["qid"]: d for d in jl("runs/arm600-c1-k8/questions.jsonl")}
    c2 = {d["qid"]: d for d in jl("runs/arm600-c2-k8/questions.jsonl")}
    qids = [q for q in rows if q in c1 and q in c2 and rows[q].get("need_debate") is not None]
    n = len(qids)
    nd = np.array([1 if rows[q]["need_debate"] else 0 for q in qids], dtype=float)
    ok1 = np.array([1 if c1[q].get("correct") is True else 0 for q in qids], dtype=float)
    ok2 = np.array([1 if c2[q].get("correct") is True else 0 for q in qids], dtype=float)

    out = {"n": n, "need_debate_rate": round(float(nd.mean()), 3),
           "base_c1_acc": round(float(ok1.mean()), 4), "base_c2_acc": round(float(ok2.mean()), 4)}
    #  contingency
    out["cross"] = {"need=1,c1_wrong": int(((nd == 1) & (ok1 == 0)).sum()),
                    "need=1,c1_right": int(((nd == 1) & (ok1 == 1)).sum()),
                    "need=0,c1_wrong": int(((nd == 0) & (ok1 == 0)).sum()),
                    "need=0,c1_right": int(((nd == 0) & (ok1 == 1)).sum())}
    # AUC of need_debate predicting c1 wrong
    p = nd
    y = 1 - ok1
    if 0 < p.sum() < n:
        pos = y == 1
        auc = (p[pos][:, None] > p[~pos][None, :]).mean() + 0.5 * (p[pos][:, None] == p[~pos][None, :]).mean()
        out["auc_need_vs_c1wrong"] = round(float(auc), 4)
    out["precision_need_debate"] = round(float((1 - ok1)[nd == 1].mean()), 3) if nd.sum() else None
    out["recall_c1wrong"] = round(float(nd[ok1 == 0].mean()), 3) if (ok1 == 0).sum() else None

    # policy: trigger if need_debate
    used = np.where(nd == 1, ok2, ok1)
    acc = used.mean()
    b = int(((ok1 == 1) & (used == 0)).sum()); c = int(((ok1 == 0) & (used == 1)).sum())
    rng = np.random.default_rng(20261229)
    idx = rng.integers(0, n, size=(10000, n))
    bs = used[idx].mean(1) - ok1[idx].mean(1)
    lo, hi = np.percentile(bs, [2.5, 97.5])
    out["policy"] = {"trigger_rate": round(float(nd.mean()), 3), "hybrid_acc": round(float(acc), 4),
                     "delta_pt": round(float(acc - ok1.mean()) * 100, 2),
                     "ci95_pt": [round(float(lo) * 100, 2), round(float(hi) * 100, 2)],
                     "mcnemar_p": round(float(mcnemar(b, c)), 4), "b": b, "c": c}
    # oracle
    used_o = np.where(ok1 == 0, ok2, ok1)
    out["oracle_c1wrong_delta_pt"] = round(float(used_o.mean() - ok1.mean()) * 100, 2)

    txt = json.dumps(out, ensure_ascii=False, indent=1)
    print(txt)
    (ROOT / "runs" / "analysis" / "gate_eval_needdebate.json").write_text(txt, encoding="utf-8")


if __name__ == "__main__":
    main()