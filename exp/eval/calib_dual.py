import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
"""标定双通道阈值 tau：在「同分布 val + 跨域 test」混合集上最大化混合 recall@K。"""
import json, os, sys, random, pathlib
os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")
os.environ.setdefault("HF_HOME", _R(r".hf_cache"))
sys.path.insert(0, _ROOT_S)
import numpy as np, torch, torch.nn as nn
from torch.utils.data import Dataset, DataLoader
from transformers import AutoTokenizer, AutoModel
from data.mtl_data import build
from core import project

ENC = "BAAI/bge-small-zh-v1.5"; CACHE = _R(r".hf_cache")
MAXLEN, BS, EPOCHS, SEED = 256, 32, 6, 20260501
random.seed(SEED); np.random.seed(SEED); torch.manual_seed(SEED)
dev = "cuda"
samples, stat = build()
labels = stat["labels"]; L = len(labels)
tok = AutoTokenizer.from_pretrained(ENC, cache_dir=CACHE)


class DS(Dataset):
    def __init__(self, rows): self.r = rows
    def __len__(self): return len(self.r)
    def __getitem__(self, i):
        e = tok(self.r[i]["text"], truncation=True, max_length=MAXLEN,
                padding="max_length", return_tensors="pt")
        return {"ids": e["input_ids"][0], "mask": e["attention_mask"][0],
                "y": torch.tensor(self.r[i]["y_disc"])}


class Gate(nn.Module):
    def __init__(self):
        super().__init__()
        self.enc = AutoModel.from_pretrained(ENC, cache_dir=CACHE)
        self.head = nn.Linear(self.enc.config.hidden_size, L)
    def forward(self, ids, mask):
        return self.head(self.enc(input_ids=ids, attention_mask=mask).last_hidden_state[:, 0])


ceval = [s for s in samples if s["source"] == "ceval" and s["y_disc"] >= 0]
_B = {s["qid"]: _stable_bucket(s["qid"]) for s in ceval}
tr = [s for s in ceval if _B[s["qid"]] >= 15]
va = [s for s in ceval if _B[s["qid"]] < 15]

def _stable_bucket(qid, mod: int = 100) -> int:
    """qid 的稳定分桶。

    C-083：Python 的 hash() 对 str 逐进程加盐，同一 qid 在两个进程里落不同折
    （实测 MTL 验证集从 429 题变成 441 题），固定随机种子也治不了。
    """
    import hashlib
    return int(hashlib.md5(str(qid).encode("utf-8")).hexdigest()[:8], 16) % mod

ood = [s for s in samples if s["source"] in ("math500", "mmlupro") and s["y_disc"] >= 0]
print(f"ceval train={len(tr)} val={len(va)}  ood={len(ood)}")

m = Gate().to(dev)
opt = torch.optim.AdamW([{"params": m.enc.parameters(), "lr": 2e-5},
                         {"params": m.head.parameters(), "lr": 1e-3}], weight_decay=0.01)
dl = DataLoader(DS(tr), batch_size=BS, shuffle=True)
for ep in range(EPOCHS):
    m.train(); tot = nb = 0
    for b in dl:
        y = b["y"].to(dev)
        loss = nn.functional.cross_entropy(m(b["ids"].to(dev), b["mask"].to(dev)), y)
        opt.zero_grad(); loss.backward(); opt.step(); tot += float(loss.detach()); nb += 1
    print(f"  ep{ep+1} loss={tot/max(nb,1):.4f}", flush=True)


@torch.no_grad()
def probs(rows):
    m.eval(); out = []
    dl = DataLoader(DS(rows), batch_size=64)
    for b in dl:
        out.append(m(b["ids"].to(dev), b["mask"].to(dev)).softmax(-1).cpu().numpy())
    return np.concatenate(out)


P_va, P_ood = probs(va), probs(ood)
conf_va, conf_ood = P_va.max(1), P_ood.max(1)
print(f"\n置信度: 同分布 mean={conf_va.mean():.3f} 跨域 mean={conf_ood.mean():.3f}")
print(f"  AUC 式分离: 同分布 P(conf>0.5)={np.mean(conf_va>0.5):.2f} "
      f"跨域 P(conf>0.5)={np.mean(conf_ood>0.5):.2f}")

z = np.load(_R(r"data\taxonomy.npz"), allow_pickle=True)
tl = [str(x) for x in z["labels"]]; l2i = {l: i for i, l in enumerate(tl)}
sub = z["emb"].astype(np.float32)[[l2i[l] for l in labels if l in l2i]]


def zs_rank(rows, k=5):
    qv = project.embed([r["text"] for r in rows])
    S = qv @ sub.T
    order = np.argsort(-S, axis=1)[:, :k]
    return [[labels[j] for j in row] for row in order]


def recall(preds, rows, k=5):
    hit = [1 if rows[i]["y_disc"] >= 0 and labels[rows[i]["y_disc"]] in preds[i] else 0
           for i in range(len(rows))]
    return float(np.mean(hit))


rows = va + ood
P_all = np.vstack([P_va, P_ood]); conf = P_all.max(1)
gate_pred = [[labels[j] for j in row] for row in np.argsort(-P_all, axis=1)[:, :5]]
zs_pred = zs_rank(rows, 5)
print(f"\n混合集 n={len(rows)}  gate R@5={recall(gate_pred, rows):.3f}  "
      f"zeroshot R@5={recall(zs_pred, rows):.3f}")

best = (None, -1)
for tau in np.linspace(0.2, 0.95, 31):
    preds = [gate_pred[i] if conf[i] >= tau else zs_pred[i] for i in range(len(rows))]
    r = recall(preds, rows)
    if r > best[1]:
        best = (float(tau), r)
print(f"最优 tau={best[0]:.2f}  混合 R@5={best[1]:.3f}")
preds = [gate_pred[i] if conf[i] >= best[0] else zs_pred[i] for i in range(len(rows))]
used_gate = sum(1 for c in conf if c >= best[0])
print(f"  走门控比例={used_gate/len(rows):.1%}  同分布段 R@5={recall(preds[:len(va)], rows[:len(va)]):.3f}  "
      f"跨域段 R@5={recall(preds[len(va):], rows[len(va):]):.3f}")

out = pathlib.Path(_R(r"models\gate-mtl"))
torch.save({"state_dict": m.state_dict(), "labels": labels, "enc": ENC, "tau": best[0]},
           out / "gate_ceval.pt")
(out / "dual_channel.json").write_text(json.dumps({
    "tau": best[0], "mixed_recall5": best[1], "gate_ratio": used_gate / len(rows),
    "conf_indist_mean": float(conf_va.mean()), "conf_ood_mean": float(conf_ood.mean()),
    "gate_r5_mixed": recall(gate_pred, rows), "zero_r5_mixed": recall(zs_pred, rows),
}, ensure_ascii=False, indent=2), encoding="utf-8")
print("saved gate_ceval.pt + dual_channel.json")
