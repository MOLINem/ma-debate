"""类型 MLP：用全题库训练「题目类型」分类器，17 条 topk 当输入去找同类题。

用法：
  python exp\analyze\train_type_mlp.py                    # 默认池 data/sets/new_pool_5600.jsonl
  python exp\analyze\train_type_mlp.py --pool data/new_pool.jsonl   # 用 47590 全量池
  python exp\analyze\train_type_mlp.py --label-col source            # 只用 source 当类型
输出：
  runs\analysis\type_mlp_report.json           类型分类准确率 / macro-F1
  runs\analysis\type_mlp_same_type_candidates.csv   17 条 topk 的同类候选（按隐层余弦相似度）
"""
from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from pathlib import Path

import numpy as np
from sklearn.decomposition import TruncatedSVD
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import accuracy_score, classification_report, f1_score
from sklearn.model_selection import train_test_split
from sklearn.neural_network import MLPClassifier
from sklearn.preprocessing import LabelEncoder, StandardScaler

ROOT = Path(__file__).resolve().parents[2]


def jl(p):
    out = []
    for l in Path(p).read_text(encoding="utf-8").split("\n"):
        l = l.rstrip("\r")
        if l.strip():
            out.append(json.loads(l))
    return out


def hidden(clf, X):
    """取最后一个隐层的激活。"""
    h = X
    for i in range(len(clf.coefs_) - 1):
        h = h @ clf.coefs_[i] + clf.intercepts_[i]
        h = np.maximum(h, 0)
    return h


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pool", default="data/sets/new_pool_5600.jsonl")
    ap.add_argument("--label-col", default="type16", choices=["type16", "source", "answer_type"],
                    help="type16 = source|answer_type（默认）")
    ap.add_argument("--seeds-csv", default="runs/analysis/newpool_wrong_group_review.csv")
    ap.add_argument("--out", default="runs/analysis/type_mlp_same_type_candidates.csv")
    ap.add_argument("--topk", type=int, default=20)
    ap.add_argument("--seed", type=int, default=20261231)
    a = ap.parse_args()

    pool = jl(ROOT / a.pool)
    # 去重（与旧池重叠已在抽样时处理；这里只保证同题不重）
    texts = [((r.get("question") or "") + " " + " ".join(str(x) for x in (r.get("choices") or []))) for r in pool]
    if a.label_col == "type16":
        labels = [f"{r.get('source')}|{r.get('answer_type')}" for r in pool]
    else:
        labels = [str(r.get(a.label_col)) for r in pool]
    print("pool", len(pool), "types", len(set(labels)), Counter(labels).most_common(5))

    vec = TfidfVectorizer(analyzer="char", ngram_range=(1, 3), min_df=3, max_features=80000)
    Xs = vec.fit_transform(texts)
    svd = TruncatedSVD(n_components=128, random_state=a.seed)
    X = StandardScaler().fit_transform(svd.fit_transform(Xs))
    print("features", X.shape)

    le = LabelEncoder().fit(labels)
    y = le.transform(labels)

    Xtr, Xte, ytr, yte = train_test_split(X, y, test_size=0.2, random_state=a.seed, stratify=y)
    clf = MLPClassifier(hidden_layer_sizes=(128, 64), alpha=1e-3, max_iter=400,
                        early_stopping=True, n_iter_no_change=15, random_state=a.seed)
    clf.fit(Xtr, ytr)
    p = clf.predict(Xte)
    rep = {"pool": a.pool, "n": len(pool), "label_col": a.label_col,
           "n_classes": int(len(le.classes_)),
           "acc": round(float(accuracy_score(yte, p)), 3),
           "macro_f1": round(float(f1_score(yte, p, average="macro")), 3),
           "classes": list(map(str, le.classes_))}
    print(json.dumps({k: v for k, v in rep.items() if k != "classes"}, ensure_ascii=False))
    (ROOT / "runs/analysis/type_mlp_report.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")

    # ---- 用 17 条 topk 当输入，找同类（隐层余弦） ----
    seeds = [r["qid"] for r in csv.DictReader((ROOT / a.seeds_csv).open(encoding="utf-8"))
             if r.get("verdict") == "topk"]
    print("seed topk:", len(seeds))
    q2i = {r["qid"]: i for i, r in enumerate(pool)}
    H = hidden(clf, X)
    Hn = H / (np.linalg.norm(H, axis=1, keepdims=True) + 1e-9)
    # 只允许同「预测类型」的候选（预测类别取 argmax）
    pred_cls = clf.predict(X)
    rows = []
    for s in seeds:
        if s not in q2i:
            continue
        i = q2i[s]
        same = np.where(pred_cls == pred_cls[i])[0]
        sims = Hn[same] @ Hn[i]
        order = same[np.argsort(-sims)][: a.topk]
        for j in order:
            if j == i:
                continue
            rows.append({"seed_qid": s, "cand_qid": pool[j]["qid"], "sim": round(float(Hn[j] @ Hn[i]), 4),
                         "cand_source": pool[j].get("source"), "cand_type": pool[j].get("answer_type"),
                         "cand_gold": str(pool[j].get("gold"))[:40],
                         "cand_q": (pool[j].get("question") or "")[:120]})
    outp = ROOT / a.out
    if rows:
        with outp.open("w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
        print("candidates", len(rows), "->", outp)
    else:
        print("no seed found in pool")


if __name__ == "__main__":
    main()