import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
"""v2 分析：配对检验 + 校准曲线 + Beta 似然比拟合 + 两两 φ（不完全矩阵，注明局限）"""
import json, sys, pathlib
sys.path.insert(0, _ROOT_S)
import numpy as np
from math import comb
from collections import Counter
from core import corr, stop, debate

BASE = pathlib.Path(_R(r"runs\v2"))
OUT = pathlib.Path(_R(r"runs\v2\summary.json"))


def load(d):
    o = {}
    for f in (BASE / d).glob("*.json"):
        j = json.loads(f.read_text(encoding="utf-8"))
        o[j["qid"]] = j
    return o


e2, e3 = load("e2"), load("e3")
common = sorted(set(e2) & set(e3))
print(f"E2={len(e2)}  E3={len(e3)}  配对={len(common)}")

rows = []
for q in common:
    a, b = e2[q], e3[q]
    vals = [d.get("val") for d in (b.get("per_agent") or {}).values() if d.get("val")]
    # C-024：投票前先规范化（72° 与 72 视为同票）
    from core import verdict as _V
    rep, key, dist = _V.majority_vote(vals)
    n_norm = len(dist)
    modal = None
    if dist:
        top = max(dist.values())
        modal = top / sum(dist.values())
    vs = modal if modal is not None else float("nan")
    if rep is not None:
        _c, _, _, _ = _V.judge_from_text("numeric", "答案：" + str(rep), b["gold"])
        b["correct"] = _c
    rows.append({"qid": q, "gold": a["gold"],
                 "e2_correct": a["correct"], "e3_correct": b["correct"],
                 "e2_wtok": a["wtokens"], "e3_wtok": b["wtokens"],
                 "vote_share": vs, "modal": modal,
                 "per_agent": b.get("per_agent") or {}})

n = len(rows)
def acc(k):
    v = [r[k] for r in rows if r[k] is not None]
    return (sum(1 for x in v if x is True) / len(v) if v else float("nan")), len(v)

a2, j2 = acc("e2_correct"); a3, j3 = acc("e3_correct")
print(f"\nE2 准确率 {a2:.1%} (可判定 {j2}/{n})")
print(f"E3 准确率 {a3:.1%} (可判定 {j3}/{n})")

both = [r for r in rows if r["e2_correct"] is not None and r["e3_correct"] is not None]
b2 = sum(1 for r in both if r["e2_correct"]); b3 = sum(1 for r in both if r["e3_correct"])
e2_only = sum(1 for r in both if r["e2_correct"] and not r["e3_correct"])
e3_only = sum(1 for r in both if r["e3_correct"] and not r["e2_correct"])
nd = e2_only + e3_only
p_mcn = 1.0 if nd == 0 else min(1.0, 2 * sum(comb(nd, i) for i in range(0, min(e2_only, e3_only) + 1)) / 2 ** nd)
print(f"\n配对 n={len(both)}  E2 {b2}  E3 {b3}  E2独对{e2_only} E3独对{e3_only}  McNemar p={p_mcn:.4f}")
print(f"加权 token/题: E2={np.mean([r['e2_wtok'] for r in both]):.0f}  "
      f"E3={np.mean([r['e3_wtok'] for r in both]):.0f}  "
      f"比值={np.mean([r['e3_wtok'] for r in both])/max(np.mean([r['e2_wtok'] for r in both]),1e-9):.2f}")

# ---- 校准曲线（P3-2）----
print("\n=== 校准：P(正确答案 | 一致率) ===")
vs = [r["vote_share"] for r in rows if r["vote_share"] == r["vote_share"]]
lab = [1 if r["e3_correct"] else 0 for r in rows if r["vote_share"] == r["vote_share"]]
for d in sorted({round(v, 3) for v in vs}):
    m = [i for i, v in enumerate(vs) if round(v, 3) == d]
    print(f"  vote_share={d:.2f}  n={len(m):3d}  准确率={np.mean([lab[i] for i in m]):.1%}")

# ---- F-3 拟合 ----
print("\n=== F-3 Beta 似然比拟合 ===")
recs = [{"vote_share": r["vote_share"], "useful": 1 if r["e3_correct"] else 0}
        for r in rows if r["vote_share"] == r["vote_share"] and r["e3_correct"] is not None]
lr = stop.fit_from_records(recs)
print(f"  n={lr.n} fitted={lr.fitted} reason={lr.reason}")
if lr.fitted:
    print(f"  useful   Beta({lr.a1:.2f},{lr.b1:.2f})")
    print(f"  notuseful Beta({lr.a0:.2f},{lr.b0:.2f})")
else:
    print("  -> SPRT 保持禁用（F-3：拟合不可用即退回固定轮数，不退回 logit）")

# ---- 两两 φ（不完全矩阵）----
print("\n=== 两两 φ（仅在两成员同题都被选中时估计，注明局限）===")
agents = sorted({a for r in rows for a in r["per_agent"]})
for i in range(len(agents)):
    for j in range(i + 1, len(agents)):
        a, b = agents[i], agents[j]
        xs, ys = [], []
        for r in rows:
            da, db = r["per_agent"].get(a, {}), r["per_agent"].get(b, {})
            if da.get("correct") is not None and db.get("correct") is not None:
                xs.append(1 if da["correct"] else 0); ys.append(1 if db["correct"] else 0)
        if len(xs) < 10 or len(set(xs)) < 2 or len(set(ys)) < 2:
            print(f"  {a:7s} - {b:7s}  样本不足/无变异 (n={len(xs)})")
            continue
        rho = float(np.corrcoef(xs, ys)[0, 1])
        print(f"  {a:7s} - {b:7s}  n={len(xs):3d}  φ={rho:+.3f}")

# ---- 成员准确率 ----
print("\n=== 成员准确率 ===")
for a in agents:
    c = [r["per_agent"][a]["correct"] for r in rows
         if a in r["per_agent"] and r["per_agent"][a].get("correct") is not None]
    if c:
        print(f"  {a:8s} n={len(c):3d} 对={sum(1 for x in c if x)} -> {sum(1 for x in c if x)/len(c):.1%}")

OUT.write_text(json.dumps({
    "n_paired": n, "e2_acc": a2, "e3_acc": a3,
    "pair": {"e2": b2, "e3": b3, "e2_only": e2_only, "e3_only": e3_only, "mcnemar_p": p_mcn},
    "wtok": {"e2": float(np.mean([r["e2_wtok"] for r in both])),
             "e3": float(np.mean([r["e3_wtok"] for r in both]))},
    "beta_lr": {"fitted": lr.fitted, "reason": lr.reason, "n": lr.n},
    "calib": [{"score": d, "n": sum(1 for v in vs if round(v, 3) == d),
               "acc": float(np.mean([lab[i] for i, v in enumerate(vs) if round(v, 3) == d]))}
              for d in sorted({round(v, 3) for v in vs})],
}, ensure_ascii=False, indent=2), encoding="utf-8")
print(f"\nsaved -> {OUT}")
