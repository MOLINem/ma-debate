import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
"""验证根因：把预测与真值都折叠到 14 门类，看精度是否回升。"""
import sys, csv, json, pathlib, collections
sys.path.insert(0, _ROOT_S)
from core import dispatch, project
from data.taxonomy import ancestors
from data.mtl_data import CEVAL_MAP

ANN = pathlib.Path(_R(r"ann"))
user = {r["qid"]: [d for d in (r["necessary_l1"] or "").split(";") if d]
        for r in csv.DictReader((ANN / "necessary_domains.final.csv").open(encoding="utf-8-sig"))}
qmap = {}
for line in open(_R(r"data\questions.jsonl"), encoding="utf-8"):
    q = json.loads(line); qmap[q["qid"]] = q

def door(lab):
    lab = CEVAL_MAP.get(lab, lab)
    a = ancestors(lab)
    return a[-1] if a else lab

rows = []
for qid, labs in sorted(user.items()):
    q = qmap.get(qid)
    if not q:
        continue
    d = dispatch.dispatch(q["question"], k=5)
    pred_doors = {door(l) for l in d["final_labels"]}
    truth_doors = {door(l) for l in labs}
    t_extra = truth_doors - {"理学"}
    p_extra = pred_doors - {"理学"}
    rows.append({"qid": qid, "truth_doors": sorted(truth_doors),
                 "pred_doors": sorted(pred_doors),
                 "t_extra": sorted(t_extra), "p_extra": sorted(p_extra),
                 "hit": bool(t_extra & p_extra), "has": bool(t_extra),
                 "layer": d["layer"]})

n = len(rows)
cross = [r for r in rows if r["has"]]
pure = [r for r in rows if not r["has"]]
tp = sum(1 for r in cross if r["hit"]); fn = len(cross) - tp
fp = sum(1 for r in pure if r["p_extra"]); tn = len(pure) - fp
print("折叠到 14 门类后：")
print(f"  真值跨门类 {len(cross)} 题，纯门类 {len(pure)} 题")
print(f"  TP={tp} FP={fp} FN={fn} TN={tn}")
print(f"  精确率 {tp/max(tp+fp,1):.1%}   召回率 {tp/max(tp+fn,1):.1%}   "
      f"准确率 {(tp+tn)/n:.1%}")
print(f"  仍误报的纯题: {fp}/{len(pure)}")

print("\n真值为跨门类的题：")
for r in cross:
    print(f"  {r['qid']:22s} 真值门类={','.join(r['t_extra']):8s} "
          f"预测门类={','.join(r['p_extra'])[:30] or '(无)':32s} 命中={r['hit']}")

print("\n预测门类的分布（全部 58 题）:")
c = collections.Counter(d for r in rows for d in r["pred_doors"])
for k, v in c.most_common():
    print(f"  {k:10s} {v}")
