import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
"""实验 3（隐藏维度基线）+ 实验 4（多标签能力代理）。
   数据限制：仅有 58 题人工标注 necessary_l1，且其中真跨学科仅 2 例。
"""
import sys, json, pathlib, csv, collections
sys.path.insert(0, _ROOT_S)
import numpy as np, torch, torch.nn as nn
from data.taxonomy import ancestors
from data.mtl_data import CEVAL_MAP, MMLUPRO_MAP

ROOT = pathlib.Path(_ROOT_S)
dev = "cuda" if torch.cuda.is_available() else "cpu"
torch.manual_seed(0)

bank = json.loads((ROOT/"data"/"bank_index.json").read_text(encoding="utf-8"))
E = np.asarray(bank["embs"], dtype=np.float32)
E /= (np.linalg.norm(E, axis=1, keepdims=True) + 1e-9)
qids = bank["qids"]; pos = {q: i for i, q in enumerate(qids)}
rows = {json.loads(l)["qid"]: json.loads(l) for l in
        open(ROOT/"data"/"questions.jsonl", encoding="utf-8")}

def path3(q):
    src = q["source"]; m = q.get("meta") or {}
    if src == "ceval":
        t = CEVAL_MAP.get(m.get("subject_key"))
        if not t: return None, None, None
        a = ancestors(t)
        return (a[-1] if a else None), (t if len(a) == 1 else (a[-2] if len(a) >= 2 else None)), m.get("subject_key")
    if src == "mmlupro":
        t = MMLUPRO_MAP.get(m.get("category")) or MMLUPRO_MAP.get(m.get("src"))
        if not t: return None, None, None
        a = ancestors(t)
        return (a[-1] if a else None), (t if len(a) == 1 else (a[-2] if len(a) >= 2 else None)), m.get("category")
    if src == "math500": return "理学", "数学", str(m.get("level"))
    return None, None, None

data = [(pos[q], *path3(r)) for q, r in rows.items() if q in pos and all(path3(r))]
print(f"三级可用样本 {len(data)}")
DATA_ROW = {d[0]: i for i, d in enumerate(data)}   # 全库下标 -> data 行号
L1 = sorted({d[1] for d in data}); L2 = sorted({d[2] for d in data}); L3 = sorted({d[3] for d in data})
i1 = {x:i for i,x in enumerate(L1)}; i2 = {x:i for i,x in enumerate(L2)}; i3 = {x:i for i,x in enumerate(L3)}

X = torch.tensor(E[[d[0] for d in data]], device=dev)
y1 = torch.tensor([i1[d[1]] for d in data], device=dev)
y2 = torch.tensor([i2[d[2]] for d in data], device=dev)

class MLP(nn.Module):
    def __init__(s, di, no, h=384):
        super().__init__(); s.n = nn.Sequential(nn.Linear(di,h), nn.GELU(), nn.Dropout(0.2),
                                               nn.Linear(h,h//2), nn.GELU(), nn.Dropout(0.2),
                                               nn.Linear(h//2,no))
    def forward(s,x): return s.n(x)

def train(x, y, no, ep=60, seed=0):
    torch.manual_seed(seed); m = MLP(x.shape[1], no).to(dev)
    opt = torch.optim.AdamW(m.parameters(), lr=1e-3, weight_decay=1e-2)
    lf = nn.CrossEntropyLoss()
    for _ in range(ep):
        m.train(); perm = torch.randperm(len(x), device=dev)
        for b in range(0, len(x), 128):
            idx = perm[b:b+128]; loss = lf(m(x[idx]), y[idx])
            opt.zero_grad(); loss.backward(); opt.step()
    return m

@torch.no_grad()
def probs(m, x):
    m.eval(); return torch.cat([m(x[b:b+512]) for b in range(0,len(x),512)]).softmax(-1)

m1 = train(X, y1, len(L1))
p1 = probs(m1, X)

print("\n" + "=" * 86)
print("实验 4（代理）：L1 头是否具备「多学科激活」能力")
print("=" * 86)
for K in (3, 5, 10):
    topk = torch.argsort(-p1, 1)[:, :K]
    n_dom = [(set(topk[i].tolist()) and len(set(topk[i].tolist()))) for i in range(len(topk))]
    # 用概率阈值看「有几个学科被真实激活」
    act = [(p1[i] >= 0.1).sum().item() for i in range(len(p1))]
    hard = [(p1[i] >= 0.3).sum().item() for i in range(len(p1))]
    print(f"  top-{K:<2d}: 候选数 {np.mean(n_dom):.2f}")
    print(f"         概率≥0.10 的学科数 均值 {np.mean(act):.2f}  最高 {max(act)}")
    print(f"         概率≥0.30 的学科数 均值 {np.mean(hard):.2f}  最高 {max(hard)}")
print("  -> 若「≥0.1 的学科数」普遍为 1–2，说明单标签交叉熵训练出的头天然只激活一个学科，")
print("     无法承担多标签/缺口报告；必须改用多标签(BCE)目标 + 跨学科标注。")

print("\n" + "=" * 86)
print("实验 3：隐藏维度基线（用 58 题人工标注 necessary_l1）")
print("=" * 86)
ann = list(csv.DictReader(open(ROOT/"ann"/"necessary_domains.final.csv", encoding="utf-8-sig")))
need = {r["qid"]: [x for x in (r.get("necessary_l1") or r.get("necessary_domains") or "").split(";") if x]
        for r in ann}
avail = [q for q in need if q in pos]
print(f"  标注题 {len(need)}，其中在向量索引内 {len(avail)}")
def to_dom(x):
    """把标注里的学科名折算成门类，与 L1 输出对齐。"""
    a = ancestors(x)
    if len(a) == 0: return x            # 本身是门类
    return a[-1]

crossq = []
same_level = 0
for q in avail:
    labs = need[q]
    l1, l2, _ = path3(rows[q])
    if not l1: continue
    doms = {to_dom(x) for x in labs}
    others = sorted(doms - {l1})
    if others:
        crossq.append((q, l1, labs, others))
    else:
        same_level += 1
print(f"  折算到门类后：单一门类 {same_level} 题；需要额外门类 {len(crossq)} 题")

if crossq:
    idx = [DATA_ROW[pos[q]] for q, *_ in crossq if pos[q] in DATA_ROW]
    crossq = [c for c in crossq if pos[c[0]] in DATA_ROW]
    pp = p1.cpu().numpy()[idx]
    for K in (3, 5, 10):
        hit = 0
        for j, (q, l1, labs, others) in enumerate(crossq):
            topk = set(np.argsort(-pp[j])[:K].tolist())
            names = {L1[i] for i in topk}
            hit += bool(names & set(others))
        print(f"  隐藏维度学科出现在门类 top-{K} 的题：{hit}/{len(crossq)}")
    print()
    for q, l1, labs, others in crossq[:10]:
        print(f"    {q:28s} 表面={l1:6s} 需要={','.join(others)}")
else:
    print("  无可评测样本")
