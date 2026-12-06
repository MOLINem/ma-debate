import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
import sys, time
sys.path.insert(0, _ROOT_S)
from core import local

# ---- 1. 契约一致性：默认参数是否生效 ----
c = local.LocalClient()
txt, us, _ = c.chat([{"role": "user", "content": "1+1=? 第一行只写：答案：<x>"}], max_tokens=200)
print(f"[基础] num_ctx={us['num_ctx']} ptok={us['prompt_tokens']} ctok={us['completion_tokens']} "
      f"lat={c.last_latency_ms}ms raw={txt[:40]!r}")

# ---- 2. 上下文上限实证：塞 ~12k token，看 prompt_eval_count 是否被截到 8192 ----
filler = "材料占位内容。" * 1500          # 约 10500 汉字
prompt = filler + "\n\n上面材料里出现了几次“占位”？第一行只写：答案：<数字>"
txt, us, _ = c.chat([{"role": "user", "content": prompt}], max_tokens=300)
print(f"[长文] 字符数={len(prompt)} ptok={us['prompt_tokens']} "
      f"num_ctx={us['num_ctx']} ctok={us['completion_tokens']} lat={c.last_latency_ms}ms")
print(f"       -> prompt_tokens={us['prompt_tokens']} ; 若被截到 8192 则这里会显示 <=8192")
print(f"       raw={txt[:80]!r}")

# ---- 3. 未登记模型必须被拒绝 ----
try:
    local.LocalClient(model="qwen2.5:7b-instruct-q4_K_M")
    print("[守卫] 未登记模型竟被接受 -> FAIL")
except ValueError as e:
    print(f"[守卫] 已拒绝未登记模型: {e}")
c.close()
