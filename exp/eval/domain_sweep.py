import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
"""§8 扩展：为每个可用门类训练域内 L2/L3 门控，检验两条规律。
  H1: 域内 R@1 约为随机基线的 6-7 倍
  H2: 塌陷幅度与域内类数正相关（类少 -> 无知信号弱）
"""
import json, sys, random, pathlib, collections
sys.path.insert(0, _ROOT_S)
import numpy as np, torch, torch.nn as nn
from torch.utils.data import Dataset, DataLoader
from transformers import AutoTokenizer, AutoModel
from data.mtl_data import CEVAL_MAP
from data.taxonomy import ancestors

ENC = "BAAI/bge-small-zh-v1.5"; CACHE = _R(r".hf_cache")
MAXLEN, BS, EPOCHS, SEED = 256, 32, 10, 20260501
random.seed(SEED); np.random.seed(SEED); torch.manual_seed(SEED)
dev = "cuda"

rows = [json.loads(l) for l in open(_R(r"data\questions.jsonl"), encoding="utf-8")]
cev = [r for r in rows if r["source"] == "ceval"]
for r in cev:
    s = (r.get("meta") or {}).get("subject_key")
    t = CEVAL_MAP.get(s); a = ancestors(t) if t else []
    r["_subj"] = s; r["_door"] = a[-1] if a else "其他"

cnt = collections.Counter(r["_door"] for r in cev)
grp = collections.defaultdict(set)
for r in cev:
    grp[r["_door"]].add(r["_subj"])
DOM = [d for d in grp if d != "其他" and len(grp[d]) >= 2 and cnt[d] >= 40]
print("可训练域:", {d: (len(grp[d]), cnt[d]) for d in DOM})

tok = AutoTokenizer.from_pretrained(ENC, cache_dir=CACHE)


class DS(Dataset):
    def __init__(self, rs, lab2i): self.r, self.lab2i = rs, lab2i
    def __len__(self): return len(self.r)
    def __getitem__(self, i):
        e = tok(self.r[i]["question"][:600], truncation=True, max_length=MAXLEN,
                padding="max_length", return_tensors="pt")
        return {"ids": e["input_ids"][0], "mask": e["attention_mask"][0],
                "y": torch.tensor(self.lab2i[self.r[i]["_subj"]])}


class Net(nn.Module):
    def __init__(self, n):
        super().__init__()
        self.enc = AutoModel.from_pretrained(ENC, cache_dir=CACHE)
        self.head = nn.Linear(self.enc.config.hidden_size, n)
    def forward(self, ids, mask):
        return self.head(self.enc(input_ids=ids, attention_mask=mask).last_hidden_state[:, 0])


@torch.no_grad()
def probs(m, rs, lab2i=None, need_y=False):
    m.eval(); P, Y = [], []
    ds = DS(rs, lab2i) if need_y else None
    for i in range(0, len(rs), 64):
        b = rs[i:i + 64]
        e = tok([x["question"][:600] for x in b], truncation=True, max_length=MAXLEN,
                padding=True, return_tensors="pt").to(dev)
        P.append(m(e["input_ids"], e["attention_mask"]).softmax(-1).cpu().numpy())
        if need_y:
            Y += [lab2i[x["_subj"]] for x in b]
    return np.concatenate(P), (np.array(Y) if need_y else None)


res = []
for d in DOM:
    rs = [r for r in cev if r["_door"] == d]
    subs = sorted({r["_subj"] for r in rs})
    if len(subs) < 2 or len(rs) < 40:
        continue
    lab2i = {s: i for i, s in enumerate(subs)}
    tr = [r for r in rs if (hash(r["qid"]) % 100) >= 30]
    te = [r for r in rs if (hash(r["qid"]) % 100) < 30]
    if len(tr) < 20 or len(te) < 8:
        print(f"  跳过 {d}: train={len(tr)} test={len(te)}")
        continue
    m = Net(len(subs)).to(dev)
    opt = torch.optim.AdamW([{"params": m.enc.parameters(), "lr": 2e-5},
                             {"params": m.head.parameters(), "lr": 1e-3}], weight_decay=0.01)
    for ep in range(EPOCHS):
        m.train()
        for b in DataLoader(DS(tr, lab2i), batch_size=BS, shuffle=True):
            y = b["y"].to(dev)
            loss = nn.functional.cross_entropy(m(b["ids"].to(dev), b["mask"].to(dev)), y)
            opt.zero_grad(); loss.backward(); opt.step()
    P_in, Y_in = probs(m, te, lab2i, need_y=True)
    acc = float((P_in.argmax(1) == Y_in).mean())
    conf_in = float(P_in.max(1).mean())
    oth = [r for r in cev if r["_door"] != d]
    random.shuffle(oth); oth = oth[:200]
    P_out, _ = probs(m, oth)
    conf_out = float(P_out.max(1).mean())
    chance = 1.0 / len(subs)
    res.append({"domain": d, "n_subj": len(subs), "n_tr": len(tr), "n_te": len(te),
                "r1": acc, "chance": chance, "ratio": acc / chance,
                "conf_in": conf_in, "conf_out": conf_out, "drop": conf_in - conf_out})
    print(f"  {d:8s} 类={len(subs):2d} n={len(tr):3d}  R@1={acc:.3f} "
          f"随机={chance:.3f} 倍数={acc/chance:5.1f}x  置信 {conf_in:.3f}->{conf_out:.3f} "
          f"塌陷={conf_in-conf_out:+.3f}", flush=True)

print("\n" + "=" * 88)
print(f"{'域':10s}{'类数':>5s}{'R@1':>8s}{'随机':>8s}{'倍数':>7s}{'置信内':>9s}{'置信外':>9s}{'塌陷':>9s}")
print("=" * 88)
for r in sorted(res, key=lambda x: -x["n_subj"]):
    print(f"{r['domain']:10s}{r['n_subj']:>5d}{r['r1']:>8.3f}{r['chance']:>8.3f}"
          f"{r['ratio']:>6.1f}x{r['conf_in']:>9.3f}{r['conf_out']:>9.3f}{r['drop']:>+9.3f}")

if len(res) >= 3:
    ns = np.array([r["n_subj"] for r in res])
    rt = np.array([r["ratio"] for r in res])
    dp = np.array([r["drop"] for r in res])
    print(f"\nH1 域内 R@1 / 随机: 均值 {rt.mean():.2f}x, 范围 [{rt.min():.1f}, {rt.max():.1f}]")
    print(f"H2 类数 vs 塌陷: Pearson r = {np.corrcoef(ns, dp)[0,1]:+.3f} (n={len(res)})")
    print(f"   类数 vs 倍数: Pearson r = {np.corrcoef(ns, rt)[0,1]:+.3f}")
    print("   注：样本 7 个域，相关系数极不稳定，只能作方向性观察")

pathlib.Path(_R(r"models\gate-mtl\domain_sweep.json")).write_text(
    json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
print("\nsaved -> models/gate-mtl/domain_sweep.json")
