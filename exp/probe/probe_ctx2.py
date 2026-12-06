import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
import sys
sys.path.insert(0, _ROOT_S)
from core import local

c = local.LocalClient()
for mult in (1500, 4000, 6000):
    filler = "材料占位内容。" * mult
    prompt = filler + "\n\n第一行只写：答案：<数字 42>"
    txt, us, _ = c.chat([{"role": "user", "content": prompt}], max_tokens=200)
    pt = us["prompt_tokens"]
    status = "OK 未截断" if pt > 8192 else ("未超过8192, 无结论" if mult < 6000 else "被截断")
    print(f"repeats={mult:5d} chars={len(prompt):6d} prompt_tokens={pt:6d} "
          f"num_ctx={us['num_ctx']} lat={c.last_latency_ms:5d}ms -> {status} raw={txt[:24]!r}")
c.close()
