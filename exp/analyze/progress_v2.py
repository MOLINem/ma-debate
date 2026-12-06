import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
import json, pathlib
from collections import Counter
base = pathlib.Path(_R(r"runs\v2"))
def load(d):
    out = {}
    for f in (base / d).glob("*.json"):
        j = json.loads(f.read_text(encoding="utf-8"))
        out[j["qid"]] = j
    return out
e2, e3 = load("e2"), load("e3")
print(f"E2 {len(e2)} 题  E3 {len(e3)} 题")
def summ(d, name):
    ok = sum(1 for v in d.values() if v["correct"] is True)
    bad = sum(1 for v in d.values() if v["correct"] is False)
    nn = sum(1 for v in d.values() if v["correct"] is None)
    wt = sum(v["wtokens"] for v in d.values())
    n = len(d)
    print(f"  {name}: 对={ok} 错={bad} 未判定={nn}  准确率(可判定)={ok/max(ok+bad,1):.1%}  "
          f"加权token/题={wt/max(n,1):.0f}")
summ(e2, "E2")
summ(e3, "E3")
common = set(e2) & set(e3)
print(f"\n配对 {len(common)} 题")
if common:
    ok2 = sum(1 for q in common if e2[q]["correct"] is True)
    ok3 = sum(1 for q in common if e3[q]["correct"] is True)
    print(f"  E2 正确 {ok2}/{len(common)} = {ok2/len(common):.1%}")
    print(f"  E3 正确 {ok3}/{len(common)} = {ok3/len(common):.1%}")
    w2 = sum(e2[q]["wtokens"] for q in common)/len(common)
    w3 = sum(e3[q]["wtokens"] for q in common)/len(common)
    print(f"  加权 token/题: E2={w2:.0f}  E3={w3:.0f}  比值={w3/w2:.2f}")
# 按来源拆
for src in ("math500", "theoremqa"):
    s2 = [v for k, v in e2.items() if k.startswith(src)]
    s3 = [v for k, v in e3.items() if k.startswith(src)]
    f = lambda s: (sum(1 for x in s if x["correct"] is True), max(sum(1 for x in s if x["correct"] is not None), 1))
    a, b = f(s2), f(s3)
    print(f"  {src:10s} E2 {a[0]}/{a[1]}={a[0]/a[1]:.0%}   E3 {b[0]}/{b[1]}={b[0]/b[1]:.0%}")
# 4B 单成员表现
per = Counter()
for v in e3.values():
    for aid, d in (v.get("per_agent") or {}).items():
        per[(aid, d.get("correct") is True)] += 1
print("\nE3 各成员正确数:")
for aid in sorted({k[0] for k in per}):
    t = per[(aid, True)] + per[(aid, False)]
    nn = sum(1 for v in e3.values() for a2, d in (v.get("per_agent") or {}).items()
             if a2 == aid and d.get("correct") is None)
    print(f"  {aid:8s} 对={per[(aid,True)]:2d} 错={per[(aid,False)]:2d} 未判定={nn:2d} -> {per[(aid,True)]/max(t,1):.0%}")
