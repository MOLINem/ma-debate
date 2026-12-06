import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
"""门控的诚实评估：recall@K + 跨数据源泛化。"""
import json, os, sys, random, pathlib
os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")
os.environ.setdefault("HF_HOME", _R(r".hf_cache"))
sys.path.insert(0, _ROOT_S)
import numpy as np, torch, torch.nn as nn
from torch.utils.data import Dataset, DataLoader
from transformers import AutoTokenizer, AutoModel
from data.mtl_data import build
from core import project

SEED = 20260501
ENC = "BAAI/bge-small-zh-v1.5"; CACHE = _R(r".hf_cache")
MAXLEN, BS, EPOCHS = 256, 32, 6
random.seed(SEED); np.random.seed(SEED); torch.manual_seed(SEED)
dev = "cuda"
samples, stat = build()
L = stat["n_labels"]; labels = stat["labels"]

tok = AutoTokenizer.from_pretrained(ENC, cache_dir=CACHE)


class DS(Dataset):
    def __init__(self, rows):
        self.r = rows
    def __len__(self): return len(self.r)
    def __getitem__(self, i):
        r = self.r[i]
        e = tok(r["text"], truncation=True, max_length=MAXLEN, padding="max_length",
                return_tensors="pt")
        return {"ids": e["input_ids"][0], "mask": e["attention_mask"][0],
                "y": torch.tensor(r["y_disc"])}


class Gate(nn.Module):
    def __init__(self):
        super().__init__()
        self.enc = AutoModel.from_pretrained(ENC, cache_dir=CACHE)
        h = self.enc.config.hidden_size
        self.drop = nn.Dropout(0.1); self.head = nn.Linear(h, L)
    def forward(self, ids, mask):
        o = self.enc(input_ids=ids, attention_mask=mask).last_hidden_state[:, 0]
        return self.head(self.drop(o))


def train(rows, tag):
    m = Gate().to(dev)
    opt = torch.optim.AdamW([{"params": m.enc.parameters(), "lr": 2e-5},
                             {"params": m.head.parameters(), "lr": 1e-3}], weight_decay=0.01)
    dl = DataLoader(DS(rows), batch_size=BS, shuffle=True)
    for ep in range(EPOCHS):
        m.train(); tot = nb = 0
        for b in dl:
            y = b["y"].to(dev); mk = y >= 0
            if mk.sum() == 0: continue
            logits = m(b["ids"].to(dev), b["mask"].to(dev))
            loss = nn.functional.cross_entropy(logits[mk], y[mk])
            opt.zero_grad(); loss.backward(); opt.step()
            tot += float(loss.detach()); nb += 1
    print(f"  [{tag}] trained, last loss={tot/max(nb,1):.4f}", flush=True)
    return m


@torch.no_grad()
def rank_gate(m, rows, ks=(1, 3, 5)):
    m.eval(); dl = DataLoader(DS(rows), batch_size=64)
    P = []
    for b in dl:
        P.append(m(b["ids"].to(dev), b["mask"].to(dev)).softmax(-1).cpu().numpy())
    P = np.concatenate(P)
    y = np.array([r["y_disc"] for r in rows]); mk = y >= 0
    out = {}
    for k in ks:
        topk = np.argsort(-P, axis=1)[:, :k]
        hit = np.array([y[i] in topk[i] for i in range(len(y))])
        out[f"recall@{k}"] = float(hit[mk].mean())
    return out, P, y, mk


z = np.load(_R(r"data\taxonomy.npz"), allow_pickle=True)
tl = [str(x) for x in z["labels"]]; l2i = {l: i for i, l in enumerate(tl)}
emb = z["emb"].astype(np.float32)
keep = [(i, l2i[l]) for i, l in enumerate(labels) if l in l2i]
sub = emb[[k[1] for k in keep]]


def rank_zero(rows, ks=(1, 3, 5)):
    qv = project.embed([r["text"] for r in rows])
    S = qv @ sub.T
    y = np.array([r["y_disc"] for r in rows]); mk = y >= 0
    out = {}
    for k in ks:
        topk = np.argsort(-S, axis=1)[:, :k]
        hit = np.array([y[i] in topk[i] for i in range(len(y))])
        out[f"recall@{k}"] = float(hit[mk].mean())
    return out, mk


print("=" * 70)
print("A. 同源随机切分（有泄漏，作上界看）")
print("=" * 70)
tr = [s for s in samples if (hash(s["qid"]) % 100) >= 15]
va = [s for s in samples if (hash(s["qid"]) % 100) < 15]
m = train(tr, "insource")
g, _, _, _ = rank_gate(m, va); zs, _ = rank_zero(va)
print(f"  门控   : " + "  ".join(f"{k}={v:.3f}" for k, v in g.items()))
print(f"  零样本 : " + "  ".join(f"{k}={v:.3f}" for k, v in zs.items()))

print("\n" + "=" * 70)
print("B. 跨源泛化：只用 ceval 训练，在 math500+mmlupro 上测")
print("=" * 70)
tr2 = [s for s in samples if s["source"] == "ceval"]
va2 = [s for s in samples if s["source"] in ("math500", "mmlupro")]
print(f"  train(ceval)={len(tr2)}  test={len(va2)}")
m2 = train(tr2, "crosssource")
g2, _, _, _ = rank_gate(m2, va2); zs2, _ = rank_zero(va2)
print(f"  门控   : " + "  ".join(f"{k}={v:.3f}" for k, v in g2.items()))
print(f"  零样本 : " + "  ".join(f"{k}={v:.3f}" for k, v in zs2.items()))

print("\n" + "=" * 70)
print("C. 反向：用 math500+mmlupro 训练，在 ceval 上测")
print("=" * 70)
m3 = train(va2, "reverse")
g3, _, _, _ = rank_gate(m3, tr2)
zs3, _ = rank_zero(tr2)
print(f"  门控   : " + "  ".join(f"{k}={v:.3f}" for k, v in g3.items()))
print(f"  零样本 : " + "  ".join(f"{k}={v:.3f}" for k, v in zs3.items()))

pathlib.Path(_R(r"models\gate-mtl\eval_recall.json")).write_text(json.dumps({
    "insource": {"gate": g, "zero": zs},
    "cross_ceval2others": {"gate": g2, "zero": zs2},
    "cross_others2ceval": {"gate": g3, "zero": zs3},
}, ensure_ascii=False, indent=2), encoding="utf-8")
print("\nsaved eval_recall.json")
