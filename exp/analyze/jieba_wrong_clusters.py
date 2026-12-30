"""C1 错题的簇：jieba 词袋 + TF-IDF + 余弦距离 → 层次聚类 → 每簇代表题/高频词/source。

用法：python exp\analyze\jieba_wrong_clusters.py
输出：runs\analysis\jieba_wrong_clusters.json  runs\analysis\jieba_wrong_clusters.md
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np
import jieba
from sklearn.cluster import AgglomerativeClustering
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import silhouette_score
from sklearn.metrics.pairwise import cosine_similarity

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from core.prompt import render_question   # noqa: E402

STOP = set("""的 了 是 在 和 与 及 或 等 中 对 于 为 以 其 之 而 且 并 也 都 就 被 把 从 到 上 下 内 外 有 无 不 未
这个 那个 这些 那些 一个 一些 一种 以下 下列 哪 哪些 哪项 哪一项 哪一个是 下面 如下 关于 根据 按照 依据
下列 下列哪个 以下哪个 选项 正确 错误 不正确 的是 应为 应该 属于 包括 不包括 不是 可 能 会
如果 那么 则 即 也就是说 称 称为 某 某公司 年 月 日 时 该 此 这 那 所 者 的话 以及 并且 或者""".split())
import re
PUNCT = re.compile(r'^[\W_]+$'); NUM = re.compile(r'^\d+(\.\d+)?%?$')


def tok(text):
    ws = []
    for w in jieba.lcut(text):
        w = w.strip()
        if not w or PUNCT.match(w) or NUM.match(w) or w in STOP:
            continue
        ws.append(w)
    return " ".join(ws)


def jl(p):
    return [json.loads(l) for l in (ROOT / p).read_text(encoding="utf-8").splitlines() if l.strip()]


def main():
    bank = {r["qid"]: r for r in jl("data/questions.jsonl")}
    qids = json.loads((ROOT / "data/sets/arm600.json").read_text(encoding="utf-8"))["qids"]
    c1 = {d["qid"]: d for d in jl("runs/arm600-c1-k8/questions.jsonl")}
    c2 = {d["qid"]: d for d in jl("runs/arm600-c2-k8/questions.jsonl")}
    tx = {d["qid"]: d for d in jl("runs/probe_tianxi/results.jsonl")}
    b4 = {d["qid"]: d for d in jl("runs/probe4b_baseline/results.jsonl")}

    wrong = [q for q in qids if c1[q].get("correct") is not True]
    docs = [tok(render_question(bank[q])) for q in wrong]
    vec = TfidfVectorizer(tokenizer=str.split, token_pattern=None, lowercase=False, min_df=2)
    X = vec.fit_transform(docs)
    sim = cosine_similarity(X)
    dist = np.clip(1 - sim, 0, None); np.fill_diagonal(dist, 0)

    best = None
    for k in range(2, 10):
        cl = AgglomerativeClustering(n_clusters=k, metric="precomputed", linkage="average").fit(dist)
        try:
            s = silhouette_score(dist, cl.labels_, metric="precomputed")
        except Exception:
            s = None
        print("k", k, "silhouette", None if s is None else round(s, 3), Counter(cl.labels_).most_common())
        if best is None or (s is not None and s > best[1]):
            best = (k, s, cl.labels_)
    k, s, labels = best
    out = {"n_wrong": len(wrong), "k": k, "silhouette": None if s is None else round(float(s), 3), "clusters": []}
    lines = [f"# C1 错题簇（k={k}, silhouette={out['silhouette']}, n={len(wrong)}）", ""]
    for c in range(k):
        idx = [i for i in range(len(wrong)) if labels[i] == c]
        qs = [wrong[i] for i in idx]
        df = Counter()
        for i in idx:
            df.update(set(docs[i].split()))
        top = [w for w, n in df.most_common(12)]
        srcs = Counter(q.split(":")[0] for q in qs)
        also = {"C2也错": sum(1 for q in qs if c2[q].get("correct") is not True),
                "异质云AI也错": sum(1 for q in qs if tx[q].get("correct") is not True),
                "4b也错": sum(1 for q in qs if b4[q].get("correct") is not True)}
        reps = qs[:3]
        out["clusters"].append({"cluster": c, "n": len(qs), "sources": dict(srcs), "top_words": top,
                                "also": also, "reps": [{"qid": q, "q": (bank[q].get("question") or "")[:120]} for q in reps]})
        lines.append(f"## 簇 {c}（n={len(qs)}；{dict(srcs)}）  top words: {', '.join(top[:10])}")
        lines.append(f"- 也错：{also}")
        for q in reps:
            lines.append(f"- [{q}] {(bank[q].get('question') or '')[:100]}")
        lines.append("")
    (ROOT / "runs/analysis/jieba_wrong_clusters.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    (ROOT / "runs/analysis/jieba_wrong_clusters.md").write_text("\n".join(lines), encoding="utf-8")
    print("saved; k=", k, "sil=", out["silhouette"])


if __name__ == "__main__":
    main()