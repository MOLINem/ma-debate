import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
"""HiddenPathQA 优先级 1：表面特征路由器能否预测 gold path 所需的关系类型？
   输入只用 question（不含 candidate_paths，避免泄漏）。
   对比：① 表面关键词基线 ② BGE+MLP 多标签
"""
import sys, json, re, pathlib, itertools, collections
sys.path.insert(0, _ROOT_S)
import numpy as np, torch, torch.nn as nn
from core import project

P = _R(r"data\hiddenpathqa\question_graphs.jsonl")
recs = []
with open(P, encoding="utf-8") as f:
    for line in f:
        j = json.loads(line)
        g = j.get("graph") or {}
        if g.get("question") and g.get("gold_path_raw"):
            recs.append(g)
print(f"可用记录 {len(recs)}")

REL = re.compile(r"--> \(([^)]+)\) -->")
def rels_of(path):
    return REL.findall(path or "")

data = []
for g in recs:
    q = g["question"]
    gold = rels_of(g["gold_path_raw"])
    cand = set()
    for p in (g.get("candidate_paths") or []):
        cand |= set(rels_of(p))
    if not gold: continue
    data.append({"qid": g["question_id"], "q": q,
                 "gold_rels": sorted(set(gold)),
                 "cand_rels": sorted(cand - set(gold)),
                 "type": g.get("type")})
print(f"带 gold 关系 {len(data)}；类型分布 {dict(collections.Counter(d['type'] for d in data).most_common(6))}")

VOCAB = sorted({r for d in data for r in d["gold_rels"]} | {r for d in data for r in d["cand_rels"]})
print(f"关系词表 {len(VOCAB)} 个；出现在 gold 中的 {len({r for d in data for r in d['gold_rels']})} 个")

# ---------- ① 表面关键词基线：问题文本里出现的关系词 ----------
def surface_preds(q):
    ql = q.lower()
    hit = []
    for r in VOCAB:
        # 关键词近似：把关系名拆词，看是否在问题里出现
        toks = [t for t in re.split(r"[\s_-]+", r.lower()) if len(t) > 3]
        if toks and any(t in ql for t in toks):
            hit.append(r)
    return hit

hit1 = hitk = 0
hidden = 0
for d in data:
    pred = surface_preds(d["q"])
    g = set(d["gold_rels"])
    if not (g & set(pred)):
        hidden += 1
    hit1 += bool(g & set(pred))
print()
print("=" * 80)
print("① 表面关键词基线")
print("=" * 80)
print(f"  能命中任一 gold 关系的题：{hit1}/{len(data)} = {hit1/len(data):.1%}")
print(f"  **完全无法从表面词推断的题：{hidden}/{len(data)} = {hidden/len(data):.1%}**")

# ---------- ② BGE + MLP 多标签 ----------
dev = "cuda"
torch.manual_seed(3); np.random.seed(3)
E = project.embed([d["q"] for d in data])
E /= (np.linalg.norm(E, axis=1, keepdims=True) + 1e-9)
iR = {r: i for i, r in enumerate(VOCAB)}
Y = np.zeros((len(data), len(VOCAB)), dtype=np.float32)
for j, d in enumerate(data):
    for r in d["gold_rels"]:
        Y[j, iR[r]] = 1.0
X = torch.tensor(E, device=dev); YT = torch.tensor(Y, device=dev)

class MLP(nn.Module):
    def __init__(s, di, no, h=384):
        super().__init__(); s.n = nn.Sequential(nn.Linear(di,h), nn.GELU(), nn.Dropout(0.3),
                                               nn.Linear(h,h//2), nn.GELU(), nn.Dropout(0.3),
                                               nn.Linear(h//2,no))
    def forward(s,x): return s.n(x)

def fit(x, y, seed=0, ep=120, bs=64):
    torch.manual_seed(seed); m = MLP(x.shape[1], y.shape[1]).to(dev)
    opt = torch.optim.AdamW(m.parameters(), lr=1e-3, weight_decay=1e-2)
    lf = nn.BCEWithLogitsLoss()
    for _ in range(ep):
        m.train(); pm = torch.randperm(len(x), device=dev)
        for b in range(0, len(x), bs):
            i = pm[b:b+bs]; loss = lf(m(x[i]), y[i])
            opt.zero_grad(); loss.backward(); opt.step()
    return m

folds = np.arange(len(data)) % 5
res = collections.defaultdict(list)
for f in range(5):
    tr = np.where(folds != f)[0]; te = np.where(folds == f)[0]
    m = fit(X[tr], YT[tr], seed=f)
    with torch.no_grad():
        pr = torch.sigmoid(m(X[te])).cpu().numpy()
    for K in (1,3,5):
        hit = allc = 0
        for j in range(len(te)):
            topk = set(np.argsort(-pr[j])[:K].tolist())
            tgt = set(np.nonzero(Y[te][j])[0].tolist())
            hit += bool(topk & tgt); allc += bool(tgt <= topk)
        res[f"hit@{K}"].append(hit/len(te)); res[f"all@{K}"].append(allc/len(te))
print()
print("=" * 80)
print("② BGE + MLP 多标签（5 折，仅用 question 文本）")
print("=" * 80)
for K in (1,3,5):
    print(f"  top-{K}: 命中任一 gold 关系 {np.mean(res[f'hit@{K}']):.3f}   全覆 {np.mean(res[f'all@{K}']):.3f}")
print()
print("=" * 80)
print("结论")
print("=" * 80)
print(f"  表面关键词基线命中率 {hit1/len(data):.1%}")
print(f"  MLP top-3 命中率     {np.mean(res['hit@3']):.3f}")
print(f"  随机基线（{len(VOCAB)} 类各取 top-3）约 {3/len(VOCAB):.3f}")
