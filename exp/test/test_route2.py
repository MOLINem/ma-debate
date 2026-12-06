import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
import sys
sys.path.insert(0, _ROOT_S)
from core import route, project

print("=== 边界：K < 3 时 M 必须夹到候选数 ===")
profs = [route.AgentProfile(f"a{i}", f"c:a{i}", ["数学"]) for i in range(5)]
r = route.Router(profs, route.RoutingState())
for K in (1, 2, 3, 5):
    out = r.route("x", K=K, question_tags=[], allow_gap=False)
    ok = out["M"] == len(out["selected"]) and out["M"] <= len(out["cand_ids"])
    print(f"  K={K} -> M={out['M']} selected={len(out['selected'])} "
          f"cands={len(out['cand_ids'])}  {'PASS' if ok else 'FAIL'}")

print("\n=== 自适应阈值 vs 固定阈值 ===")
qs = ["信息熵与互信息的关系是什么", "把 3/8 化成小数", "水的沸点是多少",
      "证明勾股定理", "博弈论中的纳什均衡如何定义"]
for q in qs:
    a = project.project_tags(q, k=4, thresh=0.55)
    b = project.project_tags_adaptive(q, k=4)
    print(f"\n  {q}")
    print(f"    固定0.55 : {a}")
    print(f"    自适应    : {b}")
