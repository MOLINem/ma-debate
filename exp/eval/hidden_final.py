import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
"""为 surface_domain=unlabeled 的题，用分类法投影推断表面学科，再重算 is_hidden。"""
import json, pathlib, csv, sys, collections
sys.path.insert(0, _ROOT_S)
from core import project, dispatch
from data.taxonomy import ALL_LABELS, ancestors
from data.mtl_data import MATH500_MAP, MMLUPRO_MAP, CEVAL_MAP

ANN = pathlib.Path(_R(r"ann"))
rows = list(csv.DictReader((ANN / "necessary_domains.csv").open(encoding="utf-8-sig")))
qmap = {}
for line in open(_R(r"data\questions.jsonl"), encoding="utf-8"):
    q = json.loads(line); qmap[q["qid"]] = q

FREE_ALIAS = {"小学数学": "数学", "数论（初等数论）": "数学", "复变函数（复分析）": "数学",
              "线性代数": "数学", "高等数学": "数学", "微积分": "数学",
              "信息论基础": "信息论", "概率论": "统计学"}

def to_l1(lab):
    lab = FREE_ALIAS.get(lab, lab)
    if lab not in ALL_LABELS:
        return lab
    cur = lab
    while True:
        a = ancestors(cur)
        if not a:
            return cur
        if len(a) == 1:
            return cur
        cur = a[0]

def surface_from_ds(src, surf):
    s = str(surf or "")
    if src == "math500": return MATH500_MAP.get(s.lower())
    if src == "mmlupro": return MMLUPRO_MAP.get(s.lower())
    if src == "ceval":   return CEVAL_MAP.get(s)
    return s if s in ALL_LABELS else None

n_inferred = 0
out = []
for r in rows:
    surf = surface_from_ds(r["source"], r["surface_domain"])
    src_surface = "dataset"
    if surf is None:
        q = qmap.get(r["qid"])
        if q:
            d = dispatch.dispatch(q["question"], k=4)
            cand = d["final_labels"] or d["l1_labels"]
            if cand:
                surf = to_l1(cand[0])
                src_surface = "projected:" + d["layer"]
                n_inferred += 1
    doms = [d for d in r["necessary_domains"].split(";") if d]
    l1 = sorted({to_l1(d) for d in doms})
    if surf is None:
        hid = None
    else:
        s1 = to_l1(surf) if surf in ALL_LABELS else surf
        hid = any(x != s1 for x in l1)
    rr = dict(r)
    rr["surface_l1"] = to_l1(surf) if surf else ""
    rr["surface_source"] = src_surface
    rr["necessary_l1"] = ";".join(l1)
    rr["is_hidden"] = "" if hid is None else ("true" if hid else "false")
    out.append(rr)

n = len(out)
h = sum(1 for r in out if r["is_hidden"] == "true")
f = sum(1 for r in out if r["is_hidden"] == "false")
u = n - h - f
print(f"投影补齐 {n_inferred} 道")
print(f"is_hidden: True={h}  False={f}  仍无法判定={u}  （共 {n}）")
print(f"隐藏率 = {h/max(h+f,1):.1%}（分母 {h+f}）")

print("\n隐藏维度样本（True）:")
for r in out:
    if r["is_hidden"] == "true":
        print(f"  {r['qid'][:26]:28s} 表面={r['surface_l1']:10s} 需要={r['necessary_l1']}")

print("\n各表面学科下的隐藏率:")
g = collections.defaultdict(lambda: [0, 0])
for r in out:
    if r["is_hidden"] == "":
        continue
    g[r["surface_l1"]][1] += 1
    if r["is_hidden"] == "true":
        g[r["surface_l1"]][0] += 1
for k, (a, b) in sorted(g.items(), key=lambda x: -x[1][1]):
    print(f"  {k or '(空)':12s} {a}/{b} = {a/b:.0%}")

p = ANN / "necessary_domains.final.csv"
with p.open("w", encoding="utf-8-sig", newline="") as fp:
    w = csv.DictWriter(fp, fieldnames=list(out[0].keys()))
    w.writeheader(); w.writerows(out)
print(f"\n写出 {p}（接入用）")
