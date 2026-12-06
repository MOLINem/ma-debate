import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
"""在全量 600 上重训并保存第一级门控 gate_l1.pt"""
import sys, json, pathlib
sys.path.insert(0, _ROOT_S)
import numpy as np, torch, torch.nn as nn
ROOT=pathlib.Path(_ROOT_S); dev="cuda"
torch.manual_seed(11); np.random.seed(11)
DOORS=["哲学","经济学","法学","教育学","文学","历史学","理学","工学","农学","医学","管理学","艺术学","交叉学科"]
D={d:i for i,d in enumerate(DOORS)}
rec=[]
for fn in ("needed_doors.jsonl","needed_doors_new.jsonl"):
    p=ROOT/"data"/fn
    if p.exists(): rec+=[json.loads(l) for l in p.open(encoding="utf-8")]
seen,uniq=set(),[]
for r in rec:
    if r["qid"] in seen: continue
    seen.add(r["qid"]); uniq.append(r)
rec=[r for r in uniq if r["needed_doors"]]
bank=json.loads((ROOT/"data"/"bank_index.json").read_text(encoding="utf-8"))
E=np.asarray(bank["embs"],dtype=np.float32); E/=(np.linalg.norm(E,axis=1,keepdims=True)+1e-9)
pos={q:i for i,q in enumerate(bank["qids"])}
rec=[r for r in rec if r["qid"] in pos]
X=torch.tensor(E[[pos[r["qid"]] for r in rec]],device=dev)
Y=torch.zeros(len(rec),len(DOORS),device=dev)
for j,r in enumerate(rec):
    for d in r["needed_doors"]:
        if d in D: Y[j,D[d]]=1.0
class Head(nn.Module):
    def __init__(s,di,no,h=384):
        super().__init__(); s.n=nn.Sequential(nn.Linear(di,h),nn.GELU(),nn.Dropout(0.2),
            nn.Linear(h,h//2),nn.GELU(),nn.Dropout(0.2),nn.Linear(h//2,no))
    def forward(s,x): return s.n(x)
torch.manual_seed(21); m=Head(X.shape[1],len(DOORS)).to(dev)
opt=torch.optim.AdamW(m.parameters(),lr=1e-3,weight_decay=1e-2); lf=nn.BCEWithLogitsLoss()
for ep in range(200):
    m.train(); pm=torch.randperm(len(X),device=dev)
    for b in range(0,len(X),64):
        i=pm[b:b+64]; loss=lf(m(X[i]),Y[i]); opt.zero_grad(); loss.backward(); opt.step()
out=ROOT/"models"/"gate-mtl"/"gate_l1.pt"
torch.save({"state_dict":m.state_dict(),"doors":DOORS,"input_dim":int(X.shape[1]),
            "n_train":len(rec),"arch":"emb->384->192->13 BCE",
            "note":"第一级门控：预测 needed_doors（承重门类），非 surface"},out)
print(f"saved {out} ({out.stat().st_size/1024:.0f} KB) n_train={len(rec)}")
