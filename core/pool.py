# -*- coding: utf-8 -*-
"""学科级 Agent 池：每个一级学科一个 Agent 槽位，K 可远大于 M。
   - 候选打分：题目与学科向量的余弦 + 语义扩散召回（kNN 题库标签 + LLM 学科提名）
   - 干扰项：从 (M,K] 取，优先「历史有效率中等 + 最近未被分发」
   - 探索名额：至少 max(1, ceil(0.10*M)) 个低历史 Agent
"""
from .paths import ROOT
import json, math, pathlib, random, collections
import numpy as np
from data.taxonomy import TAXONOMY, ancestors
from data.mtl_data import CEVAL_MAP

ROOT = ROOT

def lv1_labels():
    """所有一级学科（父节点为根）。"""
    out = []
    for lab, par in TAXONOMY:
        if par is None:
            continue
        a = ancestors(lab)
        if len(a) == 1:
            out.append(lab)
    return out


class DisciplinePool:
    def __init__(self, emb_path=None, clusters=None):
        self.labels = lv1_labels()
        self.n = len(self.labels)
        z = np.load(emb_path or (ROOT / "data" / "taxonomy.npz"), allow_pickle=True)
        table = {str(k): v for k, v in zip(z["labels"], z["emb"])}
        self.E = np.stack([table[l] for l in self.labels]).astype(np.float32)
        self.E /= (np.linalg.norm(self.E, axis=1, keepdims=True) + 1e-9)
        # 每个学科槽位的模型簇（把弱模型分配给非核心学科，制造真实能力差异）
        rng = random.Random(20260505)
        self.cluster = {}
        for l in self.labels:
            r = rng.random()
            self.cluster[l] = "local:qwen3" if r < 0.34 else ("moonshot:kimi" if r < 0.44 else "deepseek:flash")
        if clusters:
            self.cluster.update(clusters)
        # 历史统计
        self.hist_n = collections.Counter()
        self.hist_ok = collections.Counter()
        self.last_seen = {}
        self.turn = 0

    def effective_rate(self, lab):
        n = self.hist_n[lab]
        return (self.hist_ok[lab] / n) if n else 0.5

    def score(self, qvec, diffused=None, w_diff=0.25):
        s = qvec @ self.E.T
        if diffused:
            idx = {l: i for i, l in enumerate(self.labels)}
            for d, w in diffused.items():
                if d in idx:
                    s[idx[d]] += w_diff * w
        return s

    def pick(self, qvec, M, K, diffused=None, n_explore=None, n_dist=2, rng=None):
        """返回 selected / distractors / cand 三元组。"""
        rng = rng or random.Random()
        s = self.score(qvec, diffused)
        order = np.argsort(-s)
        cand = [self.labels[i] for i in order[:K]]
        cand_scores = {l: float(s[i]) for l, i in zip(cand, order[:K])}
        M = min(M, len(cand))
        # 基础入选：分数最高的 M-n_explore
        n_explore = n_explore if n_explore is not None else max(1, math.ceil(0.10 * M))
        n_explore = min(n_explore, M)
        picked = cand[: M - n_explore]
        rest = [c for c in cand if c not in picked]
        # 探索名额：低历史优先
        rest.sort(key=lambda l: (self.hist_n[l], -cand_scores[l]))
        picked += rest[:n_explore]
        rest = [c for c in cand if c not in picked]
        # 干扰项：历史有效率中等 + 最近未分发
        def dist_key(l):
            rate = self.effective_rate(l)
            mid = abs(rate - 0.5)
            rec = self.turn - self.last_seen.get(l, -999)
            # v1.2.0：注释要的是"最近未分发"优先，旧式 (rec > 20, mid, -rec) 升序
            # 会把 True 排在后面，于是偏好刚用过的人；-rec 又偏好 rec 最大者。
            # 现改为：陈旧优先（rec<=20 -> 1，排在后面），同档内 mid 小者先，再按 rec 大者先。
            return (rec <= 20, mid, -rec)
        rest.sort(key=dist_key)
        distractors = rest[:n_dist]
        return {"selected": picked, "distractors": distractors,
                "cand": cand, "cand_scores": cand_scores}

    def update(self, lab, ok):
        self.hist_n[lab] += 1
        self.hist_ok[lab] += int(bool(ok))
        self.last_seen[lab] = self.turn
        self.turn += 1


def diffusion_knn(qvec, k=20):
    """语义扩散召回：题库中最近 k 题的学科标签作为加权提名。"""
    bank = json.loads((ROOT / "data" / "bank_index.json").read_text(encoding="utf-8"))
    E = np.asarray(bank["embs"], dtype=np.float32)
    E /= (np.linalg.norm(E, axis=1, keepdims=True) + 1e-9)
    sims = E @ qvec
    idx = np.argsort(-sims)[:k]
    out = collections.Counter()
    for i, j in enumerate(idx):
        w = float(max(sims[j], 0.0)) * (1.0 - i / (2 * k))
        for lab in bank["labels"][j]:
            out[lab] += w
    tot = sum(out.values()) or 1.0
    return {k2: v / tot for k2, v in out.items()}


def diffusion_llm(qvec, client, prompt_text, top=6):
    """LLM 学科提名：让模型列出相关学科名，再投影到池。"""
    txt, _, _ = client.chat([{"role": "user", "content":
        "这道题的解算需要哪些学科？只列出学科名，用顿号分隔，最多 6 个，不要解释。\n\n"
        + prompt_text[:800]}], max_tokens=120)
    names = [x.strip() for x in txt.replace("\n", "、").split("、") if x.strip()]
    pool = DisciplinePool()
    from core import project
    out = {}
    for nm in names[:top]:
        try:
            v = project.embed([nm])[0]
        except Exception:
            continue
        s = v @ pool.E.T
        i = int(np.argmax(s))
        out[pool.labels[i]] = float(max(s[i], 0.0))
    return out
