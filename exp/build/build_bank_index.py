import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
import json, sys, pathlib, collections
sys.path.insert(0, _ROOT_S)
import numpy as np
from core import project
from data.taxonomy import ancestors
from data.mtl_data import CEVAL_MAP, MMLUPRO_MAP

rows = [json.loads(l) for l in open(_R(r"data\questions.jsonl"), encoding="utf-8")]

def lv1(lab):
    """返回一级学科：ancestors 只含父链且不含自身，故 len==1 即一级学科。"""
    a = ancestors(lab)
    if len(a) == 1:
        return lab
    if len(a) >= 2:
        return a[-2]
    return None

def native_labels(q):
    src = q["source"]; meta = q.get("meta") or {}
    raw = []
    if src == "ceval":
        t = CEVAL_MAP.get(meta.get("subject_key"))
        if t: raw.append(t)
    elif src == "mmlupro":
        t = MMLUPRO_MAP.get(meta.get("subject_key")) or MMLUPRO_MAP.get(meta.get("category"))
        if t: raw.append(t)
    elif src == "math500":
        raw.append("数学")
    return sorted({lv1(r) for r in raw if lv1(r)})

qs, labs = [], []
for q in rows:
    qs.append(q["question"][:600]); labs.append(native_labels(q))
print(f"{len(qs)} 题，有原生一级学科标签 {sum(1 for l in labs if l)} 题")
E = project.embed(qs); E /= (np.linalg.norm(E, axis=1, keepdims=True) + 1e-9)
out = pathlib.Path(_R(r"data\bank_index.json"))
out.write_text(json.dumps({"qids": [q["qid"] for q in rows], "labels": labs,
                           "embs": E.tolist()}, ensure_ascii=False), encoding="utf-8")
print("saved ->", f"{out.stat().st_size/1e6:.1f} MB")
c = collections.Counter(l for x in labs for l in x)
print(f"覆盖一级学科 {len(c)} 个，前 15：{c.most_common(15)}")
