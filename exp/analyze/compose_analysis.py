import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
"""跨厂商三簇离线组合分析：复用 v2 的 per_agent + kimi120，零额外调用。

可评估的组合（都基于同一批 120 题）：
  E2          N=3 自一致性（deepseek 同簇）
  E3-orig     {a_math, a_phys, a_cs}      2 同簇 deepseek + 1 本地
  E3-k2       {a_math, a_kimi}            跨厂商 2 人（平票取 kimi）
  E3-k3a      {a_math, a_phys, a_kimi}    2 同簇 + 1 跨厂商（相关块）
  E3-k3b      {a_math, a_kimi, a_cs}      3 个不同源
  E3-k3c      {a_math, a_kimi, a_stat}    3 个不同源（弱成员）
  E3-k3d      {a_kimi, a_cs, a_stat}      跨厂商 + 两个弱本地
"""
import json, pathlib, itertools, sys
sys.path.insert(0, _ROOT_S)
import numpy as np

V2 = pathlib.Path(_R(r"runs\v2\e3"))
KIMI = pathlib.Path(_R(r"runs\kimi120"))
OUT = pathlib.Path(_R(r"runs\compose.json"))

v2 = {}
for f in V2.glob("*.json"):
    j = json.loads(f.read_text(encoding="utf-8"))
    v2[j["qid"]] = j
kimi = {}
for f in KIMI.glob("*.json"):
    j = json.loads(f.read_text(encoding="utf-8"))
    kimi[j["qid"]] = j
qids = sorted(set(v2) & set(kimi))
print(f"v2={len(v2)}  kimi={len(kimi)}  交集={len(qids)}")
if not qids:
    raise SystemExit("no overlap yet")

def val_of(j, aid):
    d = (j.get("per_agent") or {}).get(aid)
    return None if not d else d.get("val")

from core import verdict as _V

def vote(vals, tie_prefer=None):
    rep, key, dist = _V.majority_vote(vals, "numeric", tie_prefer=tie_prefer)
    return rep

def judge(pick, gold):
    if pick is None or gold is None:
        return None
    c, _, _, _ = _V.judge_from_text("numeric", "答案：" + str(pick), gold)
    return c

COMBOS = {
    "E3-orig":  ["a_math", "a_phys", "a_cs"],
    "E3-k2":    ["a_math", "a_kimi"],
    "E3-k3a":   ["a_math", "a_phys", "a_kimi"],
    "E3-k3b":   ["a_math", "a_kimi", "a_cs"],
    "E3-k3c":   ["a_math", "a_kimi", "a_stat"],
    "E3-k3d":   ["a_kimi", "a_cs", "a_stat"],
}

res = {}
rows = []
for q in qids:
    j = v2[q]; k = kimi[q]
    gold = k["gold"]
    vals = {a: val_of(j, a) for a in ["a_math", "a_phys", "a_cs", "a_stat"]}
    vals["a_kimi"] = k.get("val")
    row = {"qid": q, "gold": gold, "vals": vals}
    for name, members in COMBOS.items():
        present = [vals.get(m) for m in members]
        # C-082：旧式无条件把 a_kimi 当平票偏好，即使它不在该组合里，
        # 于是 1 票的 Kimi 可以替 3 个成员决定答案。
        tp = vals.get("a_kimi") if "a_kimi" in members else None
        pick = vote(present, tie_prefer=tp)
        row[name] = judge(pick, gold)
        row[name + "_pick"] = pick
    rows.append(row)

print("\n" + "=" * 84)
print(f"{'组合':10s}{'成员':34s}{'可判定':>7s}{'准确率':>9s}{'唯一源数':>9s}")
print("=" * 84)
for name, members in COMBOS.items():
    v = [r[name] for r in rows if r[name] is not None]
    acc = sum(1 for x in v if x) / len(v) if v else float("nan")
    nsrc = len({("kimi" if m == "a_kimi" else ("local" if m in ("a_cs", "a_stat") else "ds")) for m in members})
    print(f"{name:10s}{','.join(members):34s}{len(v):>7d}{acc:>9.1%}{nsrc:>9d}")
    res[name] = {"members": members, "n_judged": len(v), "acc": acc, "n_sources": nsrc}

# 成员单独准确率（含 kimi）
print("\n成员单兵准确率：")
for a in ["a_math", "a_phys", "a_cs", "a_stat", "a_kimi"]:
    v = [r["vals"].get(a) for r in rows if r["vals"].get(a)]
    if not v:
        continue
    jd = [judge(x, r["gold"]) for x, r in zip(v, [r for r in rows if r["vals"].get(a)])]
    jd = [x for x in jd if x is not None]
    print(f"  {a:8s} n={len(jd):3d} 准确率={sum(1 for x in jd if x)/max(len(jd),1):.1%}")

# φ 矩阵（含 kimi）
print("\nφ 矩阵（同题都有值的配对）：")
agents = ["a_math", "a_phys", "a_cs", "a_stat", "a_kimi"]
def corr_val(a):
    out = {}
    for r in rows:
        v = r["vals"].get(a)
        if v is None or r["gold"] is None:
            continue
        c = judge(v, r["gold"])
        if c is not None:
            out[r["qid"]] = 1 if c else 0
    return out
cv = {a: corr_val(a) for a in agents}
print("          " + "".join(f"{a:>9s}" for a in agents))
phi = {}
for a in agents:
    line = f"  {a:8s}"
    for b in agents:
        common = set(cv[a]) & set(cv[b])
        if len(common) < 8:
            line += f"{'n/a':>9s}"; continue
        xs = [cv[a][q] for q in common]; ys = [cv[b][q] for q in common]
        if len(set(xs)) < 2 or len(set(ys)) < 2:
            line += f"{'n/a':>9s}"; continue
        v = float(np.corrcoef(xs, ys)[0, 1])
        phi[f"{a}|{b}"] = {"phi": v, "n": len(common)}
        line += f"{v:>+9.3f}"
    print(line)

same = [phi[k]["phi"] for k in phi if ("a_math|a_phys" in k or "a_cs|a_stat" in k)]
cross_vendor = [phi[k]["phi"] for k in phi if "a_kimi" in k]
cross_cluster = [phi[k]["phi"] for k in phi if "a_kimi" not in k and k not in ("a_math|a_phys",) and "a_cs|a_stat" not in k]
print(f"\n  同簇均值      = {np.mean(same):+.3f} (n={len(same)})")
print(f"  跨簇(同厂商外) = {np.mean(cross_cluster):+.3f} (n={len(cross_cluster)})")
print(f"  跨厂商均值    = {np.mean(cross_vendor):+.3f} (n={len(cross_vendor)})")

# ---------------- 配对比较（关键：各组合可判定数不同，必须按交集比） ----------------
E2 = pathlib.Path(_R(r"runs\v2\e2"))
e2 = {}
for f in E2.glob("*.json"):
    j = json.loads(f.read_text(encoding="utf-8"))
    e2[j["qid"]] = j.get("correct")

print("\n" + "=" * 88)
print("配对比较：与 E3-orig 在『双方都可判定』的交集上比较")
print("=" * 88)
ref = "E3-orig"
for name in COMBOS:
    common = [r for r in rows if r[name] is not None and r[ref] is not None]
    if len(common) < 10:
        print(f"  {name:10s} 交集不足 ({len(common)})")
        continue
    a = sum(1 for r in common if r[name])
    b = sum(1 for r in common if r[ref])
    only_new = sum(1 for r in common if r[name] and not r[ref])
    only_ref = sum(1 for r in common if r[ref] and not r[name])
    print(f"  {name:10s} n={len(common):3d}  {name}={a/len(common):.1%}  "
          f"{ref}={b/len(common):.1%}  Δ={100*(a-b)/len(common):+.1f}pt  "
          f"新增独对={only_new} 丢失={only_ref}")

print("\n与 E2 自一致性配对：")
for name in COMBOS:
    common = [r for r in rows if r[name] is not None and e2.get(r["qid"]) is not None]
    if len(common) < 10:
        continue
    a = sum(1 for r in common if r[name])
    b = sum(1 for r in common if e2[r["qid"]])
    print(f"  {name:10s} n={len(common):3d}  组合={a/len(common):.1%}  E2={b/len(common):.1%}  "
          f"Δ={100*(a-b)/len(common):+.1f}pt")

OUT.write_text(json.dumps({"n": len(rows), "combos": res, "phi": phi,
                           "phi_same": float(np.mean(same)),
                           "phi_cross_cluster": float(np.mean(cross_cluster)),
                           "phi_cross_vendor": float(np.mean(cross_vendor))},
                          ensure_ascii=False, indent=2), encoding="utf-8")
print("\nsaved ->", OUT)
