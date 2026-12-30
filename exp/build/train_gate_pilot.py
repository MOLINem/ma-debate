"""用现有初步数据训练「是否需要升级/讨论」的判别器（C2 没到之前先用三档数据）。

数据：C1（600 题 × 8 样本，含逐样本明细）+ 4b baseline（600）+ 异质云AI（600，只作标签源）
      + 35b baseline（30，可选）。
特征（不看 gold）：
   C1 的 8 票统计：max_share / top2_gap / n_classes / entropy / frac_none / tie / first4_share
   wtok 统计、题干长度、有无选项、题型 one-hot、来源 one-hot
   4b 侧：status_ok / conf_high / 与 C1 多数答案是否一致（无 gold）
标签（--label）：
   c1_wrong           : C1 多数投票不对（可判/不可判都算 1）
   escalate_tianxi    : C1 不对 且 异质云AI 对（升级到异质云AI能救）
   escalate_4b        : C1 不对 且 4b 对
   c2_fix             : C1 不对 且 C2 对（要等 C2 数据，给了 --c2 才可用）
输出：runs/train_gate_pilot/{model.json, cv_report.json, oof.csv}

用法：
  python exp/build/train_gate_pilot.py
  python exp/build/train_gate_pilot.py --label escalate_tianxi
  python exp/build/train_gate_pilot.py --label c2_fix --c2 runs/arm600-c2-k8
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def jl(p: Path):
    if not p.exists():
        return []
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--c1", default="runs/arm600-c1-k8")
    ap.add_argument("--b4", default="runs/probe4b_baseline/results.jsonl")
    ap.add_argument("--tianxi", default="runs/probe_tianxi/results.jsonl")
    ap.add_argument("--b35", default="runs/probe35b_baseline/results.jsonl")
    ap.add_argument("--c2", default="")
    ap.add_argument("--label", default="c1_wrong",
                    choices=["c1_wrong", "escalate_tianxi", "escalate_4b", "c2_fix",
                               "c2_changes", "c2_harm"])
    ap.add_argument("--out", default="runs/_archive_early_gates/train_gate_pilot")
    ap.add_argument("--l2", type=float, default=1.0)
    ap.add_argument("--seed", type=int, default=20261228)
    a = ap.parse_args()

    c1q = {d["qid"]: d for d in jl(ROOT / a.c1 / "questions.jsonl")}
    samples = defaultdict(list)
    for s in jl(ROOT / a.c1 / "samples.jsonl"):
        samples[s["qid"]].append(s)
    bank = {d["qid"]: d for d in jl(ROOT / "data" / "questions.jsonl")}
    b4 = {d["qid"]: d for d in jl(ROOT / a.b4)}
    tx = {d["qid"]: d for d in jl(ROOT / a.tianxi)}
    b35 = {d["qid"]: d for d in jl(ROOT / a.b35)}
    c2 = {d["qid"]: d for d in jl(ROOT / a.c2 / "questions.jsonl")} if a.c2 else {}

    def agree(a1, a2):
        if a1 is None or a2 is None:
            return 0.0
        return 1.0 if str(a1).strip().lower() == str(a2).strip().lower() else 0.0

    feats, names, ys, qids = [], None, [], []
    for qid, q in c1q.items():
        if a.label in ("escalate_tianxi", "escalate_4b") and qid not in (tx if a.label.endswith("tianxi") else b4):
            continue
        if a.label in ("c2_fix", "c2_changes", "c2_harm") and qid not in c2:
            continue
        ss = sorted(samples.get(qid, []), key=lambda x: x.get("slot", 0))
        ans = [str(s.get("extracted")) if s.get("extracted") is not None else None for s in ss]
        valid = [x for x in ans if x is not None]
        n = len(ss) or 1
        cnt = Counter(valid); nv = len(valid)
        top = cnt.most_common()
        top1 = top[0][1] if top else 0
        top2 = top[1][1] if len(top) > 1 else 0
        ent = 0.0
        if nv:
            for c in cnt.values():
                p = c / nv
                ent -= p * math.log(p)
            ent /= math.log(max(2, nv))
        f4 = [x for x in ans[:4] if x is not None]
        f4s = (Counter(f4).most_common(1)[0][1] / len(f4)) if f4 else 0.0
        w = [float(s.get("wtok") or 0) for s in ss]
        b = bank.get(qid, {})
        src = qid.split(":")[0]
        at = q.get("answer_type") or "numeric"
        c1maj = q.get("final_answer")
        r4 = b4.get(qid, {})
        f = {
            "max_share": top1 / nv if nv else 0.0,
            "top2_gap": (top1 - top2) / nv if nv else 0.0,
            "n_classes": float(len(cnt)),
            "entropy": ent,
            "frac_none": 1.0 - nv / n,
            "tie": 1.0 if q.get("tie") else 0.0,
            "first4_share": f4s,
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
            "b4_ok": 1.0 if r4.get("status") == "ok" else 0.0,
            "b4_conf_high": 1.0 if str(r4.get("conf")).lower() == "high" else 0.0,
            "b4_agrees_c1": agree(r4.get("norm_answer"), c1maj),
        }
        if b35:
            r35 = b35.get(qid, {})
            f["b35_seen"] = 1.0 if r35 else 0.0
            f["b35_agrees_c1"] = agree(r35.get("norm_answer"), c1maj)
        if names is None:
            names = list(f.keys())
        feats.append([f[k] for k in names])

        if a.label == "c1_wrong":
            y = 0.0 if q.get("correct") is True else 1.0
        elif a.label == "escalate_tianxi":
            y = 1.0 if (q.get("correct") is not True and tx[qid].get("correct") is True) else 0.0
        elif a.label == "escalate_4b":
            y = 1.0 if (q.get("correct") is not True and b4[qid].get("correct") is True) else 0.0
        elif a.label == "c2_fix":
            y = 1.0 if (q.get("correct") is not True and c2[qid].get("correct") is True) else 0.0
        elif a.label == "c2_changes":
            y = 1.0 if ((q.get("correct") is True) != (c2[qid].get("correct") is True)) else 0.0
        else:  # c2_harm：C1 对、C2 不对（辩论帮了倒忙）
            y = 1.0 if (q.get("correct") is True and c2[qid].get("correct") is not True) else 0.0
        ys.append(y); qids.append(qid)

    X = np.array(feats, dtype=float); y = np.array(ys, dtype=float)
    n = len(X)
    if n == 0:
        raise SystemExit("no rows: check --label / input files")

    def fit(X_, y_, l2):
        from scipy.optimize import minimize
        mu, sd = X_.mean(0), X_.std(0) + 1e-9
        Xs = (X_ - mu) / sd
        Xb = np.hstack([np.ones((len(X_), 1)), Xs])
        def loss(w):
            z = Xb @ w
            p = 1 / (1 + np.exp(-z))
            return (-(y_ * np.log(np.clip(p, 1e-9, 1)) + (1 - y_) * np.log(np.clip(1 - p, 1e-9, 1))).mean()
                    + l2 / (2 * len(X_)) * (w[1:] ** 2).sum())
        r = minimize(loss, np.zeros(Xb.shape[1]), method="L-BFGS-B", options={"maxiter": 300})
        return r.x, mu, sd

    def pred(w, mu, sd, X_):
        Xs = (X_ - mu) / sd
        Xb = np.hstack([np.ones((len(X_), 1)), Xs])
        return 1 / (1 + np.exp(-(Xb @ w)))

    def auc(yy, pp):
        o = np.argsort(pp); yy = yy[o]
        n1 = yy.sum(); n0 = len(yy) - n1
        if n1 == 0 or n0 == 0:
            return float("nan")
        ranks = np.arange(1, len(yy) + 1)
        return float((ranks[yy == 1].sum() - n1 * (n1 + 1) / 2) / (n1 * n0))

    rng = np.random.RandomState(a.seed)
    idx = np.arange(n); rng.shuffle(idx)
    folds = np.array_split(idx, 5)
    oof = np.zeros(n)
    for k in range(5):
        te = folds[k]
        tr = np.concatenate([folds[j] for j in range(5) if j != k])
        if y[tr].sum() == 0 or y[tr].sum() == len(tr):
            oof[te] = y[tr].mean() if len(tr) else 0.0
            continue
        w, mu, sd = fit(X[tr], y[tr], a.l2)
        oof[te] = pred(w, mu, sd, X[te])

    rep = {"label": a.label, "n": int(n), "base_rate": float(y.mean()),
           "auc_oof": auc(y, oof), "brier": float(((oof - y) ** 2).mean()),
           "features": names}
    table = []
    for tau in (0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8):
        t = oof >= tau
        table.append({"tau": tau, "rate": float(t.mean()),
                      "precision": float(y[t].mean()) if t.any() else None,
                      "recall": float(y[t].sum() / max(1, y.sum()))})
    # 简单规则基线
    ms = X[:, names.index("max_share")]
    t = ms < 1.0
    table.append({"tau": "rule:disagree(max_share<1)", "rate": float(t.mean()),
                  "precision": float(y[t].mean()) if t.any() else None,
                  "recall": float(y[t].sum() / max(1, y.sum()))})
    if b4:
        t = X[:, names.index("b4_agrees_c1")] < 0.5
        table.append({"tau": "rule:4b_disagrees_c1", "rate": float(t.mean()),
                      "precision": float(y[t].mean()) if t.any() else None,
                      "recall": float(y[t].sum() / max(1, y.sum()))})
    rep["threshold_table"] = table

    out = ROOT / a.out
    out.mkdir(parents=True, exist_ok=True)
    (out / "cv_report.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
    (out / "oof.csv").write_text("qid,p,label\n" + "\n".join(
        f"{q},{p:.6f},{int(t)}" for q, p, t in zip(qids, oof, y)) + "\n", encoding="utf-8")
    w, mu, sd = fit(X, y, a.l2)
    (out / "model.json").write_text(json.dumps({
        "label": a.label, "feature_names": names, "mean": mu.tolist(), "sd": sd.tolist(),
        "weights": w.tolist(), "n": int(n), "l2": a.l2}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: rep[k] for k in ("label", "n", "base_rate", "auc_oof", "brier")},
                     ensure_ascii=False, indent=1))
    for r in table:
        print(r)
    print("saved ->", out)


if __name__ == "__main__":
    main()