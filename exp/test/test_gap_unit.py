import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
import sys
sys.path.insert(0, _ROOT_S)
from core import route

doms = {"g1": ["信息论"], "g2": ["信息论"], "g3": ["信息论"],
        "s1": ["数学"], "s2": ["数学"], "s3": ["数学"]}
profs = [route.AgentProfile(a, f"c:{a}", d) for a, d in doms.items()]
st = route.RoutingState()
for _ in range(3):
    st.update_coverage({a: d for a, d in doms.items()})
r = route.Router(profs, st, g_max=2)

print("=== _gap 直接单测 ===")
for name, sel in [("全员未选g", ["s1", "s2", "s3"]), ("已选1个g", ["s1", "g1", "s2"])]:
    pulled, flags, misses, hit = r._gap(["信息论"], sel)
    print(f"  {name}: selected={sel}")
    print(f"    pulled={pulled} two_source={flags['two_source']} "
          f"gmax_ok={flags['gmax_ok']} hit={hit:.2f}")

print("\n=== 单源（不足双源）应拒绝拉入 ===")
st2 = route.RoutingState()
st2.update_coverage({"g1": ["信息论"], "s1": ["数学"], "s2": ["数学"]})
r2 = route.Router(profs, st2, g_max=2)
pulled, flags, misses, hit = r2._gap(["信息论"], ["s1", "s2"])
print(f"  覆盖者只有 g1 -> pulled={pulled} two_source={flags['two_source']} (应为 False/[])")

print("\n=== G_max 上限 ===")
pulled, flags, _, _ = r._gap(["信息论"], ["s1", "s2", "s3"])
print(f"  g_max=2 时 pulled={pulled} 长度={len(pulled)} (应 <=2)")
