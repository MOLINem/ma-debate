import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
"""第一级门控训练与跨域评估
   目标：预测 needed_doors（实际承重门类），而非 surface_door（题面学科）
   关键指标：cross 子集上能否命中「表面之外」的那个门类
"""
import sys, json, pathlib, collections
sys.path.insert(0, _ROOT_S)
import numpy as np, torch, torch.nn as nn

ROOT = pathlib.Path(_ROOT_S); dev="cuda"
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
print(f"样本 {len(rec)}；cross={sum(1 for r in rec if r['cross'])}；source={dict(collections.Counter(r['source'] for r in rec))}")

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

def fit(x,y,ep=150,seed=0,bs=64):
    torch.manual_seed(seed); m=Head(x.shape[1],y.shape[1]).to(dev)
    opt=torch.optim.AdamW(m.parameters(),lr=1e-3,weight_decay=1e-2); lf=nn.BCEWithLogitsLoss()
    for _ in range(ep):
        m.train(); pm=torch.randperm(len(x),device=dev)
        for b in range(0,len(x),bs):
            i=pm[b:b+bs]; loss=lf(m(x[i]),y[i]); opt.zero_grad(); loss.backward(); opt.step()
    return m

@torch.no_grad()
def prob(m,x):
    m.eval(); return torch.sigmoid(torch.cat([m(x[b:b+256]) for b in range(0,len(x),256)]))

from core.tiebreak import exp_hit as _exp_hit, exp_all as _exp_all
# C-087：并列感知的 top-K 期望搬到 core/tiebreak.py（可离线单测）。
# 原实现直接 np.argsort(-score)[:K]，surface one-hot 的并列由稳定排序补位，
# 白送 DOORS 下标 0、1 的命中。


def evaluate(pr, idx, tag):
    """pr: [N,D] 概率; idx: 评估样本下标（并列感知，不靠 argsort 的顺序）"""
    out={}
    for K in (1,3,5):
        hit=allc=0.0
        for j in idx:
            sc=pr[j].cpu().numpy()
            tgt=set(np.nonzero(Y[j].cpu().numpy())[0].tolist())
            hit+=_exp_hit(sc,tgt,K); allc+=_exp_all(sc,tgt,K)
        out[f"hit@{K}"]=hit/max(1,len(idx)); out[f"all@{K}"]=allc/max(1,len(idx))
    # cross 子集：是否命中「表面外」那个门类
    cr=[j for j in idx if rec[j]["cross"]]
    extra_hit=0.0; extra_n=0
    for j in cr:
        surf=D.get(rec[j]["surface_door"])
        tgt=set(np.nonzero(Y[j].cpu().numpy())[0].tolist())
        extra=tgt-({surf} if surf is not None else set())
        if not extra: continue
        extra_n+=1
        extra_hit+=_exp_hit(pr[j].cpu().numpy(),extra,3)
    out["cross_n"]=extra_n
    out["cross_hit3"]=extra_hit/max(1,extra_n)
    print(f"  [{tag}] n={len(idx):3d}  hit@1={out['hit@1']:.3f} @3={out['hit@3']:.3f} @5={out['hit@5']:.3f}"
          f"  | cross(n={extra_n}) 表面外命中@3={out['cross_hit3']:.3f}")
    return out

results={}
print("\n=== A. 5 折同分布 ===")
folds=np.arange(len(rec))%5
pr_all=torch.zeros(len(rec),len(DOORS),device=dev)
for f in range(5):
    tr=np.where(folds!=f)[0]; te=np.where(folds==f)[0]
    m=fit(X[tr],Y[tr],seed=f); pr_all[te]=prob(m,X[te])
results["cv5"]=evaluate(pr_all, np.arange(len(rec)), "5折")

print("\n=== B. 跨源（train math500 -> test ceval）===")
src=np.array([r["source"] for r in rec])
for a,b in (("math500","ceval"),("ceval","math500")):
    tr=np.where(src==a)[0]; te=np.where(src==b)[0]
    if len(tr)<30 or len(te)<20:
        print(f"  [{a}->{b}] 样本不足 (tr={len(tr)}, te={len(te)})，跳过"); continue
    m=fit(X[tr],Y[tr],seed=7); pr=torch.zeros(len(rec),len(DOORS),device=dev); pr[te]=prob(m,X[te])
    results[f"{a}->{b}"]=evaluate(pr, te, f"{a}->{b}")

print("\n=== C. 只看 cross=True 子集训练的模型 ===")
ci=np.array([j for j in range(len(rec)) if rec[j]["cross"]])
print(f"  cross 样本 {len(ci)} 条")
if len(ci)>=100:
    f2=np.arange(len(ci))%5; pr2=torch.zeros(len(rec),len(DOORS),device=dev)
    for f in range(5):
        tr=ci[np.where(f2!=f)[0]]; te=ci[np.where(f2==f)[0]]
        m=fit(X[tr],Y[tr],seed=f); pr2[te]=prob(m,X[te])
    results["cross_only"]=evaluate(pr2, ci, "cross-only 5折")

print("\n=== D. 表面基线（并列感知）===")
# D1: 只把 surface_door 置 1，其余 0。仍有大量并列，但评估改为并列感知，
#     不再由 argsort 的稳定顺序白送 top-3。
surface_only=torch.zeros(len(rec),len(DOORS),device=dev)
for j,r in enumerate(rec):
    s=D.get(r["surface_door"])
    if s is not None: surface_only[j,s]=1.0
results["surface"]=evaluate(surface_only, np.arange(len(rec)), "surface one-hot")
# D2: 折外 surface 先验 P(door | surface_door)，无并列、无自由参数
prior=torch.zeros(len(rec),len(DOORS),device=dev)
for f in range(5):
    tr=np.where(folds!=f)[0]; te=np.where(folds==f)[0]
    tab=collections.defaultdict(lambda: collections.Counter())
    for j in tr:
        surf=rec[j]["surface_door"]
        for d in np.nonzero(Y[j].cpu().numpy())[0].tolist():
            tab[surf][d]+=1
    for j in te:
        c=tab.get(rec[j]["surface_door"]) or tab.get(None) or {}
        v=np.zeros(len(DOORS),dtype=np.float32)
        for d,k in c.items(): v[d]=k/ (sum(c.values()) or 1)
        prior[j]=torch.tensor(v,device=dev)
results["surface_prior"]=evaluate(prior, np.arange(len(rec)), "surface 先验(折外)")
print("  注：one-hot 版并列极多，hit@3 只反映随机打破的期望；"
      "正式基线看 surface 先验（无并列、无自由参数）。")

out=ROOT/"runs"/"gate_l1_train.json"
out.write_text(json.dumps({"n":len(rec),"results":{k:{kk:round(float(vv),4) for kk,vv in v.items()} for k,v in results.items()}},
    ensure_ascii=False,indent=1),encoding="utf-8")
print("\nsaved ->",out)
