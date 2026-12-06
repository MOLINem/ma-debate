import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
"""训练多标签缺口头（BCE），5 折评估后在全量上重训并保存。"""
import sys, json, pathlib, collections
sys.path.insert(0, _ROOT_S)
import numpy as np, torch, torch.nn as nn

ROOT = pathlib.Path(_ROOT_S); dev = "cuda"
torch.manual_seed(11); np.random.seed(11)
DOORS = ["哲学","经济学","法学","教育学","文学","历史学","理学","工学","农学","医学","管理学","艺术学","交叉学科"]
D = {d:i for i,d in enumerate(DOORS)}

rec = []
for fn in ("needed_doors.jsonl", "needed_doors_new.jsonl"):
    p = ROOT/"data"/fn
    if p.exists():
        rec += [json.loads(l) for l in p.open(encoding="utf-8")]
rec = [r for r in rec if r["needed_doors"]]
# 去重
seen, uniq = set(), []
for r in rec:
    if r["qid"] in seen: continue
    seen.add(r["qid"]); uniq.append(r)
rec = uniq
print(f"合并去重后 {len(rec)} 条；跨门类 {sum(1 for r in rec if r['cross'])}")

bank = json.loads((ROOT/"data"/"bank_index.json").read_text(encoding="utf-8"))
E = np.asarray(bank["embs"], dtype=np.float32)
E /= (np.linalg.norm(E, axis=1, keepdims=True) + 1e-9)
pos = {q:i for i,q in enumerate(bank["qids"])}
rec = [r for r in rec if r["qid"] in pos]
print(f"可对齐向量 {len(rec)} 条")

X = torch.tensor(E[[pos[r["qid"]] for r in rec]], device=dev)
Y = torch.zeros(len(rec), len(DOORS), device=dev)
for j, r in enumerate(rec):
    for d in r["needed_doors"]:
        if d in D: Y[j, D[d]] = 1.0

class Head(nn.Module):
    def __init__(s, di, no, h=384):
        super().__init__(); s.n = nn.Sequential(nn.Linear(di,h), nn.GELU(), nn.Dropout(0.2),
                                               nn.Linear(h,h//2), nn.GELU(), nn.Dropout(0.2),
                                               nn.Linear(h//2,no))
    def forward(s,x): return s.n(x)

def fit(x, y, ep=150, seed=0, bs=64):
    torch.manual_seed(seed); m = Head(x.shape[1], y.shape[1]).to(dev)
    opt = torch.optim.AdamW(m.parameters(), lr=1e-3, weight_decay=1e-2)
    lf = nn.BCEWithLogitsLoss()
    for _ in range(ep):
        m.train(); pm = torch.randperm(len(x), device=dev)
        for b in range(0, len(x), bs):
            i = pm[b:b+bs]; loss = lf(m(x[i]), y[i])
            opt.zero_grad(); loss.backward(); opt.step()
    return m

@torch.no_grad()
def prob(m, x):
    m.eval(); return torch.cat([m(x[b:b+256]) for b in range(0,len(x),256)])

folds = np.arange(len(rec)) % 5
res = collections.defaultdict(list)
for f in range(5):
    tr = np.where(folds != f)[0]; te = np.where(folds == f)[0]
    m = fit(X[tr], Y[tr], seed=f)
    p = torch.sigmoid(prob(m, X[te]))
    for K in (1,3,5):
        hit = allc = 0
        for j in range(len(te)):
            topk = set(torch.argsort(-p[j])[:K].tolist())
            tgt = set(torch.nonzero(Y[te][j]).flatten().tolist())
            hit += bool(topk & tgt); allc += bool(tgt <= topk)
        res[f"hit@{K}"].append(hit/len(te)); res[f"all@{K}"].append(allc/len(te))
    res["act"].append(float((p >= 0.5).sum(1).float().mean()))
print("\n5 折交叉验证：")
for K in (1,3,5):
    print(f"  命中所需门类 top-{K}: {np.mean(res[f'hit@{K}']):.3f}   全覆 top-{K}: {np.mean(res[f'all@{K}']):.3f}")
print(f"  平均激活门类数 {np.mean(res['act']):.2f}")

# 全量重训保存
final = fit(X, Y, ep=200, seed=99)
out = ROOT/"models"/"gate-mtl"/"gap_head.pt"
torch.save({"state_dict": final.state_dict(), "doors": DOORS, "n_train": len(rec),
            "cv": {k: float(np.mean(v)) for k, v in res.items()}}, out)
print(f"\nsaved -> {out}  ({out.stat().st_size/1024:.0f} KB)  n_train={len(rec)}")
