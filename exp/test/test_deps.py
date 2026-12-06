import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
import sys
sys.path.insert(0, _ROOT_S)
from core import deps, debate

print("=" * 66)
print("依赖闭合判定")
print("=" * 66)
positions = [
    {"agent_id": "a_math", "answer": "答案：1/2  用到乘法结合律", "timed_out": False,
     "concept_labels": ["数学"]},
    {"agent_id": "a_phys", "answer": "答案：1/2", "timed_out": False,
     "concept_labels": ["物理学", "统计力学"]},
    {"agent_id": "a_cs", "answer": "", "timed_out": True, "concept_labels": ["信息论"]},
]
domains = {"a_math": ["数学"], "a_phys": ["物理学", "统计力学"], "a_cs": ["计算机科学与技术"]}

cases = [
    {"agent_id": "a_phys", "subject": "数学", "claim": "乘法结合律"},      # 应被 a_math 强闭合
    {"agent_id": "a_math", "subject": "统计力学", "claim": "配分函数"},      # 应被 a_phys 弱闭合
    {"agent_id": "a_math", "subject": "信息论", "claim": "熵"},             # a_cs 超时 -> open
    {"agent_id": "a_math", "subject": "信息论", "claim": "熵", "depth": 3},  # 超深度
    {"agent_id": "a_math", "subject": "数学", "claim": "结合律"},           # 不能自我闭合
]
res = deps.check_closure(cases, positions, domains)
for it in res["items"]:
    d = it["premise"]
    print(f"  {d['agent_id']:7s} 依赖 [{d['subject']}/{d['claim']}] depth={d.get('depth',1)} "
          f"-> {it['status']:14s} closed_by={it['closed_by']}")
print(f"\n  open_rate={res['open_rate']:.2f}  需质询={len(res['need_challenge'])} 条")

print("\n" + "=" * 66)
print("F-4 上下文配额")
print("=" * 66)
short = "答案：1"
long = "材料" * 2000
for name, txt in (("短文本", short), ("长文本", long)):
    out, cut = deps.enforce_quota(txt, 2048)
    print(f"  {name}: 原长={len(txt)} 截后={len(out)} 截断={cut}")

print("\n" + "=" * 66)
print("回归：voting_ids 排除超时")
print("=" * 66)
pos = [{"agent_id": "m1", "participant": "agent", "stance_label": "A", "timed_out": False},
       {"agent_id": "m2", "participant": "agent", "stance_label": "", "timed_out": True},
       {"agent_id": "d1", "participant": "distractor", "stance_label": "A", "timed_out": False}]
print(f"  voting_ids={debate.voting_ids(pos)}  vote_share={debate.vote_share(pos):.2f}  (期望 ['m1'], 1.00)")
