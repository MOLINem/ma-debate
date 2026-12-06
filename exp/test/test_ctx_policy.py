import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
import sys, time
sys.path.insert(0, _ROOT_S)
from core import local
print("ctx 选档:", [(n, local.pick_ctx(n, 1500)) for n in (200, 2000, 8000, 20000)])
c = local.LocalClient()
for mt in (800, 1500):
    t0 = time.time()
    txt, us, _ = c.chat([{"role": "user", "content": "3/8化成小数？第一行只写：答案：<x>"}], max_tokens=mt)
    print(f"  num_predict={mt} ctx={us['num_ctx']} lat={c.last_latency_ms}ms ctok={us['completion_tokens']} -> {txt[:30]!r}")
c.close()
