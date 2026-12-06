import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
"""M 扫描：覆盖是否有负价值？（离线，用 5 成员完整矩阵）"""
import sys, json, pathlib, itertools
sys.path.insert(0, _ROOT_S)
import numpy as np
from core import verdict

ICC = pathlib.Path(_R(r"runs\icc-probe"))
KIMI = pathlib.Path(_R(r"runs\kimi120"))

icc = {}
for f in ICC.glob("*.json"):
    if f.name == "icc.json":
        continue
    j = json.loads(f.read_text(encoding="utf-8"))
    if "qid" in j:
        icc[j["qid"]] = j
ki = {json.loads(f.read_text(encoding="utf-8"))["qid"]:
      json.loads(f.read_text(encoding="utf-8")) for f in KIMI.glob("*.json")}

AG = ["a_math", "a_phys", "a_cs", "a_stat", "a_kimi"]
CL = {"a_math": "ds", "a_phys": "ds", "a_cs": "loc", "a_stat": "loc", "a_kimi": "kimi"}
ACC = {"a_math": 0.777, "a_phys": 0.734, "a_cs": 0.319, "a_stat": 0.340, "a_kimi": 0.734}

rows = []
for q in sorted(set(icc) & set(ki)):
    c = icc[q].get("correct") or {}
    if any(c.get(a) is None for a in AG[:4]):
        continue
    kv = ki[q].get("val")
    if kv is None:
        continue
    ck, _, _, _ = verdict.judge_from_text("numeric", "答案：" + str(kv), icc[q]["gold"])
    if ck is None:
        continue
    r = {a: int(bool(c.get(a))) for a in AG[:4]}
    r["a_kimi"] = int(bool(ck))
    rows.append(r)
n = len(rows)
print(f"完整矩阵 n={n} 题")

def vote(sub):
    ok = 0
    for r in rows:
        s = sum(r[a] for a in sub)
        if s * 2 > len(sub):
            ok += 1
    return ok / n

print("\n" + "=" * 84)
print("A. M 扫描（所有 C(5,M) 组合）")
print("=" * 84)
print(f"  {'M':>2s}{'组合数':>7s}{'平均准确率':>12s}{'最好':>9s}{'最差':>9s}{'成本':>8s}")
sweep = {}
for M in range(1, 6):
    subs = list(itertools.combinations(AG, M))
    accs = [vote(s) for s in subs]
    sweep[M] = list(zip(subs, accs))
    print(f"  {M:>2d}{len(subs):>7d}{np.mean(accs):>12.1%}{max(accs):>9.1%}"
          f"{min(accs):>9.1%}{M:>8d}x")
print("  （成本 = M 个成员，每个成员成本记为 1x）")

print("\n" + "=" * 84)
print("B. 覆盖的负价值：加入一个成员后准确率下降的频率")
print("=" * 84)
print(f"  {'新增成员':10s}{'加入后下降':>12s}{'不变':>8s}{'上升':>8s}   平均Δ")
for add in AG:
    down = same = up = 0
    deltas = []
    for M in range(1, 5):
        for s in itertools.combinations([a for a in AG if a != add], M):
            base = vote(s)
            new = vote(tuple(list(s) + [add]))
            d = new - base
            deltas.append(d)
            if d < -1e-9: down += 1
            elif d > 1e-9: up += 1
            else: same += 1
    tot = down + same + up
    print(f"  {add:10s}{down:>10d}/{tot:<3d}{same:>8d}{up:>8d}   {np.mean(deltas):+.2%}")

print("\n" + "=" * 84)
print("C. 最优子集 vs 按能力排序的子集")
print("=" * 84)
by_acc = sorted(AG, key=lambda a: -ACC[a])
print(f"  按单兵准确率排序: {by_acc}")
print(f"  {'子集':40s}{'准确率':>9s}{'源数':>6s}")
cands = [tuple(by_acc[:3]), ("a_math", "a_phys", "a_kimi"),
         ("a_math", "a_phys", "a_cs"), ("a_math", "a_cs", "a_kimi")]
for s in cands:
    ns = len({CL[a] for a in s})
    print(f"  {','.join(s):40s}{vote(s):>9.1%}{ns:>6d}")

print("\n" + "=" * 84)
print("D. 单兵最优 vs 组合最优：覆盖到底带来了什么")
print("=" * 84)
best1 = max(sweep[1], key=lambda x: x[1])
best2 = max(sweep[2], key=lambda x: x[1])
best3 = max(sweep[3], key=lambda x: x[1])
best5 = max(sweep[5], key=lambda x: x[1])
for tag, (s, a) in (("M=1 最优", best1), ("M=2 最优", best2),
                    ("M=3 最优", best3), ("M=5", best5)):
    print(f"  {tag:10s} {','.join(s):42s} {a:.1%}")
print(f"\n  M=1->3 增益: {100*(best3[1]-best1[1]):+.1f}pt，成本 3x")
print(f"  M=3->5 增益: {100*(best5[1]-best3[1]):+.1f}pt，成本 +2x")

out = pathlib.Path(_R(r"runs\msweep.json"))
out.write_text(json.dumps({"n": n,
                           "sweep": {str(M): [[list(s), a] for s, a in v] for M, v in sweep.items()},
                           "single_acc": {a: ACC[a] for a in AG}},
                          ensure_ascii=False, indent=2), encoding="utf-8")
print(f"\nsaved -> {out}")
