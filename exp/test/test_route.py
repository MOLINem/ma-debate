import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
import sys, math
sys.path.insert(0, _ROOT_S)
import numpy as np
from core import route, project

print("=" * 70)
print("1. M 冷启动与滑窗中位数")
print("=" * 70)
st = route.RoutingState()
print(f"  cold_M(K=50) = {route.cold_M(50)}   期望 min(50, max(3, ceil(12.5))) = 13")
K = 50
for n in (0, 5, 29):
    M, med, cold = st.m_from_history(K)
    print(f"  窗口={len(st.window):2d} -> M={M} median={med} cold={cold}")
st2 = route.RoutingState()
for v in [6]*30:
    st2.push_effective(v)
M, med, cold = st2.m_from_history(K)
print(f"  窗口满(30题全是6) -> M={M} median={med} cold={cold}  (期望 M=6)")
st2.push_effective(20)
M, med, cold = st2.m_from_history(K)
print(f"  推入一个20 -> M={M} median={med}  (中位数应仍稳在6附近)")

print("\n" + "=" * 70)
print("2. 覆盖表 + 缺口检测（此前从未触发过）")
print("=" * 70)
doms = {
    "a_math":  ["数学", "数理逻辑", "统计学"],
    "a_phys":  ["物理学", "统计力学", "化学"],
    "a_cs":    ["计算机科学与技术", "cs.AI", "软件工程"],
    "a_info":  ["信息论", "信息与通信工程", "控制论"],
    "a_econ":  ["应用经济学", "计量经济学", "博弈论"],
}
profs = [route.AgentProfile(a, f"c:{a}", d) for a, d in doms.items()]
stt = route.RoutingState()
router = route.Router(profs, stt)

# 模拟历史：每个 agent 曾经贡献过自己的领域标签
for _ in range(3):
    stt.update_coverage({a: d for a, d in doms.items()})
print(f"  覆盖表标签数: {len(stt.coverage)}")
print(f"  '信息论' 的覆盖者: {list(stt.coverage.get('信息论', {}))}")

q1 = "信息熵与互信息的关系是什么"
tags1 = project.project_tags(q1, k=4, thresh=0.55)
print(f"\n  题1: {q1}")
print(f"  投影标签: {tags1}")
r1 = router.route(q1, K=5, question_tags=tags1, allow_gap=True)
print(f"  M={r1['M']} selected={r1['selected']}")
print(f"  gap_pulled={r1['gap_pulled']}  flags={r1['gap_flags']}")
print(f"  coverage_hit={r1['coverage_hit']:.2f}  misses={r1['coverage_misses']}")

q2 = "把 3/8 化成小数"
tags2 = project.project_tags(q2, k=4, thresh=0.55)
print(f"\n  题2: {q2}")
print(f"  投影标签: {tags2}")
r2 = router.route(q2, K=5, question_tags=tags2, allow_gap=True)
print(f"  M={r2['M']} selected={r2['selected']}")
print(f"  gap_pulled={r2['gap_pulled']}  flags={r2['gap_flags']}")
print(f"  coverage_hit={r2['coverage_hit']:.2f}  misses={r2['coverage_misses']}")

print("\n" + "=" * 70)
print("3. 干扰项来自 (M,K] 且按『有效率接近中位数 + 久未分发』挑选")
print("=" * 70)
for a, h, e, lr in [("a_math", 10, 9, 5), ("a_phys", 10, 2, 0), ("a_cs", 10, 5, 9),
                    ("a_info", 10, 0, 8), ("a_econ", 10, 5, 1)]:
    p = profs[[x.agent_id for x in profs].index(a)]
    p.history_n, p.effective_n, p.last_round_used = h, e, lr
    print(f"  {a:7s} eff_rate={p.eff_rate:.2f} last_used={lr}")
r3 = router.route("随机问题", K=5, question_tags=[], allow_gap=False)
print(f"  selected={r3['selected']}  distractors={r3['distractors']}")
sel = set(r3["selected"])
ok = all(d not in sel for d in r3["distractors"])
print(f"  干扰项均在 (M,K] 内: {'PASS' if ok else 'FAIL'}")

print("\n" + "=" * 70)
print("4. K < M 与空候选集（边界）")
print("=" * 70)
r4 = router.route("x", K=1, question_tags=[], allow_gap=False)
print(f"  K=1 -> M={r4['M']} selected={r4['selected']} distractors={r4['distractors']}")
print(f"  M<=候选数: {r4['M'] <= len(r4['cand_ids'])}")

print("\n" + "=" * 70)
print("5. F-1 有效数 / F-4 投票排除")
print("=" * 70)
from core import debate
pos = [{"agent_id": "a_math", "participant": "agent", "stance_label": "5",
        "concept_labels": ["数学"]},
       {"agent_id": "a_phys", "participant": "agent", "stance_label": "5",
        "concept_labels": ["统计学"]},
       {"agent_id": "a_cs", "participant": "agent", "stance_label": "7",
        "concept_labels": ["信息论"]},
       {"agent_id": "d1", "participant": "distractor", "stance_label": "5",
        "concept_labels": ["数学"]}]
print(f"  voting_ids = {debate.voting_ids(pos)}  (应排除 d1)")
print(f"  vote_share = {debate.vote_share(pos):.3f}  (2/3)")
print(f"  effective_n(final=['数学']) = {debate.effective_n(pos, ['数学'])}  (期望 1, False)")
print(f"  effective_n(final=[])       = {debate.effective_n(pos, [])}  (退化分支)")
