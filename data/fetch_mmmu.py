import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
"""下载 MMMU（30 学科），抽出纯文本题，作为「表面学科标签」来源。"""
import os, json, pathlib, collections
os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")
os.environ.setdefault("HF_HOME", _R(r".hf_cache"))
from datasets import get_dataset_config_names, load_dataset

OUT = pathlib.Path(_R(r"data"))
cfgs = get_dataset_config_names("MMMU/MMMU")
print(f"MMMU 配置 {len(cfgs)} 个")
rows = []
for c in cfgs:
    try:
        d = load_dataset("MMMU/MMMU", c, split="validation")
    except Exception as e:
        print(f"  skip {c}: {type(e).__name__}")
        continue
    kept = 0
    for j, r in enumerate(d):
        # 只保留无图片的纯文本题
        has_img = any(r.get(f"image_{k}") is not None for k in range(1, 8))
        if has_img:
            continue
        opts = [r.get(f"option_{k}") or "" for k in range(1, 9)]
        opts = [o for o in opts if o and o != "?"]
        if len(opts) < 3 or not r.get("question"):
            continue
        rows.append({
            "qid": f"mmmu:{c}:{r.get('id', j)}", "source": "mmmu",
            "question": r["question"], "choices": opts,
            "gold": (r.get("answer") or "").strip(),
            "answer_type": "choice",
            "surface_subject": c,          # 表面学科（原始标签）
            "meta": {"subfield": r.get("subfield"), "topic_difficulty": r.get("topic_difficulty"),
                     "img_type": r.get("img_type")},
        })
        kept += 1
    print(f"  {c:34s} 纯文本题 {kept}")
print(f"\n合计纯文本题 {len(rows)}")
by = collections.Counter(r["surface_subject"] for r in rows)
print("按学科:", dict(by.most_common(10)))
p = OUT / "mmmu_text.jsonl"
with p.open("w", encoding="utf-8") as f:
    for r in rows:
        f.write(json.dumps(r, ensure_ascii=False) + "\n")
print("saved ->", p, f"{p.stat().st_size/1024:.0f} KB")
