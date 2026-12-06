from __future__ import annotations
from .paths import CACHE, MODELS
"""双通道第一层门控：同分布走 MTL 门控，跨域回落零样本投影。

C-020 结论决定了这个结构：门控在同分布 R@5=0.962，跨域 0.763（不如零样本 0.804）。
故必须带 OOD 判定，不能二选一。
"""
import json
import pathlib
from typing import Optional

import numpy as np

MODEL_DIR = MODELS / "gate-mtl"
_DEF = {"model": None, "labels": None, "tok": None, "tau": 0.0}


def load(ckpt: str = "gate_ceval.pt", cache_dir: str = str(CACHE)):
    if _DEF["model"] is not None:
        return _DEF
    import torch
    from transformers import AutoTokenizer, AutoModel
    import torch.nn as nn
    blob = torch.load(MODEL_DIR / ckpt, map_location="cpu", weights_only=False)
    labels = blob["labels"]
    enc_name = blob["enc"]

    class Gate(nn.Module):
        def __init__(self):
            super().__init__()
            self.enc = AutoModel.from_pretrained(enc_name, cache_dir=cache_dir)
            self.head = nn.Linear(self.enc.config.hidden_size, len(labels))

        def forward(self, ids, mask):
            o = self.enc(input_ids=ids, attention_mask=mask).last_hidden_state[:, 0]
            return self.head(o)

    m = Gate()
    m.load_state_dict(blob["state_dict"])
    m.to("cuda").eval()
    _DEF.update(model=m, labels=labels, tok=AutoTokenizer.from_pretrained(enc_name, cache_dir=cache_dir),
                tau=float(blob.get("tau", 0.0)))
    return _DEF


def predict_probs(texts: list[str]) -> np.ndarray:
    import torch
    d = load()
    tok, m = d["tok"], d["model"]
    out = []
    with torch.no_grad():
        for i in range(0, len(texts), 64):
            b = texts[i:i + 64]
            e = tok(b, truncation=True, max_length=256, padding=True, return_tensors="pt").to("cuda")
            out.append(m(e["input_ids"], e["attention_mask"]).softmax(-1).cpu().numpy())
    return np.concatenate(out, 0)


def confidence(texts: list[str]) -> np.ndarray:
    return predict_probs(texts).max(1)


def route_gate(texts: list[str], k: int = 5) -> list[list[str]]:
    d = load()
    P = predict_probs(texts)
    order = np.argsort(-P, axis=1)[:, :k]
    return [[d["labels"][j] for j in row] for row in order]


def route_dual(texts: list[str], k: int = 5, tau: Optional[float] = None):
    """返回 [(labels, channel)]，channel ∈ {gate, zeroshot}。"""
    from . import project
    d = load()
    th = d["tau"] if tau is None else tau
    P = predict_probs(texts)
    conf = P.max(1)
    order = np.argsort(-P, axis=1)[:, :k]
    out = []
    for i, t in enumerate(texts):
        if conf[i] >= th:
            out.append(([d["labels"][j] for j in order[i]], "gate"))
        else:
            out.append((project.project_tags_adaptive(t, k=k), "zeroshot"))
    return out
