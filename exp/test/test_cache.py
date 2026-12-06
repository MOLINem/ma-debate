import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
import sys
sys.path.insert(0, _ROOT_S)
from core import deepseek
cli = deepseek.DeepSeekClient()
prefix = "以下是背景材料，请记住。" + ("材料内容占位。" * 300)
print("prefix chars:", len(prefix))
for i in range(3):
    txt, us, cost = cli.chat([{"role": "user", "content": prefix + f"\n第{i}次：回答 1+1，末行写 答案：<x>"}],
                             max_tokens=200)
    print(f"  call{i}: prompt={us.prompt_tokens} cache_hit={us.cache_hit_tokens} "
          f"cache_miss={us.cache_miss_tokens} completion={us.completion_tokens} "
          f"cost={cost:.8f}")
cli.close()
