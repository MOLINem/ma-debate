import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
import sys
sys.path.insert(0, _ROOT_S)
from core import kimi
c = kimi.KimiClient()
print(f"模型={c.model} 预算={c.budget_total_tokens} tokens")
tot_r = 0
for i, q in enumerate(["1+1=? 只回答数字", "5*6=? 只回答数字", "100/4=? 只回答数字"]):
    txt, us = c.chat([{"role": "user", "content": q}], 200)
    tot_r += us.reasoning_tokens
    print(f"  call{i+1}: reasoning_tokens={us.reasoning_tokens} "
          f"p={us.prompt_tokens} c={us.completion_tokens} -> {txt[:20]!r} ({c.last_latency_ms}ms)")
print(f"\n关思考校验: reasoning 合计={tot_r} -> {'PASS' if tot_r == 0 else 'FAIL'}")
print(f"已用 tokens={c.used_tokens}  剩余={c.remaining_tokens()}  重试={c.retries}")
c.close()
