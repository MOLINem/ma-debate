import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
import sys
sys.path.insert(0, _ROOT_S)
from core import dispatch
qs = ["信息熵与互信息的关系是什么", "证明勾股定理", "博弈论中的纳什均衡如何定义",
      "把 3/8 化成小数", "证明连续函数的介值定理", "进程调度中的时间片轮转算法",
      "分析这句诗的对仗与平仄"]
for q in qs:
    r = dispatch.dispatch(q, k=5)
    print(f"\n{q}")
    print(f"  L1 top={r['l1_top_score']}  {r['l1_labels'][:3]}")
    print(f"  域={r['domain']}({r['domain_conf']})  L23={r['l23_labels'][:3]} conf={r['l23_conf']}")
    print(f"  → 层={r['layer']}  最终={r['final_labels'][:3]}")
