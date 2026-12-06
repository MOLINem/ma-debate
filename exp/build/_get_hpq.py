import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
import os, json, pathlib
os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")
os.environ.setdefault("HF_HOME", _R(r".hf_cache"))
from huggingface_hub import hf_hub_download
d = pathlib.Path(_R(r"data\hiddenpathqa")); d.mkdir(parents=True, exist_ok=True)
for fn in ("README.md", "benchmark.jsonl", "question_graphs.jsonl"):
    p = hf_hub_download("suminJo/HiddenPathQA", fn, repo_type="dataset", local_dir=str(d))
    print("  ok", fn, (d / fn).stat().st_size, "bytes")
print()
print((d / "README.md").read_text(encoding="utf-8")[:1200])
print("\n--- benchmark 第 1 条 ---")
r = json.loads((d / "benchmark.jsonl").open(encoding="utf-8").readline())
for k, v in r.items():
    print(f"  {k:16s} {str(v)[:160]}")
print("\n总条数:", sum(1 for _ in (d / "benchmark.jsonl").open(encoding="utf-8")))
