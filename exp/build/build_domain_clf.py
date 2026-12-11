import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
"""训练门类分类器（L2 域判定）。必须在全部门类上训练，置信度才可跨域比较。"""
import json, os, sys, random, pathlib, collections
os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")
os.environ.setdefault("HF_HOME", _R(r".hf_cache"))
sys.path.insert(0, _ROOT_S)
import numpy as np, torch, torch.nn as nn
from torch.utils.data import Dataset, DataLoader
from transformers import AutoTokenizer, AutoModel
from data.mtl_data import CEVAL_MAP
from data.taxonomy import ancestors

ENC = "BAAI/bge-small-zh-v1.5"; CACHE = _R(r".hf_cache")
MAXLEN, BS, EPOCHS, SEED = 256, 32, 8, 20260501
OUT = pathlib.Path(_R(r"models\gate-mtl"))
random.seed(SEED); np.random.seed(SEED); torch.manual_seed(SEED)
dev = "cuda"

rows = [json.loads(l) for l in open(_R(r"data\questions.jsonl"), encoding="utf-8")]
cev = [r for r in rows if r["source"] == "ceval"]
for r in cev:
    s = (r.get("meta") or {}).get("subject_key")
    t = CEVAL_MAP.get(s); a = ancestors(t) if t else []
    r["_door"] = a[-1] if a else "其他"

cnt = collections.Counter(r["_door"] for r in cev)
DOORS = [d for d, c in cnt.items() if c >= 40]
print("门类:", {d: cnt[d] for d in DOORS})
rs = [r for r in cev if r["_door"] in DOORS]
lab2i = {d: i for i, d in enumerate(sorted(DOORS))}
print(f"样本 {len(rs)}  门类 {len(lab2i)}  随机基线 {1/len(lab2i):.3f}")

tok = AutoTokenizer.from_pretrained(ENC, cache_dir=CACHE)


class DS(Dataset):
    def __init__(self, r): self.r = r
    def __len__(self): return len(self.r)
    def __getitem__(self, i):
        e = tok(self.r[i]["question"][:600], truncation=True, max_length=MAXLEN,
                padding="max_length", return_tensors="pt")
        return {"ids": e["input_ids"][0], "mask": e["attention_mask"][0],
                "y": torch.tensor(lab2i[self.r[i]["_door"]])}


class Net(nn.Module):
    def __init__(self, n):
        super().__init__()
        self.enc = AutoModel.from_pretrained(ENC, cache_dir=CACHE)
        self.head = nn.Linear(self.enc.config.hidden_size, n)
    def forward(self, ids, mask):
        return self.head(self.enc(input_ids=ids, attention_mask=mask).last_hidden_state[:, 0])


tr = [r for r in rs if (hash(r["qid"]) % 100) >= 25]
te = [r for r in rs if (hash(r["qid"]) % 100) < 25]
m = Net(len(lab2i)).to(dev)
opt = torch.optim.AdamW([{"params": m.enc.parameters(), "lr": 2e-5},
                         {"params": m.head.parameters(), "lr": 1e-3}], weight_decay=0.01)
for ep in range(EPOCHS):
    m.train()
    for b in DataLoader(DS(tr), batch_size=BS, shuffle=True):
        y = b["y"].to(dev)
        loss = nn.functional.cross_entropy(m(b["ids"].to(dev), b["mask"].to(dev)), y)
        opt.zero_grad(); loss.backward(); opt.step()

@torch.no_grad()
def ev(rows_):
    m.eval(); P, Y = [], []
    for b in DataLoader(DS(rows_), batch_size=64, shuffle=False):
        P.append(m(b["ids"].to(dev), b["mask"].to(dev)).softmax(-1).cpu().numpy())
        Y.append(b["y"].numpy())
    P, Y = np.concatenate(P), np.concatenate(Y)
    return float((P.argmax(1) == Y).mean()), float(P.max(1).mean()), P, Y

a_in, c_in, _, _ = ev(te)
print(f"\n门类分类器: 域内(ceval) acc={a_in:.3f} (随机 {1/len(lab2i):.3f}) 平均置信={c_in:.3f}")

inv = {i: d for d, i in lab2i.items()}
torch.save({"state_dict": m.state_dict(), "labels": [inv[i] for i in range(len(lab2i))],
            "enc": ENC, "chance": 1 / len(lab2i), "acc": a_in}, OUT / "gate_domain_clf.pt")
print("saved gate_domain_clf.pt")

# 用 math500/mmlupro 检验「跨源时门类判定是否退化」
oth = [r for r in rows if r["source"] in ("math500", "mmlupro") and r.get("surface_domain")]
# C-083：原写法 oth[:300] 在当前题库顺序下 300/300 全是 MATH-500，
# 于是"跨源"名义上含 MATH+MMLU-Pro，实际只测了 MATH。
_by_src = {}
for _r in oth:
    _by_src.setdefault(_r["source"], []).append(_r)
_per = max(1, 300 // max(1, len(_by_src)))
oth = [r for src in sorted(_by_src) for r in _by_src[src][:_per]]
print(f"跨源抽样：{ {src: min(len(v), _per) for src, v in _by_src.items()} }  共 {len(oth)} 条")
e2 = tok([r["question"][:600] for r in oth], truncation=True, max_length=MAXLEN,
         padding=True, return_tensors="pt").to(dev)
with torch.no_grad():
    P2 = m(e2["input_ids"], e2["attention_mask"]).softmax(-1).cpu().numpy()
print(f"跨源(math500+mmlupro) 平均置信={P2.max(1).mean():.3f}  "
      f"低置信率(<0.5)={float((P2.max(1)<0.5).mean()):.1%}")
