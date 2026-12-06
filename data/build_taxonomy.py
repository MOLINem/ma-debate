import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
import os, sys, json, pathlib
os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")
sys.path.insert(0, _ROOT_S)
import numpy as np
import torch
from transformers import AutoModel, AutoTokenizer
from data.taxonomy import ALL_LABELS, PARENT, LEAVES

NAME = "BAAI/bge-small-zh-v1.5"
CACHE = _R(r".hf_cache")
tok = AutoTokenizer.from_pretrained(NAME, cache_dir=CACHE)
model = AutoModel.from_pretrained(NAME, cache_dir=CACHE).to("cuda").eval()
print("model on", next(model.parameters()).device)

def embed(texts, batch=64):
    out = []
    with torch.no_grad():
        for i in range(0, len(texts), batch):
            b = texts[i:i+batch]
            enc = tok(b, padding=True, truncation=True, max_length=64, return_tensors="pt").to("cuda")
            h = model(**enc).last_hidden_state[:, 0]
            h = torch.nn.functional.normalize(h, p=2, dim=1)
            out.append(h.cpu().numpy())
    return np.concatenate(out, 0)

E = embed(ALL_LABELS)
print("taxonomy embeddings:", E.shape, E.dtype)
P = pathlib.Path(_R(r"data\taxonomy.npz"))
np.savez_compressed(P, labels=np.array(ALL_LABELS, dtype=object),
                    parents=np.array([PARENT[l] or "" for l in ALL_LABELS], dtype=object),
                    emb=E.astype(np.float32))
print("saved ->", P, f"{P.stat().st_size/1024:.0f} KB")

q = embed(["熵在信息论中的定义", "把 3/8 化成小数", "水的沸点是多少", "证明勾股定理"])
S = q @ E.T
for i, qq in enumerate(["熵在信息论中的定义", "把 3/8 化成小数", "水的沸点是多少", "证明勾股定理"]):
    idx = np.argsort(-S[i])[:4]
    print(f"\n{qq} -> " + ", ".join(f"{ALL_LABELS[j]}({S[i][j]:.3f})" for j in idx))
