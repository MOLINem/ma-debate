from __future__ import annotations
from .paths import CACHE, MODELS
"""三通道分发（C-021 层级分工 + C-022 域判定修正）。

策略（冻结）：
  1. L1 零样本投影给出候选；若 top1 得分 >= EXPLICIT（显式术语强命中）→ 守 L1
     （依据 C-015：术语显式命中时零样本是对的，不该被域内门控覆盖）
  2. 否则用门类分类器定域（全门类共同训练，置信度可跨域比较）
  3. 再用该域的细粒度门控出概念标签；映射回分类法词表
  4. 记录走了哪一层，供事后区分「分发失误」与「辩论失误」
"""
import json
import pathlib
from typing import Optional

import numpy as np

from . import project

MODEL_DIR = MODELS / "gate-mtl"
EXPLICIT = 0.60
TAU_L3 = 0.50
_CACHE: dict = {"reg": None, "gates": {}, "clf": None}


def _registry() -> dict:
    if _CACHE["reg"] is None:
        p = MODEL_DIR / "domain_registry.json"
        _CACHE["reg"] = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    return _CACHE["reg"]


def _mk(clabels, enc, cache_dir):
    import torch.nn as nn
    from transformers import AutoModel

    class Gate(nn.Module):
        def __init__(self):
            super().__init__()
            self.enc = AutoModel.from_pretrained(enc, cache_dir=cache_dir)
            self.head = nn.Linear(self.enc.config.hidden_size, len(clabels))

        def forward(self, ids, mask):
            return self.head(self.enc(input_ids=ids, attention_mask=mask).last_hidden_state[:, 0])
    return Gate()


def _load(ckpt_name: str, cache_dir: str = str(CACHE)):
    if ckpt_name in _CACHE["gates"]:
        return _CACHE["gates"][ckpt_name]
    import torch
    from transformers import AutoTokenizer
    p = MODEL_DIR / ckpt_name
    if not p.exists():
        return None
    blob = torch.load(p, map_location="cpu", weights_only=False)
    m = _mk(blob["labels"], blob["enc"], cache_dir)
    m.load_state_dict(blob["state_dict"])
    m.to("cuda").eval()
    obj = {"model": m, "labels": blob["labels"],
           "tok": AutoTokenizer.from_pretrained(blob["enc"], cache_dir=cache_dir)}
    _CACHE["gates"][ckpt_name] = obj
    return obj


def _probs(g, question: str):
    import torch
    e = g["tok"]([question], truncation=True, max_length=256, return_tensors="pt").to("cuda")
    with torch.no_grad():
        return g["model"](e["input_ids"], e["attention_mask"]).softmax(-1)[0].cpu().numpy()


def _to_taxonomy(labels):
    from data.mtl_data import CEVAL_MAP
    seen, out = set(), []
    for l in labels:
        t = CEVAL_MAP.get(l, l)
        if t not in seen:
            seen.add(t); out.append(t)
    return out


def dispatch(question: str, k: int = 5) -> dict:
    sc = project.project_scores(question, k=max(k * 3, 12))
    l1 = project.project_tags_adaptive(question, k=k)
    l1_top = sc[0][1] if sc else 0.0
    out = {"l1_labels": l1, "l1_top_score": round(float(l1_top), 4),
           "domain": None, "domain_conf": None, "l23_raw": [], "l23_labels": [],
           "l23_conf": None, "final_labels": l1, "layer": "L1_explicit"}
    if l1_top >= EXPLICIT:
        return out
    clf = _load("gate_domain_clf.pt")
    if clf is None:
        out["layer"] = "L1_no_clf"
        return out
    pc = _probs(clf, question)
    dom, dconf = clf["labels"][int(pc.argmax())], float(pc.max())
    out.update({"domain": dom, "domain_conf": round(dconf, 4), "layer": "L1"})
    reg = _registry().get(dom)
    if not reg:
        return out
    g = _load(reg["file"])
    if g is None:
        return out
    p = _probs(g, question)
    order = np.argsort(-p)[:k]
    raw = [g["labels"][j] for j in order]
    conf = float(p.max())
    out.update({"l23_raw": raw, "l23_labels": _to_taxonomy(raw), "l23_conf": round(conf, 4)})
    if conf >= TAU_L3:
        out.update({"final_labels": out["l23_labels"], "layer": "L23"})
    return out
