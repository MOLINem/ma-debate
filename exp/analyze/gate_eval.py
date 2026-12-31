"""门控策略评估：对任意后端的 oof.csv 算「触发→用 C2，否则 C1」的收益 + 显著性 + CI + token 成本。

用法：
  python exp\analyze\gate_eval.py --oof runs\gate_text\oof.csv
  python exp\analyze\gate_eval.py --oof runs\gate_text_attn\oof.csv --prob "p_难,p_异常"
概率列可取：p_难、p_异常、p_难+p_异常 或 1-p_简单（默认 1-p_简单）。
输出：runs\analysis\gate_eval_<name>.json 并打印表。
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def jl(p):
    return [json.loads(l) for l in Path(p).read_text(encoding="utf-8").splitlines() if l.strip()]


def mcnemar(b, c):
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    return min(1.0, 2 * sum(math.comb(n, i) * 0.5 ** n for i in range(k + 1)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--oof", default="runs/gate_text/oof.csv")
    ap.add_argument("--prob", default="", help="逗号分隔的列名相加；空=1-p_简单")
    ap.add_argument("--seeds", type=int, default=10000)
    ap.add_argument("--out", default="")
    a = ap.parse_args()

    import csv
    rows = list(csv.DictReader((ROOT / a.oof).open(encoding="utf-8")))
    qids = [r["qid"] for r in rows]
    c2q = {d["qid"]: d for d in jl(ROOT / "runs" / "arm600-c2-k8" / "questions.jsonl")}
    if "ok_c1" in rows[0]:
        ok1 = np.array([int(r["ok_c1"]) for r in rows], dtype=float)
        ok2 = np.array([int(r["ok_c2"]) for r in rows], dtype=float)
        p = (sum(np.array([float(r[c.strip()]) for r in rows]) for c in a.prob.split(",")) if a.prob
             else 1.0 - np.array([float(r["p_简单"]) for r in rows]))
    else:
        # 行为特征门控的 oof.csv：qid,p,label (label=1 表示 c1_wrong)
        ok1 = 1.0 - np.array([int(r["label"]) for r in rows], dtype=float)
        ok2 = np.array([1.0 if c2q[q].get("correct") is True else 0.0 for q in qids])
        p = np.array([float(r["p"]) for r in rows])
    # 可选 token 成本
    c1q = {d["qid"]: d for d in jl(ROOT / "runs" / "arm600-c1-k8" / "questions.jsonl")}
    c2q = {d["qid"]: d for d in jl(ROOT / "runs" / "arm600-c2-k8" / "questions.jsonl")}
    w1 = np.array([float(c1q[q].get("wtok") or 0) for q in qids])
    w2 = np.array([float(c2q[q].get("wtok") or 0) for q in qids])

    rng = np.random.default_rng(20261229)
    idx = rng.integers(0, len(qids), size=(a.seeds, len(qids)))
    base = ok1.mean()
    out = {"oof": a.oof, "n": len(qids), "acc_c1": round(float(base), 4), "acc_c2": round(float(ok2.mean()), 4),
           "thresholds": []}
    for tau in (0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9):
        trig = p >= tau
        if trig.sum() == 0:
            continue
        used = np.where(trig, ok2, ok1)
        acc = used.mean()
        b = int(((ok1 == 1) & (used == 0)).sum())
        c = int(((ok1 == 0) & (used == 1)).sum())
        bs = used[idx].mean(1) - ok1[idx].mean(1)
        lo, hi = np.percentile(bs, [2.5, 97.5])
        out["thresholds"].append({
            "tau": tau, "trigger_rate": round(float(trig.mean()), 3),
            "prec_wrong": round(float((1 - ok1)[trig].mean()), 3),
            "hybrid_acc": round(float(acc), 4),
            "delta_pt": round(float(acc - base) * 100, 2),
            "ci95_pt": [round(float(lo) * 100, 2), round(float(hi) * 100, 2)],
            "mcnemar_p": round(float(mcnemar(b, c)), 4), "b": b, "c": c,
            "token_overhead_pct": round(float(((w1[~trig].sum() + w2[trig].sum()) / w1.sum() - 1) * 100), 1)})
    # 基线：oracle（C1 错 → 用 C2；完美门控的上限）
    used = np.where(ok1 == 0, ok2, ok1)
    out["oracle_c1wrong"] = {"acc": round(float(used.mean()), 4),
                                "delta_pt": round(float(used.mean() - base) * 100, 2)}
    txt = json.dumps(out, ensure_ascii=False, indent=1)
    print(txt)
    outp = ROOT / (a.out or (Path("runs") / "analysis" / ("gate_eval_" + Path(a.oof).parent.name + ".json")))
    outp.parent.mkdir(parents=True, exist_ok=True)
    outp.write_text(txt, encoding="utf-8")
    print("saved ->", outp)


if __name__ == "__main__":
    main()