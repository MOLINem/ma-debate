"""评估 4b 扰动一致性（选项打乱后答案是否不变）：一致=稳定。AUC vs C1 错 + 策略。

用法：python exp\analyze\probe4b_perturb_eval.py
输出：runs\analysis\probe4b_perturb_eval.json
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def jl(p):
    return [json.loads(l) for l in (ROOT / p).read_text(encoding="utf-8").splitlines() if l.strip()]


def auc(score, y):
    score = np.asarray(score, float); y = np.asarray(y)
    pos = y == 1; neg = ~pos
    if pos.sum() == 0 or neg.sum() == 0:
        return None
    a = score[pos][:, None]; b = score[neg][None, :]
    m = a > b; e = a == b
    return round(float((m.sum() + 0.5 * e.sum()) / m.size), 3)


def main():
    rows = [r for r in jl("runs/probe4b_perturb/results.jsonl") if r.get("same") is not None]
    c1 = {d["qid"]: d for d in jl("runs/arm600-c1-k8/questions.jsonl")}
    rows = [r for r in rows if r["qid"] in c1]
    n = len(rows)
    y = np.array([0 if c1[r["qid"]].get("correct") is True else 1 for r in rows])
    same = np.array([1.0 if r["same"] else 0.0 for r in rows])
    out = {"n": n, "same_rate": round(float(same.mean()), 3),
           "auc_same_vs_c1wrong": auc(same, y)}
    # 用「不一致→触发 C2」当门控
    ok1 = 1 - y
    ok2 = np.array([1.0 if c1[r["qid"]].get("correct") is True else 0.0 for r in rows])
    out["note"] = "C2 correctness not loaded here (仅给 AUC 与一致率)"
    print(json.dumps(out, ensure_ascii=False, indent=1))
    (ROOT / "runs/analysis/probe4b_perturb_eval.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()