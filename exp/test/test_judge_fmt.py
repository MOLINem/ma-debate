import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
import sys
sys.path.insert(0, _ROOT_S)
from core import verdict, extract
cases = [("72°","72"), (r"\(83\)。","83"), ("1.","1"), (r"\(0.15\)","0.15"),
         (r"\(-256\)","-256"), ("x = 83","83"), ("3。","3"), ("-8","256"),
         ("42)","42"), ("0.15。","0.15"), (r"\(1\)。","1")]
for p,g in cases:
    ex = extract.extract_answer("答案："+p, "numeric")
    j = verdict.judge_from_text("numeric", "答案："+p, g)
    print(f"  pred={p!r:14s} gold={g!r:8s} extract={ex[0]!r:8s} -> {j[0]}  ({j[1]})")
