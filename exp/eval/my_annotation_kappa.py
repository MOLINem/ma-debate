import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
"""我自己的标注 vs 用户标注：两套约定下的 κ 与一致性。"""
import csv, json, pathlib, itertools, collections
import numpy as np

ANN = pathlib.Path(_R(r"ann"))
user = {r["qid"]: [d for d in (r["necessary_l1"] or "").split(";") if d]
        for r in csv.DictReader((ANN / "necessary_domains.final.csv").open(encoding="utf-8-sig"))}

# 我的标注（约定 C1 = 只标实质领域；C2 = 实质领域 + 解题必需的形式工具）
M = "数学"; P = "物理学"; S = "统计学"; FM = "金融数学"; IT = "信息论"
SC = "科学计算"; EC = "理论经济学"
MINE_C1 = {
 "math500:calib:26":[M],"math500:calib:27":[M],"math500:calib:42":[M],"math500:calib:61":[M],
 "math500:calib:9":[M],"math500:calib:94":[M],
 "theoremqa:test:0":[M],"theoremqa:test:16":[M],"theoremqa:test:20":[IT],
 "theoremqa:test:22":[P],"theoremqa:test:3":[SC],"theoremqa:test:30":[M],
 "theoremqa:test:34":[M],"theoremqa:test:4":[M],"theoremqa:test:41":[FM],
 "theoremqa:test:63":[M],"theoremqa:test:69":[FM],"theoremqa:test:7":[M],
 "theoremqa:test:75":[M],"theoremqa:test:76":[SC],"theoremqa:test:78":[S],
 "theoremqa:test:89":[FM],
 "math500:calib:18":[M],"math500:calib:22":[M],"math500:calib:34":[M],"math500:calib:47":[M],
 "math500:calib:62":[M],"math500:calib:67":[M],"math500:calib:68":[M],"math500:calib:80":[M],
 "theoremqa:test:26":[FM],"theoremqa:test:39":[M],"theoremqa:test:43":[M],
 "theoremqa:test:45":[M],"theoremqa:test:52":[EC],"theoremqa:test:70":[M],
 "theoremqa:test:79":[M],"theoremqa:test:87":[M],
 "math500:calib:10":[M],"math500:calib:13":[M],"math500:calib:16":[M],"math500:calib:3":[M],
 "math500:calib:35":[M],"math500:calib:37":[M],"math500:calib:38":[M],"math500:calib:39":[M],
 "math500:calib:40":[M],"math500:calib:44":[M],"math500:calib:45":[M],"math500:calib:46":[M],
 "math500:calib:49":[M],"math500:calib:54":[M],"math500:calib:55":[M],"math500:calib:56":[M],
 "math500:calib:57":[M],"math500:calib:58":[M],"math500:calib:59":[M],"math500:calib:63":[M],
}
# C2 = C1 + 需要建模/求解时补数学，需要统计推断时补统计学
TOOL = {"theoremqa:test:22":[M],"theoremqa:test:20":[M,S],"theoremqa:test:41":[M],
        "theoremqa:test:69":[M],"theoremqa:test:26":[M],"theoremqa:test:52":[M],
        "theoremqa:test:79":[P],"theoremqa:test:78":[M],"theoremqa:test:89":[M]}
MINE_C2 = {k: sorted(set(v) | set(TOOL.get(k, []))) for k, v in MINE_C1.items()}

common = sorted(set(user) & set(MINE_C1))
print(f"用户标注 {len(user)}  我的标注 {len(MINE_C1)}  交集 {len(common)}")

def kappa(a, b):
    a = np.asarray(a); b = np.asarray(b)
    po = (a == b).mean()
    pa = collections.Counter(a); pb = collections.Counter(b)
    pe = sum(pa[k] * pb[k] for k in set(pa) | set(pb)) / (len(a) ** 2)
    return (po - pe) / (1 - pe) if pe < 1 else float("nan"), po, pe

def jaccard(x, y):
    sx, sy = set(x), set(y)
    return len(sx & sy) / len(sx | sy) if (sx | sy) else 1.0

def report(name, mine):
    exact = sum(1 for q in common if set(user[q]) == set(mine[q]))
    js = [jaccard(user[q], mine[q]) for q in common]
    hu = [1 if user[q] and any(d != "数学" for d in user[q]) else 0 for q in common]
    hm = [1 if mine[q] and any(d != "数学" for d in mine[q]) else 0 for q in common]
    k_h, po_h, pe_h = kappa(hu, hm)
    print(f"\n[{name}]")
    print(f"  集合完全相同: {exact}/{len(common)} = {exact/len(common):.1%}")
    print(f"  平均 Jaccard : {np.mean(js):.3f}")
    print(f"  『非纯数学』二元判定 κ={k_h:+.3f}  (po={po_h:.1%}, pe={pe_h:.1%})")
    diff = [q for q in common if set(user[q]) != set(mine[q])]
    print(f"  不一致 {len(diff)} 题:")
    for q in diff:
        print(f"    {q:24s} 用户={';'.join(user[q]):18s} 我={';'.join(mine[q])}")
    return exact, np.mean(js), k_h

report("C1 只标实质领域", MINE_C1)
report("C2 实质领域 + 形式工具", MINE_C2)

# 门类层面（展示 κ 的流行率悖论）
from data.taxonomy import ancestors
def door(lab):
    a = ancestors(lab)
    return a[-1] if a else lab
du = [door(user[q][0]) if user[q] else "" for q in common]
dm = [door(MINE_C1[q][0]) if MINE_C1[q] else "" for q in common]
k, po, pe = kappa(du, dm)
print(f"\n[门类层面] κ={k:+.3f} (po={po:.1%}, pe={pe:.1%})")
print(f"  分布 用户={dict(collections.Counter(du))}")
print(f"  分布 我  ={dict(collections.Counter(dm))}")
print("  -> po 很高但 pe 也高，κ 被流行率稀释；这一层的一致性不能说明标注可靠")
