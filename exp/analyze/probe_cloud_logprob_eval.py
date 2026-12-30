"""logprob 信号评估：答案 token 的平均 logprob → 对 C1 错的 AUC。

用法：python exp\analyze\probe_cloud_logprob_eval.py
输出：runs\analysis\probe_cloud_logprob_eval.json
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
from sklearn.metrics import roc_auc_score

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def jl(p):
    p = ROOT / p
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()] if p.exists() else []


def main():
    rows = [r for r in jl("runs/probe_cloud_logprob/results.jsonl") if r.get("mean_logprob") is not None]
    c1 = {d["qid"]: d for d in jl("runs/arm600-c1-k8/questions.jsonl")}
    rows = [r for r in rows if r["qid"] in c1]
    if not rows:
        print(json.dumps({"n": 0, "note": "no rows with mean_logprob"}, ensure_ascii=False)); return
    y = np.array([0 if c1[r["qid"]].get("correct") is True else 1 for r in rows])
    ml = np.array([r["mean_logprob"] for r in rows], dtype=float)
    fl = np.array([r["first_logprob"] for r in rows if r.get("first_logprob") is not None], dtype=float)
    out = {"n": len(rows), "auc_mean_logprob": round(float(roc_auc_score(y, ml)), 3) if len(set(y)) > 1 else None}
    if len(fl) == len(rows) and len(set(y)) > 1:
        out["auc_first_logprob"] = round(float(roc_auc_score(y, fl)), 3)
    print(json.dumps(out, ensure_ascii=False, indent=1))
    (ROOT / "runs/analysis/probe_cloud_logprob_eval.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()