"""语义熵（semantic entropy）门控评估：用等价类聚类的熵，检验其 AUC。

数据：C1 的 8 次采样（600 题）；4b 的 5 次采样（consensus，600 题）。
用法：python exp\analyze\semantic_entropy_eval.py
输出：runs\analysis\semantic_entropy_eval.json
"""
from __future__ import annotations

import collections
import json
import math
import sys
from pathlib import Path

import numpy as np
from sklearn.metrics import roc_auc_score

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def jl(p):
    return [json.loads(l) for l in (ROOT / p).read_text(encoding="utf-8").splitlines() if l.strip()]


def se(answers):
    """语义熵：按归一化答案聚类；返回 H, 归一化 H, 最大类占比, 类数。"""
    v = [str(a) for a in answers if a is not None]
    if not v:
        return 0.0, 0.0, 0.0, 0
    cnt = collections.Counter(v)
    k = len(cnt)
    H = -sum((c / len(v)) * math.log(c / len(v)) for c in cnt.values())
    Hn = H / math.log(max(2, k))
    return H, Hn, cnt.most_common(1)[0][1] / len(v), k


def main():
    c1 = {d["qid"]: d for d in jl("runs/arm600-c1-k8/questions.jsonl")}
    smp = collections.defaultdict(list)
    for d in jl("runs/arm600-c1-k8/samples.jsonl"):
        smp[d["qid"]].append(d)
    cons = collections.defaultdict(list)
    for d in jl("runs/probe4b_signals/consensus.jsonl"):
        cons[d["qid"]].append(d)
    ks = sorted(c1)
    out = {"n": len(ks)}

    # C1 的 8 次采样 —— 预测 C1 自己错
    a = np.array([se([s.get("extracted") for s in sorted(smp[q], key=lambda x: x.get("slot", 0))]) for q in ks])
    y = np.array([0 if c1[q].get("correct") is True else 1 for q in ks])
    out["c1_8samples"] = {"auc_H": round(float(roc_auc_score(y, a[:, 0])), 3),
                          "auc_H_norm": round(float(roc_auc_score(y, a[:, 1])), 3),
                          "auc_maxshare_inv": round(float(roc_auc_score(y, -a[:, 2])), 3),
                          "auc_k": round(float(roc_auc_score(y, a[:, 3])), 3)}
    # 4b 的 5 次采样 —— 预测 4b 自己错（baseline 的 correct）
    b4 = {d["qid"]: d for d in jl("runs/probe4b_baseline/results.jsonl")}
    yb = []
    ab = []
    for q in ks:
        rs = cons.get(q, [])
        if not rs:
            continue
        yb.append(0 if b4[q].get("correct") is True else 1)
        ab.append(se([r.get("norm_answer") for r in rs]))
    ab = np.array(ab); yb = np.array(yb)
    out["b4_5samples"] = {"n": int(len(yb)),
                          "auc_H": round(float(roc_auc_score(yb, ab[:, 0])), 3),
                          "auc_H_norm": round(float(roc_auc_score(yb, ab[:, 1])), 3),
                          "auc_maxshare_inv": round(float(roc_auc_score(yb, -ab[:, 2])), 3),
                          "auc_k": round(float(roc_auc_score(yb, ab[:, 3])), 3)}
    # 4b 的语义熵 预测 C1 错
    out["b4_se_vs_c1wrong"] = {"auc_H": round(float(roc_auc_score(y, ab[:, 0])), 3) if len(ab) == len(y) else None}
    print(json.dumps(out, ensure_ascii=False, indent=1))
    (ROOT / "runs/analysis/semantic_entropy_eval.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()