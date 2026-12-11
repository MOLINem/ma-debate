import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
import json, pathlib
b = json.loads(pathlib.Path(_R(r"runs\baseline-e1e2-v2.json")).read_text(encoding="utf-8"))
e3 = json.loads(pathlib.Path(_R(r"runs\e3-run1.json")).read_text(encoding="utf-8"))
p2 = b["3"]["per_q"]
p3 = {r["qid"]: r for r in e3["rows"]}
common = [k for k in p2 if k in p3]
tab = {"both_ok": 0, "e2_only": 0, "e3_only": 0, "both_bad": 0, "unjudged": 0}
for k in common:
    a = p2[k]["correct"]; c = p3[k]["correct"]
    if a is None or c is None: tab["unjudged"] += 1
    elif a and c: tab["both_ok"] += 1
    elif a and not c: tab["e2_only"] += 1
    elif c and not a: tab["e3_only"] += 1
    else: tab["both_bad"] += 1
n = len(common)
print(f"配对题目 n={n}")
print(f"  都对 {tab['both_ok']}  都错 {tab['both_bad']}  E2独对 {tab['e2_only']}  E3独对 {tab['e3_only']}")
# C-083：准确率分母原先含 None（不可判），而下面 McNemar 又排除 None，
# 两个数不同源。这里同时给"可判题"口径与"含不可判"口径。
n_dec = n - tab["unjudged"]
print(f"  E2 准确率 = {(tab['both_ok']+tab['e2_only'])/n_dec:.1%}  (可判 {n_dec} 题)")
print(f"  E3 准确率 = {(tab['both_ok']+tab['e3_only'])/n_dec:.1%}  (可判 {n_dec} 题)")
print(f"  含不可判的分母 {n} 题时为 "
      f"{(tab['both_ok']+tab['e2_only'])/n:.1%} / {(tab['both_ok']+tab['e3_only'])/n:.1%}"
      f"  —— 与 McNemar 不同源，不要混用")
print(f"  不一致对 = {tab['e2_only']+tab['e3_only']}  ->  精确 McNemar p ≈ ", end="")
k = min(tab['e2_only'], tab['e3_only']); n_d = tab['e2_only']+tab['e3_only']
from math import comb
if n_d == 0:
    print("nan (无不一致对)")
else:
    p = sum(comb(n_d, i) for i in range(0, k+1)) / 2**n_d * 2
    print(f"{min(p,1.0):.4f}")
c2 = b["3"]["stat"]["cost"]; c3 = e3["stat"]["cost"]
print(f"\n成本: E2=${c2:.6f}  E3=${c3:.6f}  比值 E3/E2 = {c3/c2:.3f}")
print(f"成本归一化准确率(每题每美元): E2={b['3']['stat']['calls']/c2:.0f} calls/$, E3={e3['stat']['calls']/c3:.0f} calls/$")
