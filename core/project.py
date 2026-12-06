from __future__ import annotations
from .paths import CACHE, DATA
"""分类法投影（缺口检测的坐标系）。惰性加载 BGE，GPU 上跑。"""
import os
import pathlib
from typing import Optional

import numpy as np

_CACHE = {"model": None, "tok": None, "labels": None, "emb": None}


def _load(cache_dir: str = str(CACHE)):
    if _CACHE["model"] is not None:
        return _CACHE
    os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")
    import torch
    from transformers import AutoModel, AutoTokenizer
    name = "BAAI/bge-small-zh-v1.5"
    _CACHE["tok"] = AutoTokenizer.from_pretrained(name, cache_dir=cache_dir)
    _CACHE["model"] = AutoModel.from_pretrained(name, cache_dir=cache_dir).to("cuda").eval()
    z = np.load(DATA / "taxonomy.npz", allow_pickle=True)
    _CACHE["labels"] = [str(x) for x in z["labels"]]
    _CACHE["emb"] = z["emb"].astype(np.float32)
    return _CACHE


def embed(texts: list[str], cache_dir: str = str(CACHE)) -> np.ndarray:
    c = _load(cache_dir)
    import torch
    tok, model = c["tok"], c["model"]
    out = []
    with torch.no_grad():
        for i in range(0, len(texts), 64):
            b = texts[i:i + 64]
            enc = tok(b, padding=True, truncation=True, max_length=96,
                      return_tensors="pt").to("cuda")
            h = model(**enc).last_hidden_state[:, 0]
            h = torch.nn.functional.normalize(h, p=2, dim=1)
            out.append(h.cpu().numpy())
    return np.concatenate(out, 0)


def project_tags(question: str, k: int = 6, thresh: float = 0.42) -> list[str]:
    """题目 -> 分类法标签（缺口检测的查询标签）。"""
    c = _load()
    q = embed([question])[0]
    s = c["emb"] @ q
    idx = np.argsort(-s)[:k]
    return [c["labels"][j] for j in idx if s[j] >= thresh]


def project_scores(question: str, k: int = 12) -> list[tuple[str, float]]:
    c = _load()
    q = embed([question])[0]
    s = c["emb"] @ q
    idx = np.argsort(-s)[:k]
    return [(c["labels"][j], float(s[j])) for j in idx]


def domain_vectors(labels_per_agent: dict[str, list[str]]) -> dict[str, np.ndarray]:
    """每个 agent 的领域中心向量 = 其领域标签嵌入的均值。"""
    c = _load()
    lab2i = {l: i for i, l in enumerate(c["labels"])}
    out = {}
    for aid, labs in labels_per_agent.items():
        idx = [lab2i[l] for l in labs if l in lab2i]
        if idx:
            v = c["emb"][idx].mean(0)
            out[aid] = v / (np.linalg.norm(v) + 1e-9)
    return out


def make_embedding_scorer(labels_per_agent: dict[str, list[str]]):
    dv = domain_vectors(labels_per_agent)

    def scorer(question: str, profile) -> float:
        v = dv.get(profile.agent_id)
        if v is None:
            return 0.0
        q = embed([question])[0]
        return float(q @ v)

    return scorer


def project_tags_adaptive(question: str, k: int = 4, floor: float = 0.45,
                          margin: float = 0.12) -> list[str]:
    """自适应阈值：保留 score >= max(floor, top1 - margin) 的标签。

    固定阈值在两边都失败：0.42 太松（混入 accountant 之类噪声），
    0.55 太严（"把3/8化成小数"连"数学"都丢掉，0.508）。
    """
    sc = project_scores(question, k=max(k * 3, 12))
    if not sc:
        return []
    top = sc[0][1]
    cut = max(floor, top - margin)
    out = [lab for lab, s in sc if s >= cut][:k]
    return out
