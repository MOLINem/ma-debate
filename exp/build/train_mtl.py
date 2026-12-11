import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
"""第一层门控 MTL 训练：共享编码器 + 三个头（学科/答案类型/难度）。

对照实验：同一切分上，比较「学出来的门控」vs「零样本分类法投影」。
"""
import json, os, sys, random, pathlib
os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")
os.environ.setdefault("HF_HOME", _R(r".hf_cache"))
sys.path.insert(0, _ROOT_S)
import numpy as np
import torch
import torch.nn as nn
from torch.utils.data import Dataset, DataLoader
from transformers import AutoTokenizer, AutoModel
from data.mtl_data import build

SEED = 20260501
ENC = "BAAI/bge-small-zh-v1.5"
CACHE = _R(r".hf_cache")
OUTD = pathlib.Path(_R(r"models\gate-mtl"))
MAXLEN = 256
BS = 32
EPOCHS = 5
random.seed(SEED); np.random.seed(SEED); torch.manual_seed(SEED)

samples, stat = build()
L = stat["n_labels"]
AT = 4
DIFF = 5


def split_of(qid):
    return "val" if _stable_bucket(qid) < 15 else "train"

def _stable_bucket(qid, mod: int = 100) -> int:
    """qid 的稳定分桶。

    C-083：Python 的 hash() 对 str 逐进程加盐，同一 qid 在两个进程里落不同折
    （实测 MTL 验证集从 429 题变成 441 题），固定随机种子也治不了。
    """
    import hashlib
    return int(hashlib.md5(str(qid).encode("utf-8")).hexdigest()[:8], 16) % mod



tr = [s for s in samples if split_of(s["qid"]) == "train"]
va = [s for s in samples if split_of(s["qid"]) == "val"]
print(f"train={len(tr)} val={len(va)}  学科类={L}")

tok = AutoTokenizer.from_pretrained(ENC, cache_dir=CACHE)


class DS(Dataset):
    def __init__(self, rows):
        self.rows = rows
    def __len__(self):
        return len(self.rows)
    def __getitem__(self, i):
        r = self.rows[i]
        e = tok(r["text"], truncation=True, max_length=MAXLEN, padding="max_length",
                return_tensors="pt")
        return {"ids": e["input_ids"][0], "mask": e["attention_mask"][0],
                "y_disc": torch.tensor(r["y_disc"]), "y_at": torch.tensor(r["y_at"]),
                "y_diff": torch.tensor(r["y_diff"]), "idx": i}


class GateMTL(nn.Module):
    def __init__(self):
        super().__init__()
        self.enc = AutoModel.from_pretrained(ENC, cache_dir=CACHE)
        h = self.enc.config.hidden_size
        self.drop = nn.Dropout(0.1)
        self.head_disc = nn.Linear(h, L)
        self.head_at = nn.Linear(h, AT)
        self.head_diff = nn.Linear(h, DIFF)

    def forward(self, ids, mask):
        o = self.enc(input_ids=ids, attention_mask=mask).last_hidden_state[:, 0]
        o = self.drop(o)
        return self.head_disc(o), self.head_at(o), self.head_diff(o)


def masked_ce(logits, y, weight=1.0):
    m = y >= 0
    if m.sum() == 0:
        return torch.zeros((), device=logits.device)
    return weight * nn.functional.cross_entropy(logits[m], y[m])


dev = "cuda"
model = GateMTL().to(dev)
opt = torch.optim.AdamW([
    {"params": model.enc.parameters(), "lr": 2e-5},
    {"params": list(model.head_disc.parameters()) + list(model.head_at.parameters())
     + list(model.head_diff.parameters()), "lr": 1e-3},
], weight_decay=0.01)
dl = DataLoader(DS(tr), batch_size=BS, shuffle=True, num_workers=0)
scaler = torch.cuda.amp.GradScaler()

for ep in range(EPOCHS):
    model.train(); tot = 0.0; nb = 0
    for b in dl:
        ids = b["ids"].to(dev); mask = b["mask"].to(dev)
        yd = b["y_disc"].to(dev); ya = b["y_at"].to(dev); yf = b["y_diff"].to(dev)
        with torch.cuda.amp.autocast():
            ld, la, lf = model(ids, mask)
            loss = masked_ce(ld, yd, 1.0) + masked_ce(la, ya, 0.3) + masked_ce(lf, yf, 0.2)
            loss = loss / 1.5
        opt.zero_grad(); scaler.scale(loss).backward(); scaler.step(opt); scaler.update()
        tot += float(loss); nb += 1
    print(f"  epoch {ep+1}/{EPOCHS} loss={tot/max(nb,1):.4f}", flush=True)


@torch.no_grad()
def evaluate():
    model.eval()
    vdl = DataLoader(DS(va), batch_size=64, shuffle=False)
    preds_d, ys_d, preds_a, ys_a = [], [], [], []
    for b in vdl:
        ld, la, _ = model(b["ids"].to(dev), b["mask"].to(dev))
        preds_d.append(ld.argmax(-1).cpu()); ys_d.append(b["y_disc"])
        preds_a.append(la.argmax(-1).cpu()); ys_a.append(b["y_at"])
    pd_ = torch.cat(preds_d).numpy(); yd_ = torch.cat(ys_d).numpy()
    pa_ = torch.cat(preds_a).numpy(); ya_ = torch.cat(ys_a).numpy()
    m = yd_ >= 0
    acc_d = float((pd_[m] == yd_[m]).mean())
    m2 = ya_ >= 0
    acc_a = float((pa_[m2] == ya_[m2]).mean())
    # macro F1
    f1s = []
    # C-083：y_disc=-1 是"无标签"，不是"第 -1 类"。旧写法把 (pred==c & y==-1)
    # 全算成 c 的 FP，压低了归档 macro-F1。
    _lab = yd_ >= 0
    pd_, yd_ = pd_[_lab], yd_[_lab]
    for c in range(L):
        tp = int(((pd_ == c) & (yd_ == c)).sum()); fp = int(((pd_ == c) & (yd_ != c)).sum())
        fn = int(((pd_ != c) & (yd_ == c)).sum())
        if tp + fp + fn == 0:
            continue
        p = tp / (tp + fp) if tp + fp else 0.0; r = tp / (tp + fn) if tp + fn else 0.0
        f1s.append(2 * p * r / (p + r) if p + r else 0.0)
    return acc_d, float(np.mean(f1s)), acc_a, int(m.sum())


acc_d, f1_d, acc_a, n_d = evaluate()
print(f"\nMTL 门控: 学科 top1={acc_d:.3f}  macroF1={f1_d:.3f} (n={n_d})  答案类型 acc={acc_a:.3f}")

# ---------------- 零样本基线：同一切分 ----------------
sys.path.insert(0, _ROOT_S)
from core import project
labels = stat["labels"]
z = np.load(_R(r"data\taxonomy.npz"), allow_pickle=True)
tl = [str(x) for x in z["labels"]]
l2i = {l: i for i, l in enumerate(tl)}
emb = z["emb"].astype(np.float32)
keep = [(i, l2i[l]) for i, l in enumerate(labels) if l in l2i]
lidx = [k[1] for k in keep]
sub = emb[lidx]
txts = [s["text"] for s in va]
qv = project.embed(txts)
S = qv @ sub.T
zp = S.argmax(1)
yd_ = np.array([s["y_disc"] for s in va])
m = yd_ >= 0
acc_z = float((zp[m] == yd_[m]).mean())
print(f"零样本投影: 学科 top1={acc_z:.3f} (同一 val, n={int(m.sum())})")

print(f"\n>>> 门控 vs 零样本: {acc_d:.3f} vs {acc_z:.3f}  "
      f"增益 {acc_d-acc_z:+.3f} ({'学出来更好' if acc_d>acc_z else '未提升'})")

OUTD.mkdir(parents=True, exist_ok=True)
torch.save({"state_dict": model.state_dict(), "labels": labels, "enc": ENC},
           OUTD / "gate_mtl.pt")
(OUTD / "report.json").write_text(json.dumps({
    "n_train": len(tr), "n_val": len(va), "n_labels": L,
    "mtl_disc_top1": acc_d, "mtl_disc_macroF1": f1_d, "mtl_at_acc": acc_a,
    "zeroshot_disc_top1": acc_z, "gain": acc_d - acc_z,
}, ensure_ascii=False, indent=2), encoding="utf-8")
print(f"saved -> {OUTD}")
