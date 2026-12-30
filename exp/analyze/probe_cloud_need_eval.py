"""评估云模型「需不需要多模型投票/讨论」的二值自报（true/false）能不能用：和 C1/C2 结果比。

用法：python exp\analyze\probe_cloud_need_eval.py
输出：runs\analysis\probe_cloud_need_eval.json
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
    p = ROOT / p
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()] if p.exists() else []


def mcnemar(b, c):
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    return min(1.0, 2 * sum(math.comb(n, i) * 0.5 ** n for i in range(k + 1)))


def auc_from_bin(score, y):
    """score 为 0/1；算 AUC（含平局 0.5）。"""
    score = np.asarray(score); y = np.asarray(y)
    pos = y == 1; neg = ~pos
    if pos.sum() == 0 or neg.sum() == 0:
        return None
    a = score[pos][:, None]; b = score[neg][None, :]
    m = a > b; e = a == b
    return float((m.sum() + 0.5 * e.sum()) / m.size)


def main():
    rows = {d["qid"]: d for d in jl("runs/probe_cloud_need/results.jsonl")}
    c1 = {d["qid"]: d for d in jl("runs/arm600-c1-k8/questions.jsonl")}
    c2 = {d["qid"]: d for d in jl("runs/arm600-c2-k8/questions.jsonl")}
    ks = [q for q in rows if q in c1 and q in c2 and rows[q].get("need_debate") is not None]
    n = len(ks)
    nd = np.array([1.0 if rows[q]["need_debate"] else 0.0 for q in ks])
    ok1 = np.array([1.0 if c1[q].get("correct") is True else 0.0 for q in ks])
    ok2 = np.array([1.0 if c2[q].get("correct") is True else 0.0 for q in ks])

    out = {"n": n, "need_true_rate": round(float(nd.mean()), 3),
           "c1_acc": round(float(ok1.mean()), 3), "c2_acc": round(float(ok2.mean()), 3)}
    out["cross_need_x_c1"] = {
        "need1_c1wrong": int(((nd == 1) & (ok1 == 0)).sum()),
        "need1_c1right": int(((nd == 1) & (ok1 == 1)).sum()),
        "need0_c1wrong": int(((nd == 0) & (ok1 == 0)).sum()),
        "need0_c1right": int(((nd == 0) & (ok1 == 1)).sum())}
    # 几个目标
    targets = {"c1_wrong": (1 - ok1), "c2_fix": ((ok1 == 0) & (ok2 == 1)).astype(float),
               "c2_harm": ((ok1 == 1) & (ok2 == 0)).astype(float),
               "c2_changes": (ok1 != ok2).astype(float)}
    out["targets"] = {}
    for nm, y in targets.items():
        out["targets"][nm] = {"base": round(float(y.mean()), 3), "auc_need": auc_from_bin(nd, y)}
    # 如果 need=True 就用 C2，否则 C1
    trig = nd == 1
    used = np.where(trig, ok2, ok1)
    acc = used.mean()
    b = int(((ok1 == 1) & (used == 0)).sum()); c = int(((ok1 == 0) & (used == 1)).sum())
    rng = np.random.default_rng(20261229); idx = rng.integers(0, n, size=(10000, n))
    bs = used[idx].mean(1) - ok1[idx].mean(1); lo, hi = np.percentile(bs, [2.5, 97.5])
    out["policy_need_true_to_c2"] = {
        "trigger_rate": round(float(trig.mean()), 3), "hybrid_acc": round(float(acc), 3),
        "delta_pt": round(float(acc - ok1.mean()) * 100, 2),
        "ci95_pt": [round(float(lo) * 100, 2), round(float(hi) * 100, 2)],
        "mcnemar_p": round(float(mcnemar(b, c)), 4)}
    print(json.dumps(out, ensure_ascii=False, indent=1))
    (ROOT / "runs/analysis/probe_cloud_need_eval.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()