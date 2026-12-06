import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
"""为每个领域训练并保存 L2/L3 门控，供三通道分发加载。"""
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
    r["_subj"] = (r.get("meta") or {}).get("subject_key")
    tgt = CEVAL_MAP.get(r["_subj"])
    a = ancestors(tgt) if tgt else []
    r["_door"] = a[-1] if a else "其他"

grp = collections.defaultdict(set); cnt = collections.Counter()
for r in cev:
    grp[r["_door"]].add(r["_subj"]); cnt[r["_door"]] += 1
DOMAINS = [d for d in grp if d != "其他" and len(grp[d]) >= 3 and cnt[d] >= 100]
print("训练域:", DOMAINS)

tok = AutoTokenizer.from_pretrained(ENC, cache_dir=CACHE)


class DS(Dataset):
    def __init__(self, rs, lab2i): self.r, self.lab2i = rs, lab2i
    def __len__(self): return len(self.r)
    def __getitem__(self, i):
        e = tok(self.r[i]["question"][:600], truncation=True, max_length=MAXLEN,
                padding="max_length", return_tensors="pt")
        return {"ids": e["input_ids"][0], "mask": e["attention_mask"][0],
                "y": torch.tensor(self.lab2i[self.r[i]["_subj"]])}


class Gate(nn.Module):
    def __init__(self, n):
        super().__init__()
        self.enc = AutoModel.from_pretrained(ENC, cache_dir=CACHE)
        self.head = nn.Linear(self.enc.config.hidden_size, n)
    def forward(self, ids, mask):
        return self.head(self.enc(input_ids=ids, attention_mask=mask).last_hidden_state[:, 0])


registry = {}
for d in DOMAINS:
    rs = [r for r in cev if r["_door"] == d]
    if len(rs) < 80:
        continue
    subs = sorted({r["_subj"] for r in rs})
    lab2i = {s: i for i, s in enumerate(subs)}
    m = Gate(len(subs)).to(dev)
    opt = torch.optim.AdamW([{"params": m.enc.parameters(), "lr": 2e-5},
                             {"params": m.head.parameters(), "lr": 1e-3}], weight_decay=0.01)
    for ep in range(EPOCHS):
        m.train()
        for b in DataLoader(DS(rs, lab2i), batch_size=BS, shuffle=True):
            y = b["y"].to(dev)
            loss = nn.functional.cross_entropy(m(b["ids"].to(dev), b["mask"].to(dev)), y)
            opt.zero_grad(); loss.backward(); opt.step()
    m.eval()
    torch.save({"state_dict": m.state_dict(), "labels": subs, "enc": ENC,
                "domain": d, "n_train": len(rs)},
               OUT / f"gate_domain_{d}.pt")
    registry[d] = {"file": f"gate_domain_{d}.pt", "n_subjects": len(subs),
                   "subjects": subs, "n_train": len(rs)}
    print(f"  {d}: 学科{len(subs)} 样本{len(rs)} -> saved", flush=True)

(OUT / "domain_registry.json").write_text(json.dumps(registry, ensure_ascii=False, indent=2),
                                          encoding="utf-8")
print("\nregistry:", json.dumps({k: v["n_subjects"] for k, v in registry.items()}, ensure_ascii=False))
