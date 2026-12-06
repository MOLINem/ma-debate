import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
import os
os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")
os.environ.setdefault("HF_HOME", _R(r".hf_cache"))
from datasets import load_dataset
d = load_dataset("MMMU/MMMU", "Math", split="validation")
print("列:", d.column_names)
r = d[0]
for k in d.column_names:
    v = r[k]
    if k.startswith("image_"):
        sz = getattr(v, "size", None) if v is not None else None
        print("  " + k.ljust(14) + type(v).__name__.ljust(10) + ("None" if v is None else "<img " + str(sz) + ">"))
    else:
        print("  " + k.ljust(14) + type(v).__name__.ljust(10) + str(v)[:60])
has = 0
for x in d:
    if any(x.get("image_" + str(k)) is not None for k in range(1, 8)):
        has += 1
print("\n有图片", has, "/", len(d), " 无图片", len(d) - has)
