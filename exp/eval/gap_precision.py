import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
"""用标注作真值，测分发/缺口检测的精度与召回（纯离线，只跑 embedding）。"""
import sys, csv, json, pathlib, collections
sys.path.insert(0, _ROOT_S)
import numpy as np
from core import dispatch, project
from data.taxonomy import ancestors

ANN = pathlib.Path(_R(r"ann"))
user = {r["qid"]: [d for d in (r["necessary_l1"] or "").split(";") if d]
        for r in csv.DictReader((ANN / "necessary_domains.final.csv").open(encoding="utf-8-sig"))}
qmap = {}
for line in open(_R(r"data\questions.jsonl"), encoding="utf-8"):
    q = json.loads(line); qmap[q["qid"]] = q

def door(lab):
    a = ancestors(lab)
    return a[-1] if a else lab

rows = []
for qid, labs in sorted(user.items()):
    q = qmap.get(qid)
    if not q:
        continue
    d = dispatch.dispatch(q["question"], k=5)
    pred = d["final_labels"]
    truth = set(labs)
    # 只看"需要数学以外"的判定
    t_extra = {l for l in truth if door(l) != "理学" or l != "数学"}
    t_extra = {l for l in truth if l != "数学"}
    p_set = set(pred)
    p_extra = {l for l in p_set if l != "数学"}
    inter = t_extra & p_extra
    rows.append({"qid": qid, "layer": d["layer"],
                 "truth_all": sorted(truth), "pred": pred,
                 "t_extra": sorted(t_extra), "p_extra": sorted(p_extra),
                 "tp": sorted(inter),
                 "has_truth_extra": bool(t_extra), "hit": bool(inter),
                 "fp": sorted(p_extra - t_extra), "fn": sorted(t_extra - p_extra)})

n = len(rows)
print(f"覆盖 {n}/58 题（其余缺题面）")
cross = [r for r in rows if r["has_truth_extra"]]
pure = [r for r in rows if not r["has_truth_extra"]]
print(f"真值含『非数学』的题: {len(cross)}   纯数学题: {len(pure)}")

print("\n" + "=" * 78)
print("A. 二元判定：系统是否识别出『这题需要数学以外的学科』")
print("=" * 78)
tp = sum(1 for r in cross if r["hit"])
fp = sum(1 for r in pure if r["p_extra"])
fn = len(cross) - tp
tn = len(pure) - fp
prec = tp / max(tp + fp, 1); rec = tp / max(tp + fn, 1)
print(f"  TP={tp}  FP={fp}  FN={fn}  TN={tn}")
print(f"  精确率 = {prec:.1%}   召回率 = {rec:.1%}   "
      f"准确率 = {(tp+tn)/n:.1%}")
print(f"  （随机基线：若系统总说『纯数学』，准确率 {len(pure)/n:.1%}，召回 0%）")

print("\n" + "=" * 78)
print("B. 逐题明细（真值含跨学科的 {0} 题）".format(len(cross)))
print("=" * 78)
for r in cross:
    mark = "命中" if r["hit"] else "漏检"
    print(f"  [{mark}] {r['qid']:22s} 真值={','.join(r['t_extra']):16s} "
          f"预测={','.join(r['p_extra'])[:36] or '(无)'}  层={r['layer']}")

print("\n" + "=" * 78)
print("C. 纯数学题上的误报")
print("=" * 78)
for r in pure:
    if r["p_extra"]:
        print(f"  [误报] {r['qid']:22s} 预测={','.join(r['p_extra'])[:40]} 层={r['layer']}")

print("\n" + "=" * 78)
print("D. 分层：走 L1 还是 L2/L3 对精度的影响")
print("=" * 78)
g = collections.defaultdict(lambda: [0, 0, 0])
for r in rows:
    g[r["layer"]][0] += 1
    if r["has_truth_extra"]:
        g[r["layer"]][1] += 1
        g[r["layer"]][2] += int(r["hit"])
for k, (tot, c, h) in g.items():
    print(f"  {k:14s} n={tot:2d}  其中跨学科 {c:2d}  命中 {h:2d}  "
          f"召回 {h/max(c,1):.0%}")

pathlib.Path(_R(r"runs\gap_precision.json")).write_text(
    json.dumps({"n": n, "tp": tp, "fp": fp, "fn": fn, "tn": tn,
                "precision": prec, "recall": rec, "rows": rows},
               ensure_ascii=False, indent=1), encoding="utf-8")
print("\nsaved -> runs/gap_precision.json")
