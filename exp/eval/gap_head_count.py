import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
"""用缺口头预测「需要几个学科」，与真值比对 —— 作为 M 的每题目自适应依据。"""
import sys, json, pathlib, collections
sys.path.insert(0, _ROOT_S)
import numpy as np, torch, torch.nn as nn
ROOT = pathlib.Path(_ROOT_S); dev = "cuda"

ck = torch.load(ROOT/"models"/"gate-mtl"/"gap_head.pt", map_location=dev)
DOORS = ck["doors"]
class Head(nn.Module):
    def __init__(s, di, no, h=384):
        super().__init__(); s.n = nn.Sequential(nn.Linear(di,h), nn.GELU(), nn.Dropout(0.2),
                                               nn.Linear(h,h//2), nn.GELU(), nn.Dropout(0.2),
                                               nn.Linear(h//2,no))
    def forward(s,x): return s.n(x)
m = Head(512, len(DOORS)).to(dev); m.load_state_dict(ck["state_dict"]); m.eval()

rec = []
for fn in ("needed_doors.jsonl","needed_doors_new.jsonl"):
    p = ROOT/"data"/fn
    if p.exists(): rec += [json.loads(l) for l in p.open(encoding="utf-8")]
seen, uniq = set(), []
for r in rec:
    if r["qid"] in seen or not r["needed_doors"]: continue
    seen.add(r["qid"]); uniq.append(r)
rec = uniq
bank = json.loads((ROOT/"data"/"bank_index.json").read_text(encoding="utf-8"))
E = np.asarray(bank["embs"], dtype=np.float32); pos = {q:i for i,q in enumerate(bank["qids"])}
E /= (np.linalg.norm(E, axis=1, keepdims=True) + 1e-9)
rec = [r for r in rec if r["qid"] in pos]
X = torch.tensor(E[[pos[r["qid"]] for r in rec]], device=dev)
with torch.no_grad():
    p = torch.sigmoid(m(X))

print(f"样本 {len(rec)}")
for tau in (0.3, 0.5):
    pred = (p >= tau).sum(1).clamp(min=1)
    true = torch.tensor([len(r["needed_doors"]) for r in rec], device=dev)
    exact = float((pred == true).float().mean())
    over = float((pred > true).float().mean()); under = float((pred < true).float().mean())
    print(f"\n阈值 {tau}: 预测门类数 均值 {pred.float().mean():.2f}（真值 {true.float().mean():.2f}）")
    print(f"  完全一致 {exact:.1%}   高估 {over:.1%}   低估 {under:.1%}")
    print(f"  分布 {dict(collections.Counter(pred.tolist()))}")

# top-k 覆盖：预测 top-M 是否覆盖真实所需
print("\n用缺口头 top-M 作为 M 的自适应值，检查覆盖：")
for K in (1,2,3):
    hit = allc = 0
    for j, r in enumerate(rec):
        topk = {DOORS[i] for i in torch.argsort(-p[j])[:K].tolist()}
        tgt = set(r["needed_doors"])
        hit += bool(topk & tgt); allc += bool(tgt <= topk)
    print(f"  M={K}: 命中任一 {hit/len(rec):.3f}   全覆盖 {allc/len(rec):.3f}")
