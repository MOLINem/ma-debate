import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
"""is_hidden 的正确算法：两侧都归到「一级学科」再比较。"""
import json, pathlib, collections, csv, sys
sys.path.insert(0, _ROOT_S)
from data.taxonomy import ALL_LABELS, PARENT, ancestors
from data.mtl_data import MATH500_MAP, MMLUPRO_MAP, CEVAL_MAP

ANN = pathlib.Path(_R(r"ann"))
rows = list(csv.DictReader((ANN / "necessary_domains.csv").open(encoding="utf-8-sig")))

# 分类法外标注的人工归一
FREE_ALIAS = {
    "小学数学": "数学", "数论（初等数论）": "数学", "复变函数（复分析）": "数学",
    "线性代数": "数学", "高等数学": "数学", "微积分": "数学",
    "信息论基础": "信息论", "概率论": "统计学",
}


def level(lab):
    return len(ancestors(lab))


def to_l1(lab):
    """归到一级学科（父节点是 14 门类根之一的那一层）。"""
    if lab in FREE_ALIAS:
        lab = FREE_ALIAS[lab]
    if lab not in ALL_LABELS:
        return lab
    cur = lab
    while True:
        a = ancestors(cur)
        if not a:
            return cur                      # 根
        if len(a) == 1:
            return cur                      # 父节点是根 -> cur 就是一级学科
        cur = a[0]


def surface_to_taxo(src, surf):
    s = str(surf or "")
    if src == "math500":
        return MATH500_MAP.get(s.lower())
    if src == "mmlupro":
        return MMLUPRO_MAP.get(s.lower())
    if src == "ceval":
        return CEVAL_MAP.get(s)
    return s if s in ALL_LABELS else None


print(f"{'qid':26s}{'surface':14s}{'必要学科(归一级)':30s}{'hidden'}")
print("-" * 84)
out_rows, n_h, n_nh, n_unk = [], 0, 0, 0
for r in rows:
    surf = surface_to_taxo(r["source"], r["surface_domain"])
    doms = [d for d in r["necessary_domains"].split(";") if d]
    l1 = sorted({to_l1(d) for d in doms})
    if surf is None:
        hid = None; n_unk += 1
    else:
        s1 = to_l1(surf)
        hid = any(x != s1 for x in l1)
        n_h += bool(hid); n_nh += (not hid)
    r2 = dict(r)
    r2["surface_l1"] = to_l1(surf) if surf else ""
    r2["necessary_l1"] = ";".join(l1)
    r2["is_hidden"] = "" if hid is None else ("true" if hid else "false")
    out_rows.append(r2)
    if len(out_rows) <= 14:
        print(f"{r['qid'][:24]:26s}{str(r2['surface_l1'])[:12]:14s}"
              f"{r2['necessary_l1'][:28]:30s}{r2['is_hidden']}")

n = len(out_rows)
print(f"\n归一级后 is_hidden: True={n_h}  False={n_nh}  无法判定={n_unk}")
judgeable = n_h + n_nh
print(f"  隐藏率 = {n_h/max(judgeable,1):.1%}（分母 {judgeable} 道可判定题）")

cc = collections.Counter()
for r in out_rows:
    for d in r["necessary_l1"].split(";"):
        if d: cc[d] += 1
print("\n一级学科频次:")
for k, v in cc.most_common(12):
    print(f"  {k:20s} {v}")

out = ANN / "necessary_domains.l1.csv"
with out.open("w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(out_rows[0].keys()))
    w.writeheader(); w.writerows(out_rows)
print(f"\n写出 {out}")
