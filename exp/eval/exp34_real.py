import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
"""实验③（隐藏维度基线）+ 实验④（多标签头）
   A：用「表面标签」训练的单标签路由，在跨门类题上能否召回真实所需门类（缺口基线）
   B：用「实际需要」训练的多标签(BCE)头，能否召回所需门类（多标签能力）
"""
import sys, json, pathlib, collections, random
sys.path.insert(0, _ROOT_S)
import numpy as np, torch, torch.nn as nn
from data.taxonomy import ancestors
from data.mtl_data import CEVAL_MAP, MMLUPRO_MAP, MATH500_MAP

ROOT = pathlib.Path(_ROOT_S); dev = "cuda"
torch.manual_seed(7); np.random.seed(7)
DOORS = ["哲学","经济学","法学","教育学","文学","历史学","理学","工学","农学","医学","管理学","艺术学","交叉学科"]
D = {d:i for i,d in enumerate(DOORS)}

bank = json.loads((ROOT/"data"/"bank_index.json").read_text(encoding="utf-8"))
E = np.asarray(bank["embs"], dtype=np.float32); qids = bank["qids"]
E /= (np.linalg.norm(E, axis=1, keepdims=True) + 1e-9)
pos = {q:i for i,q in enumerate(qids)}
rows = {json.loads(l)["qid"]: json.loads(l) for l in open(ROOT/"data"/"questions.jsonl", encoding="utf-8")}

def surface(q):
    src = q["source"]; m = q.get("meta") or {}
    t = None
    if src == "ceval": t = CEVAL_MAP.get(m.get("subject_key"))
    elif src == "mmlupro": t = MMLUPRO_MAP.get(m.get("category")) or MMLUPRO_MAP.get(m.get("src"))
    elif src == "math500": t = MATH500_MAP.get(str(m.get("level"))) or "数学"
    if not t: return None
    a = ancestors(t); return a[-1] if a else t

# 全库表面标签训练集
tr_idx, tr_y = [], []
for q, r in rows.items():
    s = surface(r)
    if s in D and q in pos:
        tr_idx.append(pos[q]); tr_y.append(D[s])
print(f"表面标签训练集 {len(tr_idx)} 题")

# 200 条「实际需要」标注
need = [json.loads(l) for l in open(ROOT/"data"/"needed_doors.jsonl", encoding="utf-8")]
need = [r for r in need if r["needed_doors"] and r["qid"] in pos]
print(f"实际需要标注 {len(need)} 题，其中跨门类 {sum(1 for r in need if r['cross'])}")

class MLP(nn.Module):
    def __init__(s, di, no, h=384):
        super().__init__(); s.n = nn.Sequential(nn.Linear(di,h), nn.GELU(), nn.Dropout(0.2),
                                               nn.Linear(h,h//2), nn.GELU(), nn.Dropout(0.2),
                                               nn.Linear(h//2,no))
    def forward(s,x): return s.n(x)

def train_ce(x, y, no, ep=80, seed=0):
    torch.manual_seed(seed); m = MLP(x.shape[1], no).to(dev)
    opt = torch.optim.AdamW(m.parameters(), lr=1e-3, weight_decay=1e-2)
    lf = nn.CrossEntropyLoss()
    for _ in range(ep):
        m.train(); pm = torch.randperm(len(x), device=dev)
        for b in range(0, len(x), 128):
            i = pm[b:b+128]; loss = lf(m(x[i]), y[i])
            opt.zero_grad(); loss.backward(); opt.step()
    return m

def train_bce(x, y, ep=120, seed=0):
    torch.manual_seed(seed); m = MLP(x.shape[1], y.shape[1]).to(dev)
    opt = torch.optim.AdamW(m.parameters(), lr=1e-3, weight_decay=1e-2)
    lf = nn.BCEWithLogitsLoss()
    for _ in range(ep):
        m.train(); pm = torch.randperm(len(x), device=dev)
        for b in range(0, len(x), 64):
            i = pm[b:b+64]; loss = lf(m(x[i]), y[i])
            opt.zero_grad(); loss.backward(); opt.step()
    return m

@torch.no_grad()
def prob(m, x):
    m.eval(); return torch.cat([m(x[b:b+256]) for b in range(0,len(x),256)])

# ---------- A：表面标签训练的单标签路由，在跨门类题上的召回 ----------
Xtr = torch.tensor(E[tr_idx], device=dev); Ytr = torch.tensor(tr_y, device=dev)
cross = [r for r in need if r["cross"]]
Xc = torch.tensor(E[[pos[r["qid"]] for r in cross]], device=dev)
print("\n" + "="*84)
print("实验③：表面标签训练的单标签路由 → 真实所需门类的召回（跨门类题）")
print("="*84)
mA = train_ce(Xtr, Ytr, len(DOORS))
pA = prob(mA, Xc).softmax(-1)
for K in (1,3,5,10):
    hit = 0
    for j, r in enumerate(cross):
        topk = {DOORS[i] for i in torch.argsort(-pA[j])[:K].tolist()}
        hit += bool(topk & (set(r["needed_doors"]) - {r["surface_door"]}))
    print(f"  所需(额外)门类出现在 top-{K:<2d}: {hit}/{len(cross)} = {hit/len(cross):.1%}")

# ---------- B：多标签头（BCE）在同样题上的召回 ----------
print("\n" + "="*84)
print("实验④：多标签(BCE)辅助头 → 所需门类召回（5 折交叉验证）")
print("="*84)
XN = torch.tensor(E[[pos[r["qid"]] for r in need]], device=dev)
YN = torch.zeros(len(need), len(DOORS))
for j, r in enumerate(need):
    for d in r["needed_doors"]:
        YN[j, D[d]] = 1.0
YN = YN.to(dev)
folds = np.arange(len(need)) % 5
res = collections.defaultdict(list)
for f in range(5):
    tr = np.where(folds != f)[0]; te = np.where(folds == f)[0]
    m = train_bce(XN[tr], YN[tr], seed=f)
    pb = torch.sigmoid(prob(m, XN[te]))
    sub = [need[i] for i in te]
    for K in (1,3,5):
        hit = 0; hit_all = 0
        for j, r in enumerate(sub):
            topk = {DOORS[i] for i in torch.argsort(-pb[j])[:K].tolist()}
            tgt = set(r["needed_doors"])
            hit += bool(topk & tgt)
            hit_all += bool(tgt <= topk)
        res[f"hit@{K}"].append(hit/len(sub))
        res[f"all@{K}"].append(hit_all/len(sub))
    # 激活宽度
    res["active"].append(float((pb >= 0.5).sum(1).float().mean()))
print(f"  所需门类命中 top-1 {np.mean(res['hit@1']):.3f}  top-3 {np.mean(res['hit@3']):.3f}  top-5 {np.mean(res['hit@5']):.3f}")
print(f"  全部所需门类都被覆盖 top-3 {np.mean(res['all@3']):.3f}  top-5 {np.mean(res['all@5']):.3f}")
print(f"  平均激活门类数（阈值0.5）{np.mean(res['active']):.2f}")
print("\n对比：单标签头激活门类数 = 1.00（结构决定）；多标签头激活数为上式")
