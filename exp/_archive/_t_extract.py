import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
import sys
sys.path.insert(0, _ROOT_S)
from core import extract
cases = [
 (r"所以答案是：\boxed{0.375}", "numeric"),
 ("12 x 0.25 = 3\n答案：3", "numeric"),
 ("-7 + 2 = -5", "numeric"),
 ("随便写点什么没有答案", "numeric"),
 ("1/3 = 0.3333...  结果为 **0.333**", "numeric"),
]
for txt, at in cases:
    print(repr(txt[:50]), "->", extract.extract_answer(txt, at))
for txt in ["正确答案是 **B) 100C**", "答案：C", "看选项：A) 0 B) 0.5 C) 1", r"\boxed{C}"]:
    print(repr(txt[:40]), "->", extract.extract_choice(txt, 4))
