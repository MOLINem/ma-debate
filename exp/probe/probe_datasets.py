import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
import os, sys, json, traceback
os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")
os.environ.setdefault("HF_HOME", _R(r".hf_cache"))
from datasets import load_dataset

TARGETS = [
    ("ceval",     "ceval/ceval-exam",              ["val", "test"]),
    ("theoremqa", "TIGER-Lab/TheoremQA",           ["test", "train"]),
    ("math500",   "HuggingFaceH4/MATH-500",        ["test"]),
    ("mmlupro",   "TIGER-Lab/MMLU-Pro",            ["test", "validation"]),
]
ok = {}
for name, path, splits in TARGETS:
    print("=" * 66)
    print(f"[{name}] {path}")
    try:
        ds = load_dataset(path)
        print("  available splits:", list(ds.keys()))
        sp = splits[0] if splits[0] in ds else list(ds.keys())[0]
        d = ds[sp]
        print(f"  split={sp} n={len(d)}")
        print("  columns:", d.column_names)
        ex = d[0]
        for k, v in ex.items():
            s = str(v).replace("\n", " ")[:110]
            print(f"    {k}: {s}")
        ok[name] = {"splits": list(ds.keys()), "split": sp, "n": len(d),
                    "cols": d.column_names}
    except Exception as e:
        print("  FAIL:", type(e).__name__, str(e)[:220])
json.dump(ok, open(_R(r"data\probe_datasets.json"), "w", encoding="utf-8"),
          ensure_ascii=False, indent=2)
print("\nOK:", list(ok))
