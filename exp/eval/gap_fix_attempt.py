import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
"""修复根因②：把投影改为「14门类 + 绝对阈值」，扫阈值给出 PR 曲线。
与旧法（top-k 相对阈值，永远非空）直接对比。
"""
import sys, csv, json, pathlib, collections
sys.path.insert(0, _ROOT_S)
import numpy as np
from core import project
from data.taxonomy import TAXONOMY, ancestors
from data.mtl_data import CEVAL_MAP

ANN = pathlib.Path(_R(r"ann"))
user = {r["qid"]: [d for d in (r["necessary_l1"] or "").split(";") if d]
        for r in csv.DictReader((ANN / "necessary_domains.final.csv").open(encoding="utf-8-sig"))}
qmap = {}
for line in open(_R(r"data\questions.jsonl"), encoding="utf-8"):
    q = json.loads(line); qmap[q["qid"]] = q

ROOTS = [l for l, p in TAXONOMY if p is None]
def door(lab):
    lab = CEVAL_MAP.get(lab, lab)
    a = ancestors(lab)
    return a[-1] if a else lab

# 每个门类的「干净」标签集：只取该门类下的一级学科（去掉 C-Eval 键与 arXiv 码）
LV1 = {r: [] for r in ROOTS}
for lab, par in TAXONOMY:
    if par is None:
        continue
    a = ancestors(lab)
    if len(a) == 1:            # 父节点即根 -> 一级学科
        LV1[a[-1]].append(lab)

# 门类向量 = 其一级学科名字的均值
embs = project.embed([l for r in ROOTS for l in LV1[r]]) if any(LV1.values()) else None
idx, k = {}, 0
for r in ROOTS:
    n = len(LV1[r])
    idx[r] = (k, k + n)
    k += n
D = {r: (embs[a:b].mean(0) / (np.linalg.norm(embs[a:b].mean(0)) + 1e-9))
     for r, (a, b) in idx.items() if b > a}

print(f"门类 {len(D)} 个，一级学科标签总数 {k}")

rows = []
for qid, labs in sorted(user.items()):
    q = qmap.get(qid)
    if not q:
        continue
    v = project.embed([q["question"]])[0]
    sc = {r: float(v @ u) for r, u in D.items()}
    truth = {door(l) for l in labs}
    t_extra = truth - {"理学"}
    rows.append({"qid": qid, "sc": sc, "t_extra": sorted(t_extra),
                 "has": bool(t_extra),
                 "surface_guess": max(sc, key=sc.get)})

n = len(rows)
cross = [r for r in rows if r["has"]]
print(f"n={n}  真值跨门类 {len(cross)} 题")

def eval_tau(tau):
    tp = fp = fn = tn = 0
    for r in rows:
        pred = {d for d, s in r["sc"].items() if s >= tau}
        # 去掉最高分那个（视为表面学科），剩下的才算"额外"
        if pred:
            pred = pred - {max(pred, key=lambda d: r["sc"][d])}
        if r["has"]:
            if pred & set(r["t_extra"]): tp += 1
            else: fn += 1
        else:
            if pred: fp += 1
            else: tn += 1
    prec = tp / max(tp + fp, 1); rec = tp / max(tp + fn, 1)
    return tp, fp, fn, tn, prec, rec

print("\n" + "=" * 78)
print("阈值扫描（预测 = 超过 tau 且非最高分的门类）")
print("=" * 78)
print(f"  {'tau':>5s}{'TP':>4s}{'FP':>5s}{'FN':>5s}{'TN':>5s}{'精确率':>9s}{'召回率':>9s}{'F1':>7s}")
best = None
for tau in np.arange(0.30, 0.91, 0.05):
    tp, fp, fn, tn, p, r = eval_tau(tau)
    f1 = 2 * p * r / (p + r) if p + r else 0
    mark = ""
    if best is None or f1 > best[0]:
        best = (f1, tau, p, r, tp, fp, fn, tn)
        mark = "  <-"
    print(f"  {tau:>5.2f}{tp:>4d}{fp:>5d}{fn:>5d}{tn:>5d}{p:>9.1%}{r:>9.1%}{f1:>7.3f}{mark}")

print(f"\n最优: tau={best[1]:.2f}  精确率 {best[2]:.1%}  召回率 {best[3]:.1%}  F1={best[0]:.3f}")
print(f"      TP={best[4]} FP={best[5]} FN={best[6]} TN={best[7]}")

# 退化检查：tau 极高时是否真能输出空
allpred = []
for tau in (0.95, 0.99):
    tp, fp, fn, tn, p, r = eval_tau(tau)
    print(f"  tau={tau}: TP={tp} FP={fp} FN={fn} TN={tn}  -> "
          f"{'能输出空（TN>0）' if tn > 0 else '仍全部误报'}")

pathlib.Path(_R(r"runs\gap_fix_attempt.json")).write_text(
    json.dumps({"n": n, "n_cross": len(cross), "best": {"tau": float(best[1]),
                "precision": best[2], "recall": best[3], "f1": best[0],
                "tp": best[4], "fp": best[5], "fn": best[6], "tn": best[7]}},
               ensure_ascii=False, indent=1), encoding="utf-8")
print("\nsaved -> runs/gap_fix_attempt.json")
