import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
"""三种投票规则下的 M 曲线：暴露先前"严格多数"在偶数 M 上要求全体一致的缺陷。"""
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
    if "qid" in j: icc[j["qid"]] = j
ki = {json.loads(f.read_text(encoding="utf-8"))["qid"]:
      json.loads(f.read_text(encoding="utf-8")) for f in KIMI.glob("*.json")}

AG = ["a_math", "a_phys", "a_cs", "a_stat", "a_kimi"]
rows = []
for q in sorted(set(icc) & set(ki)):
    c = icc[q].get("correct") or {}
    if any(c.get(a) is None for a in AG[:4]): continue
    kv = ki[q].get("val")
    if kv is None: continue
    ck, _, _, _ = verdict.judge_from_text("numeric", "答案：" + str(kv), icc[q]["gold"])
    if ck is None: continue
    r = {a: int(bool(c.get(a))) for a in AG[:4]}
    r["a_kimi"] = int(bool(ck))
    rows.append(r)
n = len(rows)
ACC = {a: float(np.mean([r[a] for r in rows])) for a in AG}
order = sorted(AG, key=lambda a: -ACC[a])
print(f"n={n}  准确率: " + "  ".join(f"{a}={ACC[a]:.3f}" for a in order))

def vote_strict(sub):
    ok = 0
    for r in rows:
        s = sum(r[a] for a in sub)
        ok += (s * 2 > len(sub))
    return ok / n

def vote_tie_best(sub):
    """平票时按『该侧最高准确率成员』裁决。"""
    ok = 0
    for r in rows:
        yes = [a for a in sub if r[a]]
        no = [a for a in sub if not r[a]]
        if len(yes) > len(no): ok += 1
        elif len(yes) < len(no): pass
        else:
            if yes and no:
                ok += (max(ACC[a] for a in yes) > max(ACC[a] for a in no))
            elif not yes and not no:
                pass
    return ok / n

def vote_weighted(sub):
    """按准确率加权（以 logit 为权重），平票取高权重侧。"""
    ok = 0
    for r in rows:
        pos = sum(np.log(ACC[a] / (1 - ACC[a])) for a in sub if r[a])
        neg = sum(np.log(ACC[a] / (1 - ACC[a])) for a in sub if not r[a])
        ok += (pos > neg)
    return ok / n

RULES = {"严格多数(原实现)": vote_strict, "平票按最强裁决": vote_tie_best,
         "能力加权": vote_weighted}
for label, S in (("全部 5 成员", AG), ("仅强成员(≥70%)", [a for a in order if ACC[a] >= 0.70])):
    print(f"\n{'='*88}\n{label}  |S|={len(S)}\n{'='*88}")
    print(f"  {'规则':18s}" + "".join(f"{'M='+str(m):>10s}" for m in range(1, len(S) + 1)))
    for rn, fn in RULES.items():
        accs = [max(fn(sub) for sub in itertools.combinations(S, m))
                for m in range(1, len(S) + 1)]
        print(f"  {rn:18s}" + "".join(f"{a:>10.1%}" for a in accs))

print("\n" + "=" * 88)
print("结论：M=2 的崩塌是否由投票规则造成")
print("=" * 88)
S = [a for a in order if ACC[a] >= 0.70]
for rn, fn in RULES.items():
    a1 = max(fn((a,)) for a in S)
    a2 = max(fn(sub) for sub in itertools.combinations(S, 2))
    a3 = fn(tuple(S))
    print(f"  {rn:18s} M1={a1:.1%}  M2={a2:.1%}  M3={a3:.1%}   "
          f"M2相对M1 {100*(a2-a1):+.1f}pt")
