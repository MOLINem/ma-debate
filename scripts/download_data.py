# -*- coding: utf-8 -*-
"""下载复现所需的外部数据与模型。

  python scripts/download_data.py --list
  python scripts/download_data.py --all
  python scripts/download_data.py --only supergpqa

默认走 hf-mirror（国内可达）；设 HF_ENDPOINT 覆盖。
"""
from __future__ import annotations
import argparse, os, pathlib, sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
EXT = DATA / "ext"
MODELS = ROOT / "models"

MIRROR = os.environ.get("HF_ENDPOINT", "https://hf-mirror.com").rstrip("/")

ITEMS = {
    "supergpqa": {
        "kind": "file",
        "url": f"{MIRROR}/datasets/m-a-p/SuperGPQA/resolve/main/SuperGPQA-all.jsonl",
        "dest": EXT / "SuperGPQA-all.jsonl",
        "size": "24 MB",
        "why": "26529 题 / 285 个细分学科，用于跨粒度门控评估",
    },
    "mmlupro": {
        "kind": "file",
        "url": f"{MIRROR}/datasets/TIGER-Lab/MMLU-Pro/resolve/main/data/test-00000-of-00001.parquet",
        "dest": EXT / "mmlupro_test.parquet",
        "size": "4.1 MB",
        "why": "14 类多选题，作对照数据集",
    },
    "theoremqa": {
        "kind": "file",
        "url": f"{MIRROR}/datasets/TIGER-Lab/TheoremQA/resolve/main/data/test-00000-of-00001.parquet",
        "dest": EXT / "theoremqa.parquet",
        "size": "4.9 MB",
        "why": "800 题，需跨分支选用定理",
    },
    "bge-small-zh": {
        "kind": "hf",
        "repo": "BAAI/bge-small-zh-v1.5",
        "why": "学科池与投影使用的嵌入模型（约 100 MB）",
    },
}

def human(n):
    for u in ("B", "KB", "MB", "GB"):
        if n < 1024:
            return f"{n:.1f} {u}"
        n /= 1024
    return f"{n:.1f} TB"

def get_file(item):
    import urllib.request
    dest = item["dest"]
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists():
        print(f"  [跳过] 已存在 {dest.relative_to(ROOT)} ({human(dest.stat().st_size)})")
        return True
    print(f"  [下载] {item['url']}")
    try:
        with urllib.request.urlopen(item["url"], timeout=120) as r, open(dest, "wb") as f:
            total = int(r.headers.get("Content-Length") or 0)
            done = 0
            while True:
                b = r.read(1 << 20)
                if not b:
                    break
                f.write(b); done += len(b)
                if total:
                    print(f"\r         {human(done)} / {human(total)} ({100*done/total:5.1f}%)",
                          end="", flush=True)
        print()
        return True
    except Exception as e:
        print(f"  失败: {type(e).__name__}: {e}")
        if dest.exists():
            dest.unlink()
        return False

def get_hf(item):
    try:
        from huggingface_hub import snapshot_download
    except ImportError:
        print("  需要 huggingface_hub: pip install huggingface_hub")
        return False
    os.environ.setdefault("HF_ENDPOINT", MIRROR)
    try:
        p = snapshot_download(item["repo"], cache_dir=str(ROOT / ".hf_cache"))
        print(f"  [完成] {item['repo']} -> {p}")
        return True
    except Exception as e:
        print(f"  失败: {type(e).__name__}: {e}")
        return False

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--only", nargs="*")
    a = ap.parse_args()

    if a.list or (not a.all and not a.only):
        print(f"可用项（镜像: {MIRROR}）：\n")
        for k, v in ITEMS.items():
            print(f"  {k:<14} {v.get('size',''):>8}  {v['why']}")
        print("\n用法: python scripts/download_data.py --all")
        print("      python scripts/download_data.py --only supergpqa bge-small-zh")
        return 0

    keys = list(ITEMS) if a.all else (a.only or [])
    ok = 0
    for k in keys:
        if k not in ITEMS:
            print(f"  未知项: {k}"); continue
        print(f"\n[{k}] {ITEMS[k]['why']}")
        it = ITEMS[k]
        good = get_hf(it) if it["kind"] == "hf" else get_file(it)
        ok += bool(good)

    print(f"\n完成 {ok}/{len(keys)}")
    print("\n注意：C-Eval 与 MATH-500 需自行从官方渠道获取，"
          "本项目只提交了 600 条标注（data/needed_doors*.jsonl）。")
    return 0 if ok == len(keys) else 1

if __name__ == "__main__":
    sys.exit(main())
