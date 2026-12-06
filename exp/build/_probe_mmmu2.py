import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
import os, collections
os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")
os.environ.setdefault("HF_HOME", _R(r".hf_cache"))
from datasets import get_dataset_config_names, load_dataset
cfgs = get_dataset_config_names("MMMU/MMMU")
tot = noimg = 0
per = {}
for c in cfgs:
    try:
        d = load_dataset("MMMU/MMMU", c, split="validation")
    except Exception:
        continue
    n = len(d)
    m = sum(1 for x in d if not any(x.get("image_" + str(k)) is not None for k in range(1, 8)))
    tot += n; noimg += m; per[c] = (m, n)
print(f"MMMU validation 合计 {tot} 题，其中无图片 {noimg} 题（{noimg/max(tot,1):.1%}）")
for c, (m, n) in sorted(per.items(), key=lambda x: -x[1][0])[:8]:
    print(f"  {c:32s} 无图 {m:3d}/{n:3d}")
