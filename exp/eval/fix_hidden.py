import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
"""修正 is_hidden：先把 surface_domain 映射到分类法词表，再比较。
并按粒度分层：一级学科（门类下）vs 知识点。
"""
import json, pathlib, collections, csv, sys
sys.path.insert(0, _ROOT_S)
from data.taxonomy import ALL_LABELS, PARENT, ancestors
from data.mtl_data import MATH500_MAP, CEVAL_MAP, MMLUPRO_MAP

ANN = pathlib.Path(_R(r"ann"))
rows = list(csv.DictReader((ANN / "necessary_domains.csv").open(encoding="utf-8-sig")))

qmap = {}
for line in open(_R(r"data\questions.jsonl"), encoding="utf-8"):
    q = json.loads(line); qmap[q["qid"]] = q


def surface_to_taxo(src, surf):
    s = str(surf or "")
    if src == "math500":
        return MATH500_MAP.get(s.lower())
    if src == "mmlupro":
        return MMLUPRO_MAP.get(s.lower())
    if src == "ceval":
        return CEVAL_MAP.get(s)
    if s in ALL_LABELS:
        return s
    return None


def rollup(label):
    """把任意标注归到『门类下的最近一级学科』，用于粒度对齐。"""
    if label in ALL_LABELS:
        a = ancestors(label)
        return a[0] if a else label
    return label


print(f"{'qid':28s}{'surface':22s}{'-> 分类法':12s}{'标注':34s}{'hidden'}")
print("-" * 108)
fixed, n_hidden, n_unknown = [], 0, 0
for r in rows:
    surf_t = surface_to_taxo(r["source"], r["surface_domain"])
    doms = [d for d in r["necessary_domains"].split(";") if d]
    if surf_t is None:
        hid = None; n_unknown += 1
    else:
        hid = any(d != surf_t for d in doms)
        n_hidden += bool(hid)
    r["surface_mapped"] = surf_t or ""
    r["is_hidden"] = "" if hid is None else ("true" if hid else "false")
    fixed.append(r)
    if len(fixed) <= 12:
        print(f"{r['qid'][:26]:28s}{str(r['surface_domain'])[:20]:22s}"
              f"{str(surf_t)[:10]:12s}{r['necessary_domains'][:32]:34s}{r['is_hidden']}")

n = len(fixed)
print(f"\n修正后 is_hidden: True={n_hidden}  False={n - n_hidden - n_unknown}  "
      f"无法判定(surface 不在分类法)={n_unknown}")
print(f"  隐藏率 = {n_hidden/max(n-n_unknown,1):.1%}（分母为可判定题）")

# 粒度检查
lv1, lv2, outside = 0, 0, 0
for r in fixed:
    for d in r["necessary_domains"].split(";"):
        if not d: continue
        if d not in ALL_LABELS:
            outside += 1
        elif PARENT.get(d) is None or PARENT.get(d) in [l for l, p in
              [(l, PARENT.get(l)) for l in ALL_LABELS] if p is None]:
            lv1 += 1
        else:
            lv2 += 1
print(f"\n粒度分布：门类/一级学科级 {lv1}  更细层级 {lv2}  分类法外 {outside}")

out = ANN / "necessary_domains.fixed.csv"
with out.open("w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(fixed[0].keys()))
    w.writeheader(); w.writerows(fixed)
print(f"写出 {out}")
