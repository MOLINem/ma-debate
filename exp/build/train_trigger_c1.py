"""用 C1 的 600 题 × 8 样本训练「是否需要讨论」的触发判别器（C3 的前置）。

标签：该题 C1 的多数投票是否正确（correct is not True → 1 = 需要帮助）。
特征（不看 gold）：投票一致性/熵/平票、None 票比例、前 4 槽一致度、wtok 均值/方差、
题型/来源 one-hot、题干长度、有无选项。
模型：标准化 + L2 逻辑回归（scipy L-BFGS），5 折交叉验证。
输出：runs/train_trigger_c1/{model.json, cv_report.json, calibration.csv}

用法：python exp/build/train_trigger_c1.py
"""
from __future__ import annotations

import json
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

RUN = ROOT / "runs" / "arm600-c1-k8"
OUT = ROOT / "runs" / "train_trigger_c1"
QID_TO_SOURCE = ""


def load_jsonl(p: Path):
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


def build_features():
    qs = {d["qid"]: d for d in load_jsonl(RUN / "questions.jsonl")}
    bank = {d["qid"]: d for d in load_jsonl(ROOT / "data" / "questions.jsonl")}
    by_q = defaultdict(list)
    for s in load_jsonl(RUN / "samples.jsonl"):
        by_q[s["qid"]].append(s)

    rows, names = [], None
    for qid, q in qs.items():
        ss = sorted(by_q.get(qid, []), key=lambda x: x.get("slot", 0))
        ans = [str(s.get("extracted")) if s.get("extracted") is not None else None for s in ss]
        valid = [a for a in ans if a is not None]
        n = len(ss) or 1
        cnt = Counter(valid)
        nv = len(valid)
        top = cnt.most_common()
        top1 = top[0][1] if top else 0
        top2 = top[1][1] if len(top) > 1 else 0
        ent = 0.0
        if nv:
            for c in cnt.values():
                p = c / nv
                ent -= p * math.log(p)
            ent /= math.log(max(2, nv))
        first4 = [a for a in ans[:4] if a is not None]
        f4_share = (Counter(first4).most_common(1)[0][1] / len(first4)) if first4 else 0.0
        w = [float(s.get("wtok") or 0.0) for s in ss]
        b = bank.get(qid, {})
        src = qid.split(":")[0]
        at = q.get("answer_type") or "numeric"
        f = {
            "max_share": top1 / nv if nv else 0.0,
            "top2_gap": (top1 - top2) / nv if nv else 0.0,
            "n_classes": float(len(cnt)),
            "entropy": ent,
            "frac_none": 1.0 - nv / n,
            "tie": 1.0 if q.get("tie") else 0.0,
            "first4_share": f4_share,
            "wtok_mean": float(np.mean(w)) if w else 0.0,
            "wtok_std": float(np.std(w)) if w else 0.0,
            "qlen": float(len(b.get("question") or "")),
            "has_choices": 1.0 if (b.get("choices") or []) else 0.0,
            "at_choice": 1.0 if at == "choice" else 0.0,
            "at_numeric": 1.0 if at == "numeric" else 0.0,
            "at_symbolic": 1.0 if at == "symbolic" else 0.0,
            "src_ceval": 1.0 if src == "ceval" else 0.0,
            "src_math500": 1.0 if src == "math500" else 0.0,
            "src_mmlupro": 1.0 if src == "mmlupro" else 0.0,
            "src_theoremqa": 1.0 if src == "theoremqa" else 0.0,
        }
        if names is None:
            names = list(f.keys())
        rows.append((qid, [f[k] for k in names], 0.0 if q.get("correct") is True else 1.0,
                     q.get("correct") is True))
    return names, rows


def fit_logreg(X, y, l2=1.0, iters=300):
    from scipy.optimize import minimize
    mu, sd = X.mean(0), X.std(0) + 1e-9
    Xs = (X - mu) / sd
    Xb = np.hstack([np.ones((len(X), 1)), Xs])
    w0 = np.zeros(Xb.shape[1])

    def loss(w):
        z = Xb @ w
        p = 1 / (1 + np.exp(-z))
        lp = -(y * np.log(np.clip(p, 1e-9, 1)) + (1 - y) * np.log(np.clip(1 - p, 1e-9, 1))).mean()
        reg = l2 / (2 * len(X)) * (w[1:] ** 2).sum()
        return lp + reg

    res = minimize(loss, w0, method="L-BFGS-B", options={"maxiter": iters})
    return res.x, mu, sd


def predict(w, mu, sd, X):
    Xs = (X - mu) / sd
    Xb = np.hstack([np.ones((len(X), 1)), Xs])
    return 1 / (1 + np.exp(-(Xb @ w)))


def auc(y, p):
    order = np.argsort(p)
    y = y[order]
    n1 = y.sum(); n0 = len(y) - n1
    if n1 == 0 or n0 == 0:
        return float("nan")
    ranks = np.arange(1, len(y) + 1)
    return float((ranks[y == 1].sum() - n1 * (n1 + 1) / 2) / (n1 * n0))


def main():
    names, rows = build_features()
    X = np.array([r[1] for r in rows], dtype=float)
    y = np.array([r[2] for r in rows], dtype=float)
    qids = [r[0] for r in rows]
    n = len(X)
    idx = np.arange(n)
    rng = np.random.RandomState(20261228)
    rng.shuffle(idx)
    folds = np.array_split(idx, 5)
    oof = np.zeros(n)
    for k in range(5):
        te = folds[k]
        tr = np.concatenate([folds[j] for j in range(5) if j != k])
        w, mu, sd = fit_logreg(X[tr], y[tr])
        oof[te] = predict(w, mu, sd, X[te])
    rep = {
        "n": int(n), "base_rate_wrong": float(y.mean()),
        "auc_oof": auc(y, oof),
        "brier": float(((oof - y) ** 2).mean()),
        "features": names,
    }
    print(json.dumps(rep, ensure_ascii=False, indent=1))

    # 触发阈值表
    table = []
    for tau in (0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8):
        trig = oof >= tau
        table.append({"tau": tau, "trigger_rate": float(trig.mean()),
                      "precision_wrong": float(y[trig].mean()) if trig.any() else None,
                      "recall_wrong": float(y[trig].sum() / max(1, y.sum()))})
    # 基线规则：任何分歧就触发（max_share<1）
    ms = X[:, names.index("max_share")]
    trig = ms < 1.0
    table.append({"tau": "rule:max_share<1", "trigger_rate": float(trig.mean()),
                  "precision_wrong": float(y[trig].mean()) if trig.any() else None,
                  "recall_wrong": float(y[trig].sum() / max(1, y.sum()))})
    rep["threshold_table"] = table
    print(json.dumps(table, ensure_ascii=False, indent=1))

    w, mu, sd = fit_logreg(X, y)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "model.json").write_text(json.dumps({
        "feature_names": names, "mean": mu.tolist(), "sd": sd.tolist(),
        "weights": w.tolist(), "note": "logistic regression, L2=1.0, standardized",
        "trained_on": "runs/arm600-c1-k8", "n": int(n)}, ensure_ascii=False, indent=1),
        encoding="utf-8")
    (OUT / "cv_report.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
    with (OUT / "oof.csv").open("w", encoding="utf-8") as f:
        f.write("qid,p_wrong,wrong\n")
        for q, p, yy in zip(qids, oof, y):
            f.write(f"{q},{p:.6f},{int(yy)}\n")
    print("saved ->", OUT)


if __name__ == "__main__":
    main()