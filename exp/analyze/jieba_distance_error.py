"""jieba 分词 + 词袋距离的「错题是否成簇」分析（不上模型，纯读数据）。

对每个对象单独构建：C1（云）、C2（云）、异质云AI（记录档）、4b（本地）。
用法：python exp\analyze\jieba_distance_error.py
输出：runs\analysis\jieba_distance_error.json
"""
from __future__ import annotations

import json
import math
import re
import sys
from collections import Counter
from pathlib import Path

import numpy as np
import jieba
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import roc_auc_score
from sklearn.metrics.pairwise import cosine_similarity

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

STOP = set("""的 了 是 在 和 与 及 或 等 中 对 于 为 以 其 之 而 且 并 也 都 就 被 把 从 到 上 下 内 外 有 无 不 未
这个 那个 这些 那些 一个 一些 一种 以下 下列 下列哪 哪 哪些 哪项 哪一项 哪一个是 下面 如下 关于 根据 按照 依据
下列 下列哪 下列哪个 以下哪 以下哪个 选项 正确 错误 不正确 的是 应为 应该 属于 包括 不包括 不是 是 有 无 可 能 会
如果 那么 则 即 也就是说 称 称为 某 某公司 年 月 日 时 其 该 此 这 那 之 所 者 的话 时 和 与 及 以及 并且 或者
""".split())

PUNCT = re.compile(r'^[\W_]+$')
NUM = re.compile(r'^\d+(\.\d+)?%?$')


def load_models():
    def jl(p):
        return [json.loads(l) for l in (ROOT / p).read_text(encoding="utf-8").splitlines() if l.strip()]

    bank = {r["qid"]: r for r in jl("data/questions.jsonl")}
    qids = json.loads((ROOT / "data/sets/arm600.json").read_text(encoding="utf-8"))["qids"]
    c1 = {d["qid"]: d for d in jl("runs/arm600-c1-k8/questions.jsonl")}
    c2 = {d["qid"]: d for d in jl("runs/arm600-c2-k8/questions.jsonl")}
    b4 = {d["qid"]: d for d in jl("runs/probe4b_baseline/results.jsonl")}
    tx = {d["qid"]: d for d in jl("runs/probe_tianxi/results.jsonl")}
    return bank, qids, {"C1": c1, "C2": c2, "异质云AI": tx, "4b": b4}


def tokens_of(text, cache={}):
    if text in cache:
        return cache[text]
    ws = []
    for w in jieba.lcut(text):
        w = w.strip()
        if not w or PUNCT.match(w) or NUM.match(w):
            continue
        if w in STOP or len(w) <= 1 and not ('\u4e00' <= w <= '\u9fff'):
            continue
        if w in STOP:
            continue
        ws.append(w)
    cache[text] = " ".join(ws)
    return cache[text]


def analyze(name, wrong, sim, source, strata=True):
    """wrong: bool array；sim: cosine similarity matrix。"""
    y = wrong.astype(int)
    n = len(y)
    out = {"model": name, "n": int(n), "wrong_rate": round(float(y.mean()), 3)}
    # --- kNN 错率（留一法） -> AUC ---
    D = sim.copy(); np.fill_diagonal(D, -1)
    order = np.argsort(-D, axis=1)
    out["knn_auc"] = {}
    for k in (5, 10, 20, 40):
        score = np.array([y[order[i, :k]].mean() for i in range(n)])
        out["knn_auc"][str(k)] = round(float(roc_auc_score(y, score)), 3)
    # --- 控制 source：同 source 内 kNN（只在同源内选邻居） ---
    if strata:
        src = np.array(source)
        score = np.zeros(n)
        for i in range(n):
            same = np.where((src == src[i]) & (np.arange(n) != i))[0]
            if len(same) == 0:
                score[i] = y[i]; continue
            sims = sim[i, same]
            kk = min(10, len(same))
            idx = same[np.argsort(-sims)[:kk]]
            score[i] = y[idx].mean()
        out["knn_within_source_auc_k10"] = round(float(roc_auc_score(y, score)), 3)
    # --- Mantel：相似度 vs 两两都错（1[y_i=y_j=1]） ---
    iu = np.triu_indices(n, 1)
    s = sim[iu]
    both = (y[iu[0]] == 1) & (y[iu[1]] == 1)
    if both.sum() > 0 and both.sum() < len(both):
        r = float(np.corrcoef(s, both.astype(float))[0, 1])
        # 置换检验（按 y 重排）
        rng = np.random.default_rng(20261231)
        null = []
        for _ in range(500):
            yp = rng.permutation(y)
            b2 = (yp[iu[0]] == 1) & (yp[iu[1]] == 1)
            if b2.sum() == 0 or b2.sum() == len(b2):
                continue
            null.append(float(np.corrcoef(s, b2.astype(float))[0, 1]))
        p = (1 + sum(1 for x in null if x >= r)) / (1 + len(null))
        out["mantel_r_sim_vs_bothwrong"] = round(r, 4)
        out["mantel_perm_p"] = round(p, 4)
    # --- 错题 vs 对题 的 token log-odds（按 source 分层简单起见用全体） ---
    toks = [defaultdict_ for defaultdict_ in [None]]
    return out


def main():
    bank, qids, models = load_models()
    text = {q: None for q in qids}
    # 题面：用 render_question（含选项）——与模型看到的一致
    sys.path.insert(0, str(ROOT))
    from core.prompt import render_question
    docs = []
    srcs = []
    for q in qids:
        docs.append(tokens_of(render_question(bank[q]) or ""))
        srcs.append(q.split(":")[0])
    vec = TfidfVectorizer(tokenizer=str.split, token_pattern=None, lowercase=False, min_df=2)
    X = vec.fit_transform(docs)
    sim = cosine_similarity(X)
    out = {"n": len(qids), "vocab": len(vec.vocabulary_)}
    for name in ("C1", "C2", "异质云AI", "4b"):
        d = models[name]
        wrong = np.array([d[q].get("correct") is not True for q in qids])
        r = analyze(name, wrong, sim, srcs)
        # token log-odds：错 / 对
        from collections import defaultdict
        cnt_w = Counter(); cnt_r = Counter()
        for q, doc in zip(qids, docs):
            c = Counter(doc.split())
            if wrong[list(qids).index(q)]:
                cnt_w.update(c)
            else:
                cnt_r.update(c)
        n_w = sum(cnt_w.values()); n_r = sum(cnt_r.values())
        scored = []
        for w, cw in cnt_w.items():
            cr = cnt_r.get(w, 0)
            if cw + cr < 8:
                continue
            p1 = (cw + 1) / (n_w + 2); p0 = (cr + 1) / (n_r + 2)
            scored.append((math.log(p1 / p0), w, cw, cr))
        scored.sort(reverse=True)
        r["top_tokens_wrong"] = [(w, cw, cr) for _, w, cw, cr in scored[:15]]
        r["top_tokens_right"] = [(w, cw, cr) for _, w, cw, cr in scored[-15:]]
        out[name] = r
        print(name, json.dumps({k: v for k, v in r.items() if k not in ("top_tokens_wrong", "top_tokens_right")}, ensure_ascii=False))
        print("   W:", [w for w, _, _ in r["top_tokens_wrong"][:12]])
        print("   R:", [w for w, _, _ in r["top_tokens_right"][:12]])
    (ROOT / "runs/analysis/jieba_distance_error.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()