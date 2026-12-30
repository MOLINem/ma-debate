"""新池 4b 错题聚类 + 每簇抽 20 题供人工看「是否真实能力不足」。

用法：
  python exp\analyze\newpool_wrong_cluster_sample.py --dry-run
  python exp\analyze\newpool_wrong_cluster_sample.py
输出：
  runs\analysis\newpool_wrong_clusters.json   簇概览（size/top words/source/代表题）
  runs\analysis\newpool_wrong_review.csv      抽样 20/簇（最后一列 verdict 留空，人工填 是/否/不确定）
  runs\analysis\newpool_wrong_review.md       同上，便于阅读
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import jieba
from sklearn.cluster import AgglomerativeClustering
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

STOP = set("""的 了 是 在 和 与 及 或 等 中 对 于 为 以 其 之 而 且 并 也 都 就 被 把 从 到 上 下 内 外 有 无 不 未
这个 那个 这些 那些 一个 一些 一种 以下 下列 哪 哪些 哪项 哪一项 哪一个是 下面 如下 关于 根据 按照 依据
下列 下列哪个 以下哪个 选项 正确 错误 不正确 的是 应为 应该 属于 包括 不包括 不是 可 能 会
如果 那么 则 即 也就是说 称 称为 某 年 月 日 时 该 此 这 那 所 者 的话 以及 并且 或者""".split())
PUNCT = re.compile(r"^[\W_]+$"); NUM = re.compile(r"^\d+(\.\d+)?%?$")


def jl(p):
    out = []
    for l in Path(p).read_text(encoding="utf-8").split("\n"):
        l = l.rstrip("\r")
        if l.strip():
            out.append(json.loads(l))
    return out


def tok(s):
    ws = []
    for w in jieba.lcut(str(s or "")):
        w = w.strip()
        if not w or PUNCT.match(w) or NUM.match(w) or w in STOP:
            continue
        ws.append(w)
    return " ".join(ws)


def doc_of(row, bank):
    g = bank.get(row["qid"], {})
    q = g.get("question") or ""
    ch = g.get("choices") or []
    return q + "\n" + " ".join(str(c) for c in ch)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--in", dest="inp", default="runs/probe4b_newpool/results_a_rejudged.jsonl")
    ap.add_argument("--pool", default="data/sets/new_pool_5600.jsonl")
    ap.add_argument("--k", type=int, default=12)
    ap.add_argument("--per-cluster", type=int, default=20)
    ap.add_argument("--seed", type=int, default=20261231)
    ap.add_argument("--out", default="runs/analysis/newpool_wrong_review.csv")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    if a.out.endswith(".csv"):
        a.out = a.out[:-4]
    rows = jl(ROOT / a.inp)
    bank = {r["qid"]: r for r in jl(ROOT / a.pool)}
    wrong = [r for r in rows if r.get("correct") is not True]
    print("all", len(rows), "wrong(incl None)", len(wrong))

    docs = [tok(doc_of(r, bank)) for r in wrong]
    vec = TfidfVectorizer(tokenizer=str.split, token_pattern=None, lowercase=False, min_df=2)
    X = vec.fit_transform(docs)
    sim = cosine_similarity(X)
    dist = np.clip(1 - sim, 0, None); np.fill_diagonal(dist, 0)
    print("vocab", X.shape[1], "n_wrong", len(wrong))

    best = None
    for k in range(4, 17):
        lab = AgglomerativeClustering(n_clusters=k, metric="precomputed", linkage="average").fit(dist).labels_
        from sklearn.metrics import silhouette_score
        try:
            s = silhouette_score(dist, lab, metric="precomputed")
        except Exception:
            s = -1
        print(f"  k={k:2d} sil={s:.3f} sizes={sorted(Counter(lab).values(), reverse=True)[:6]}")
        if best is None or s > best[1]:
            best = (k, s, lab)
    k = a.k if a.k else best[0]
    lab = AgglomerativeClustering(n_clusters=k, metric="precomputed", linkage="average").fit(dist).labels_
    print("use k =", k)

    rng = np.random.default_rng(a.seed)
    clusters = []
    review = []
    for c in range(k):
        idx = [i for i in range(len(wrong)) if lab[i] == c]
        qids = [wrong[i]["qid"] for i in idx]
        df = Counter()
        for i in idx:
            df.update(set(docs[i].split()))
        top = [w for w, _ in df.most_common(12)]
        src = Counter(wrong[i]["source"] for i in idx)
        take = min(a.per_cluster, len(idx))
        pick = rng.choice(idx, size=take, replace=False) if take else []
        reps = [wrong[i]["qid"] for i in pick]
        clusters.append({"cluster": c, "n": len(idx), "sources": dict(src), "top_words": top,
                         "sampled": reps})
        for i in pick:
            r = wrong[i]; g = bank.get(r["qid"], {})
            review.append({"cluster": c, "qid": r["qid"], "source": r.get("source"),
                           "answer_type": r.get("answer_type"), "gold": r.get("gold"),
                           "model_answer": r.get("answer"), "correct": r.get("correct"),
                           "reason": r.get("reason"),
                           "question": (g.get("question") or "").replace("\n", " ")[:400],
                           "choices": " | ".join(str(x) for x in (g.get("choices") or []))[:400],
                           "verdict": "", "note": ""})
    out = {"n_wrong": len(wrong), "k": k, "silhouette": round(float(best[1]), 3) if best else None,
           "clusters": clusters, "n_review_rows": len(review)}
    if a.dry_run:
        print("dry-run: clusters", [(c["cluster"], c["n"]) for c in clusters][:20])
        print("would write", a.out + ".csv/.md/.json", "rows", len(review))
        return
    (ROOT / (a.out + "_clusters.json")).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")

    cp = ROOT / (a.out + ".csv")
    cp.parent.mkdir(parents=True, exist_ok=True)
    with cp.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(review[0].keys()))
        w.writeheader(); w.writerows(review)

    lines = [f"# 4b 错题聚类抽样（k={k}, n_wrong={len(wrong)}）", ""]
    for c in clusters:
        lines.append(f"## 簇 {c['cluster']}（n={c['n']}） sources={c['sources']}")
        lines.append(f"top words: {', '.join(c['top_words'][:10])}")
        rows_in = [r for r in review if r["cluster"] == c["cluster"]]
        for r in rows_in[:20]:
            lines.append(f"- [{r['qid']}] gold={r['gold']} 答={r['model_answer']} correct={r['correct']} | {r['question'][:120]}")
        lines.append("")
    (ROOT / (a.out + ".md")).write_text("\n".join(lines), encoding="utf-8")
    print("saved", a.out, "rows", len(review))
    if a.dry_run:
        return


if __name__ == "__main__":
    main()