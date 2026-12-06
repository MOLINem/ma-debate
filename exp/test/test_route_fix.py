import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
import sys, json
sys.path.insert(0, _ROOT_S)
from core import route, project, schema

print("=== 1. 冷启动 M_median 必须是 None 而不是 NaN ===")
st = route.RoutingState()
M, med, cold = st.m_from_history(50)
print(f"  M={M} median={med!r} cold={cold}")
s = json.dumps({"M": M, "M_median": med}, allow_nan=False)   # 严格模式会拒绝 NaN
print(f"  严格 JSON 序列化: OK -> {s}")

print("\n=== 2. _gap 双源语义 ===")
doms = {"g1": ["信息论"], "g2": ["信息论"], "g3": ["信息论"], "s1": ["数学"], "s2": ["数学"]}
profs = [route.AgentProfile(a, f"c:{a}", d) for a, d in doms.items()]
stt = route.RoutingState()
for _ in range(2):
    stt.update_coverage({a: d for a, d in doms.items()})
r = route.Router(profs, stt)
out = r.route("熵与互信息", K=5, question_tags=["信息论"], allow_gap=True)
print(f"  题: 熵与互信息  tags=[信息论]")
print(f"  覆盖者(未入选): g1,g2,g3 -> 共 {len([a for a in stt.coverage['信息论']])} 个")
print(f"  selected={out['selected']} gap_pulled={out['gap_pulled']} flags={out['gap_flags']}")
print(f"  gap_pulled 为空或仅含未入选者: "
      f"{all(a not in out['selected'] for a in out['gap_pulled'])}")

# 单源情况：只有 1 个 agent 覆盖 -> two_source 应为 False
stt2 = route.RoutingState()
stt2.update_coverage({"g1": ["生物信息学"], "s1": ["数学"], "s2": ["数学"]})
r2 = route.Router(profs, stt2)
out2 = r2.route("x", K=5, question_tags=["生物信息学"], allow_gap=True)
print(f"\n  单源情况 two_source={out2['gap_flags']['two_source']} (应为 False)  "
      f"gap_pulled={out2['gap_pulled']}")

print("\n=== 3. RoutingRec 校验（含 None）===")
rec = schema.RoutingRec(run_id="t", qid="q", K=5, cand_ids=["a"], cand_scores=[0.9],
                        M=1, M_window_n=30, M_median=None, M_coldstart=True,
                        selected=["a"], distractors=[], gap_pulled=[],
                        gap_flags={"two_source": False, "dist_gate": False, "gmax_ok": False},
                        coverage_misses=[], coverage_hit=0.0)
print("  校验通过:", bool(rec))
print("  序列化:", rec.model_dump_json()[:120], "...")
