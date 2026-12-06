import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
"""检验 R4 的限制：若只在强成员内部扫 M，负价值是否消失？"""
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
ACC = {a: np.mean([r[a] for r in rows]) for a in AG}
print(f"n={n}")
print("单兵准确率: " + "  ".join(f"{a}={ACC[a]:.3f}" for a in AG))

def vote(sub, w=None):
    ok = 0
    for r in rows:
        if w is None:
            s = sum(r[a] for a in sub)
            maj = s * 2 > len(sub)
        else:
            pos = sum(w[a] for a in sub if r[a])
            neg = sum(w[a] for a in sub if not r[a])
            maj = pos > neg
        ok += maj
    return ok / n

SETS = {
 "全部 5 成员": AG,
 "仅强成员(≥70%)": [a for a in AG if ACC[a] >= 0.70],
 "强+一个中等(去掉最弱)": [a for a in AG if a != min(AG, key=lambda x: ACC[x])],
}
print("\n" + "=" * 90)
print(f"{'集合':24s}{'|S|':>4s}{'M=1':>8s}{'M=2':>8s}{'M=3':>8s}{'M=4':>8s}{'M=5':>8s}{'单调?':>8s}")
print("=" * 90)
for name, S in SETS.items():
    line = f"{name:24s}{len(S):>4d}"
    bests, prev = [], None
    mono = True
    for M in range(1, len(S) + 1):
        accs = [vote(sub) for sub in itertools.combinations(S, M)]
        b = max(accs)
        bests.append(b)
        if prev is not None and b < prev - 1e-9:
            mono = False
        prev = b
        line += f"{b:>8.1%}"
    for M in range(len(S) + 1, 6):
        line += f"{'':>8s}"
    line += f"{'是' if mono else '否':>8s}"
    print(line)

print("\n" + "=" * 90)
print("强成员内部（3 人）的组合明细")
print("=" * 90)
S = [a for a in AG if ACC[a] >= 0.70]
for M in range(1, len(S) + 1):
    for sub in itertools.combinations(S, M):
        print(f"  M={M}  {','.join(sub):34s} {vote(sub):.1%}")

print("\n" + "=" * 90)
print("结构对照：强的独占 vs 强弱混")
print("=" * 90)
strong = [a for a in AG if ACC[a] >= 0.70]
weak = [a for a in AG if ACC[a] < 0.70]
print(f"  强 {strong}  弱 {weak}")
print(f"  纯强 M=3 最优: {max(vote(s) for s in itertools.combinations(strong,3)):.1%}")
print(f"  强2+弱1 最优 : {max(vote((strong[0],strong[1],w)) for w in weak):.1%}")
print(f"  强1+弱2 最优 : {max(vote((strong[0],w1,w2)) for w1,w2 in itertools.combinations(weak,2)):.1%}")
print(f"  纯弱 M=2     : {vote(tuple(weak)):.1%}")

out = pathlib.Path(_R(r"runs\msweep_strong.json"))
out.write_text(json.dumps({"n": n, "acc": ACC,
                           "sets": {k: [vote(s) for s in itertools.combinations(v, len(v))]
                                    for k, v in SETS.items()}},
                          ensure_ascii=False, indent=1), encoding="utf-8")
print("\nsaved ->", out)
