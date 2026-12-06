import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
"""机制诊断（修正版）：全部判定走 verdict.judge_from_text，None 单独标注。"""
import sys, json, pathlib
sys.path.insert(0, _ROOT_S)
from core import verdict

V2 = pathlib.Path(_R(r"runs\v2\e3"))
KIMI = pathlib.Path(_R(r"runs\kimi120"))
v2 = {}
for f in V2.glob("*.json"):
    j = json.loads(f.read_text(encoding="utf-8")); v2[j["qid"]] = j
kimi = {}
for f in KIMI.glob("*.json"):
    j = json.loads(f.read_text(encoding="utf-8")); kimi[j["qid"]] = j
qids = sorted(set(v2) & set(kimi))
print(f"交集 {len(qids)} 题")

def J(val, gold):
    if val is None:
        return None
    c, _, _, _ = verdict.judge_from_text("numeric", "答案：" + str(val), gold)
    return c

rows = []
for q in qids:
    j, k = v2[q], kimi[q]
    r = {"qid": q, "gold": k["gold"]}
    for a in ["a_math", "a_phys", "a_cs", "a_stat"]:
        d = (j.get("per_agent") or {}).get(a) or {}
        r[a] = d.get("val")
    r["a_kimi"] = k.get("val")
    for a in ["a_math", "a_phys", "a_cs", "a_stat", "a_kimi"]:
        r[a + "_ok"] = J(r[a], r["gold"])
    rows.append(r)

both = [r for r in rows if r["a_math"] is not None and r["a_phys"] is not None]
agree = [r for r in both if r["a_math"] == r["a_phys"]]
disagree = [r for r in both if r["a_math"] != r["a_phys"]]
print(f"a_math/a_phys 同意 {len(agree)} / 分歧 {len(disagree)}")

def cond(rows_, who):
    sel = [r for r in rows_ if r.get(who + "_ok") is not None]
    if not sel:
        return float("nan"), 0
    return sum(1 for r in sel if r[who + "_ok"]) / len(sel), len(sel)

print(f"\n{'成员':10s}{'全体':>9s}{'同意时':>9s}{'分歧时':>9s}{'分歧n':>7s}")
for who in ["a_cs", "a_stat", "a_kimi"]:
    a, na = cond(rows, who); b, nb = cond(agree, who); d, nd = cond(disagree, who)
    print(f"{who:10s}{a:>9.1%}{b:>9.1%}{d:>9.1%}{nd:>7d}")

print("\n=== 分歧样本（· = 未判定，不是错）===")
def s(x, gold):
    if x is None: return "·"
    c, _, _, _ = verdict.judge_from_text("numeric", "答案：" + str(x), gold)
    return "·" if c is None else ("对" if c else "错")
for r in disagree:
    print(f"  {r['qid'][:24]:26s} gold={str(r['gold'])[:8]:8s} "
          f"m={str(r['a_math'])[:7]:8s}{s(r['a_math'],r['gold'])} "
          f"p={str(r['a_phys'])[:7]:8s}{s(r['a_phys'],r['gold'])} "
          f"cs={str(r['a_cs'])[:7]:8s}{s(r['a_cs'],r['gold'])} "
          f"kimi={str(r['a_kimi'])[:7]:8s}{s(r['a_kimi'],r['gold'])}")
