"""新池 4b 错题的「题面距离 ↔ 都错」复核（与旧池 600 同一套方法，看信号是否变强）。

用法：
  python exp\analyze\newpool_jieba_distance_error.py --dry-run
  python exp\analyze\newpool_jieba_distance_error.py
输出：runs\analysis\newpool_jieba_distance_error.json
指标（对 y=1 表示 4b 错）：
  - kNN 错率 AUC（k=5/10/20/40，留一法）
  - same-source 内 kNN（k=10）
  - Mantel: sim vs "都错"（+ 500 次置换 p）
  - 对比：旧池 600（4b: kNN .68/.71/.72, within .726, Mantel .107）
  - 补充：只对 choice / 只看 decidable（correct 非 None）两种切法
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import jieba
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import roc_auc_score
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


def metrics(sim, y, srcs):
    """y: 0/1 (1=错)。返回 dict。"""
    n = len(y); D = sim.copy(); np.fill_diagonal(D, -1)
    order = np.argsort(-D, axis=1)
    out = {"n": int(n), "wrong_rate": round(float(y.mean()), 3)}
    out["knn_auc"] = {str(k): round(float(roc_auc_score(y, [y[order[i, :k]].mean() for i in range(n)])), 3)
                      for k in (5, 10, 20, 40)}
    src = np.array(srcs); sc = np.zeros(n)
    for i in range(n):
        same = np.where((src == src[i]) & (np.arange(n) != i))[0]
        if len(same) == 0:
            sc[i] = y[i]; continue
        kk = min(10, len(same))
        sc[i] = y[same[np.argsort(-sim[i, same])[:kk]]].mean()
    out["knn_within_source_auc_k10"] = round(float(roc_auc_score(y, sc)), 3)
    iu = np.triu_indices(n, 1)
    s = sim[iu]; both = (y[iu[0]] == 1) & (y[iu[1]] == 1)
    if 0 < both.sum() < len(both):
        r = float(np.corrcoef(s, both.astype(float))[0, 1])
        rng = np.random.default_rng(20261231); null = []
        for _ in range(500):
            yp = rng.permutation(y); b2 = (yp[iu[0]] == 1) & (yp[iu[1]] == 1)
            if 0 < b2.sum() < len(b2):
                null.append(float(np.corrcoef(s, b2.astype(float))[0, 1]))
        out["mantel_r"] = round(r, 4)
        out["mantel_perm_p"] = round((1 + sum(1 for x in null if x >= r)) / (1 + len(null)), 4)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--in", dest="inp", default="runs/probe4b_newpool/results_a_rejudged.jsonl")
    ap.add_argument("--pool", default="data/sets/new_pool_5600.jsonl")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    rows = jl(ROOT / a.inp)
    bank = {r["qid"]: r for r in jl(ROOT / a.pool)}
    rows = [r for r in rows if r["qid"] in bank]
    docs = [tok((bank[r["qid"]].get("question") or "") + "\n" + " ".join(str(x) for x in (bank[r["qid"]].get("choices") or []))) for r in rows]
    srcs = [r.get("source") for r in rows]
    types = [r.get("answer_type") for r in rows]

    vec = TfidfVectorizer(tokenizer=str.split, token_pattern=None, lowercase=False, min_df=3)
    X = vec.fit_transform(docs)
    sim = cosine_similarity(X)
    print("n", len(rows), "vocab", X.shape[1])
    out = {"n": len(rows), "vocab": int(X.shape[1])}

    y_all = np.array([0 if r.get("correct") is True else 1 for r in rows])
    out["all_wrong_incl_none"] = metrics(sim, y_all, srcs)
    y_dec = np.array([1 if r.get("correct") is False else 0 for r in rows])
    dec_idx = [i for i, r in enumerate(rows) if r.get("correct") is not None]
    out["decidable_only"] = metrics(sim[np.ix_(dec_idx, dec_idx)], y_dec[dec_idx], [srcs[i] for i in dec_idx])
    ch_idx = [i for i, t in enumerate(types) if t == "choice"]
    out["choice_only"] = metrics(sim[np.ix_(ch_idx, ch_idx)], y_all[ch_idx], [srcs[i] for i in ch_idx])

    if a.dry_run:
        print(json.dumps({k: v for k, v in out.items() if isinstance(v, dict)}, ensure_ascii=False)[:800])
        return
    print(json.dumps(out, ensure_ascii=False, indent=1))
    (ROOT / "runs/analysis/newpool_jieba_distance_error.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()