import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
"""最终分析：5 成员完整矩阵（ICC 探针 4 人 + Kimi）上的合法组合比较。"""
import sys, json, pathlib, itertools
sys.path.insert(0, _ROOT_S)
import numpy as np
from core import verdict, corr

ICC = pathlib.Path(_R(r"runs\icc-probe"))
KIMI = pathlib.Path(_R(r"runs\kimi120"))
E2 = pathlib.Path(_R(r"runs\v2\e2"))

qmap = {}
for line in open(_R(r"data\questions.jsonl"), encoding="utf-8"):
    r = json.loads(line); qmap[r["qid"]] = r

icc = {}
for f in ICC.glob("*.json"):
    if f.name == "icc.json":
        continue
    j = json.loads(f.read_text(encoding="utf-8"))
    if "qid" not in j:
        continue
    icc[j["qid"]] = j
ki = {}
for f in KIMI.glob("*.json"):
    j = json.loads(f.read_text(encoding="utf-8"))
    ki[j["qid"]] = j
e2 = {}
for f in E2.glob("*.json"):
    j = json.loads(f.read_text(encoding="utf-8"))
    e2[j["qid"]] = j

AG = ["a_math", "a_phys", "a_cs", "a_stat", "a_kimi"]
CLUSTER = {"a_math": "ds", "a_phys": "ds", "a_cs": "loc", "a_stat": "loc", "a_kimi": "kimi"}

rows = []
for qid in sorted(set(icc) & set(ki)):
    gold = icc[qid]["gold"]
    vals, corr_ = {}, {}
    ok = True
    for a in AG[:4]:
        c = (icc[qid].get("correct") or {}).get(a)
        if c is None:
            ok = False; break
        v = None
        corr_[a] = c
    if not ok:
        continue
    kv = ki[qid].get("val")
    nch = None
    q = qmap.get(qid) or {}
    if kv is None:
        continue
    ck, _, _, _ = verdict.judge_from_text("numeric", "答案：" + str(kv), gold)
    if ck is None:
        continue
    corr_["a_kimi"] = 1 if ck else 0
    rows.append({"qid": qid, "gold": gold, "ok": corr_})

print(f"完整 5 成员矩阵：{len(rows)} 题")

# ---- 成员单兵 ----
print("\n成员单兵准确率")
for a in AG:
    v = [r["ok"][a] for r in rows]
    print(f"  {a:8s} {sum(v)/len(v):.1%}  (n={len(v)})")

# ---- ICC(2,1) over 5 sources ----
Y = np.array([[r["ok"][a] for a in AG] for r in rows], dtype=float)
ci = corr.combined_upper(Y)
pick = corr.pick_icc_for_inflation(ci)
infl = corr.inflate_boundaries(0.05, 0.10, 2.0, pick["icc_use"])
print(f"\nICC(2,1) = {ci['icc']:.4f}   boot[{ci['boot_lo']:.3f},{ci['boot_hi']:.3f}]  "
      f"jk[{ci['jack_min']:.3f},{ci['jack_max']:.3f}]  upper={ci['upper']:.4f}")
print(f"ci_reliable={ci['ci_reliable']}  -> 膨胀取值 ICC={pick['icc_use']:.3f} ({pick['icc_source']})")
print(f"DEFF={infl['deff']:.3f} k_inf={infl['k_inf']:.3f} A'={infl['A_prime']:.3f} "
      f"B'={infl['B_prime']:.3f} K2={infl['k2_triggered']}")

# ---- φ ----
ph = corr.phi_matrix(Y)
print("\nφ 矩阵（完整 5 成员）")
print("          " + "".join(f"{a:>9s}" for a in AG))
for i, a in enumerate(AG):
    print(f"  {a:8s}" + "".join(f"{ph[i][j]:>+9.3f}" for j in range(len(AG))))
same = [ph[AG.index("a_math")][AG.index("a_phys")], ph[AG.index("a_cs")][AG.index("a_stat")]]
cross = [ph[i][j] for i in range(len(AG)) for j in range(i+1, len(AG))
         if CLUSTER[AG[i]] != CLUSTER[AG[j]]]
print(f"\n  同簇均值 {np.mean(same):+.3f}   跨簇均值 {np.mean(cross):+.3f}   "
      f"比值 {np.mean(same)/max(np.mean(cross),1e-9):.2f}x")

# ---- 合法组合扫描 ----
def vote_acc(sub):
    ok = 0; n = 0
    for r in rows:
        vals = [r["ok"][a] for a in sub]
        s = sum(vals)
        if s * 2 > len(sub):
            ok += 1
        n += 1
    return ok / n, n

res = []
for k in (2, 3, 4, 5):
    for sub in itertools.combinations(AG, k):
        acc, n = vote_acc(sub)
        nsrc = len({CLUSTER[a] for a in sub})
        res.append({"members": list(sub), "k": k, "acc": acc, "n_sources": nsrc})
res.sort(key=lambda x: (-x["acc"], -x["n_sources"]))

print("\n组合扫描（多数投票，同一 95 题）")
print(f"{'成员':46s}{'k':>3s}{'源数':>5s}{'准确率':>9s}")
seen = set()
for r in res:
    key = (tuple(sorted(r["members"])),)
    if r["k"] > 3:
        continue
    print(f"{','.join(r['members']):46s}{r['k']:>3d}{r['n_sources']:>5d}{r['acc']:>9.1%}")
print("\n最优前 6（含 k=4/5）：")
for r in res[:6]:
    print(f"  {','.join(r['members']):52s} k={r['k']} 源={r['n_sources']} {r['acc']:.1%}")

# 源数与准确率的关系
print("\n源数 vs 平均准确率：")
for nsrc in sorted({r["n_sources"] for r in res}):
    sub = [r["acc"] for r in res if r["n_sources"] == nsrc]
    print(f"  {nsrc} 个独立源: 平均 {np.mean(sub):.1%}  (组合数 {len(sub)}, 最高 {max(sub):.1%})")

# E2 对照
e2ok = []
for r in rows:
    c = e2.get(r["qid"], {}).get("correct")
    if c is not None:
        e2ok.append((r, c))
print(f"\nE2 在同一子集上（n={len(e2ok)}）: {sum(1 for _, c in e2ok if c)/len(e2ok):.1%}")
best = res[0]
bok = 0
for r, _ in e2ok:
    vals = [r["ok"][a] for a in best["members"]]
    if sum(vals) * 2 > len(vals):
        bok += 1
print(f"最优组合 {','.join(best['members'])} 同子集: {bok/len(e2ok):.1%}  "
      f"(Δ vs E2 = {100*(bok-sum(1 for _,c in e2ok if c))/len(e2ok):+.1f}pt)")

out = pathlib.Path(_R(r"runs\final_compose.json"))
out.write_text(json.dumps({"n": len(rows), "icc": ci, "pick": pick, "inflate": infl,
                           "phi": ph, "agents": AG, "combos": res[:20]},
                          ensure_ascii=False, indent=2), encoding="utf-8")
print("\nsaved ->", out)
