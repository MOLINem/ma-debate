import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
"""L2/L3 门控：本域内区分 vs 跨域无知（用置信度塌陷度量，不用准确率）。"""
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
random.seed(SEED); np.random.seed(SEED); torch.manual_seed(SEED)
dev = "cuda"

rows = [json.loads(l) for l in open(_R(r"data\questions.jsonl"), encoding="utf-8")]
cev = [r for r in rows if r["source"] == "ceval"]
for r in cev:
    r["_subj"] = (r.get("meta") or {}).get("subject_key")
    tgt = CEVAL_MAP.get(r["_subj"])
    anc = ancestors(tgt) if tgt else []
    r["_door"] = anc[-1] if anc else "其他"

grp = collections.defaultdict(set); cnt = collections.Counter()
for r in cev:
    grp[r["_door"]].add(r["_subj"]); cnt[r["_door"]] += 1
print("门类 -> 学科数 / 题量:")
for d in sorted(grp, key=lambda x: -cnt[x]):
    print(f"  {d:8s} {len(grp[d]):2d} 学科  {cnt[d]:4d} 题")

DOMAINS = [d for d in grp if d != "其他" and len(grp[d]) >= 3 and cnt[d] >= 120]
print(f"\n选定域（排除'其他'，要求≥3学科且≥120题）: {DOMAINS}")

tok = AutoTokenizer.from_pretrained(ENC, cache_dir=CACHE)


class TextDS(Dataset):
    def __init__(self, rs): self.r = rs
    def __len__(self): return len(self.r)
    def __getitem__(self, i):
        e = tok(self.r[i]["question"][:600], truncation=True, max_length=MAXLEN,
                padding="max_length", return_tensors="pt")
        return {"ids": e["input_ids"][0], "mask": e["attention_mask"][0]}


class LabDS(TextDS):
    def __init__(self, rs, lab2i):
        super().__init__(rs); self.lab2i = lab2i
    def __getitem__(self, i):
        d = super().__getitem__(i)
        d["y"] = torch.tensor(self.lab2i[self.r[i]["_subj"]])
        return d


class Gate(nn.Module):
    def __init__(self, n):
        super().__init__()
        self.enc = AutoModel.from_pretrained(ENC, cache_dir=CACHE)
        self.head = nn.Linear(self.enc.config.hidden_size, n)
    def forward(self, ids, mask):
        return self.head(self.enc(input_ids=ids, attention_mask=mask).last_hidden_state[:, 0])


@torch.no_grad()
def infer(m, rs):
    m.eval(); P = []
    for b in DataLoader(TextDS(rs), batch_size=64, shuffle=False):
        P.append(m(b["ids"].to(dev), b["mask"].to(dev)).softmax(-1).cpu().numpy())
    return np.concatenate(P)


def run(domain, tr, te, other):
    subs = sorted({r["_subj"] for r in tr})
    lab2i = {s: i for i, s in enumerate(subs)}
    m = Gate(len(subs)).to(dev)
    opt = torch.optim.AdamW([{"params": m.enc.parameters(), "lr": 2e-5},
                             {"params": m.head.parameters(), "lr": 1e-3}], weight_decay=0.01)
    for ep in range(EPOCHS):
        m.train()
        for b in DataLoader(LabDS(tr, lab2i), batch_size=BS, shuffle=True):
            y = b["y"].to(dev)
            loss = nn.functional.cross_entropy(m(b["ids"].to(dev), b["mask"].to(dev)), y)
            opt.zero_grad(); loss.backward(); opt.step()
    P_in = infer(m, te)
    y = np.array([lab2i[r["_subj"]] for r in te])
    acc = float((P_in.argmax(1) == y).mean())
    conf_in = float(P_in.max(1).mean())
    P_out = infer(m, other)
    conf_out = float(P_out.max(1).mean())
    low_in = float(np.mean(P_in.max(1) < 0.5))
    low_out = float(np.mean(P_out.max(1) < 0.5))
    chance = 1.0 / len(subs)
    print(f"\n[{domain}] 域内学科={len(subs)} 随机基线={chance:.3f}")
    print(f"   本域内  R@1={acc:.3f}  平均置信={conf_in:.3f}  低置信率={low_in:.1%}")
    print(f"   跨域输入 平均置信={conf_out:.3f}  低置信率={low_out:.1%}  "
          f"→ 塌陷 {(conf_in-conf_out):+.3f}")
    return {"domain": domain, "n_subjects": len(subs), "chance": chance,
            "in_domain_r1": acc, "conf_in": conf_in, "conf_out": conf_out,
            "conf_drop": conf_in - conf_out, "low_conf_in": low_in, "low_conf_out": low_out}


res = []
for d in DOMAINS:
    rs = [r for r in cev if r["_door"] == d]
    tr = [r for r in rs if (hash(r["qid"]) % 100) >= 25]
    te = [r for r in rs if (hash(r["qid"]) % 100) < 25]
    other = [r for r in cev if r["_door"] != d]
    random.shuffle(other); other = other[:300]
    if len(tr) < 60 or len(te) < 20:
        print(f"  跳过 {d}: train={len(tr)} test={len(te)}")
        continue
    res.append(run(d, tr, te, other))

print("\n" + "=" * 70)
print("L2/L3 判据：域内 R@1 显著高于随机，且跨域输入置信度显著塌陷")
print("=" * 70)
for r in res:
    print(f"  {r['domain']:8s} 域内R@1={r['in_domain_r1']:.3f}(随机{r['chance']:.3f})  "
          f"置信 {r['conf_in']:.3f}→{r['conf_out']:.3f} 塌陷{r['conf_drop']:+.3f}")
pathlib.Path(_R(r"models\gate-mtl\l2l3.json")).write_text(
    json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
print("saved")
