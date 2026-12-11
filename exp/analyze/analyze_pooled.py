import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
"""合并 v4-250 + v4b-50 = 300 题，做配对检验（未加权 / 能力加权）。

C-087：原实现用**全样本**估计成员能力 W，再用同一批样本报加权投票的成绩——
权重、题目、评分是同一份数据，属于内拟合。现在：
  * 「能力加权(全样本拟合)」保留，作为乐观上界，明确标注；
  * 「能力加权(5折外拟合)」为正式口径：W 只在训练折上估计，测试折只评分；
  * 「未加权」不含可调参数，不受影响（不需要折）。
主结论改看折外口径。
"""
import sys, json, pathlib, collections
from math import comb
sys.path.insert(0, _ROOT_S)
import numpy as np
from core import verdict

RUNS = ["v4-250", "v4b-50"]
qmap = {}
for line in open(_R(r"data\questions.jsonl"), encoding="utf-8"):
    q = json.loads(line); qmap[q["qid"]] = q

e2, rounds = {}, {}
for run in RUNS:
    R = pathlib.Path(_R(r"runs")) / run
    if not (R / "labels.jsonl").exists():
        print(f"  跳过 {run}（无 labels）"); continue
    L = [json.loads(l) for l in (R / "labels.jsonl").open(encoding="utf-8")]
    for x in L:
        if x["qid"].endswith("#e2"):
            e2[x["qid"].replace("#e2", "")] = x
    for l in (R / "rounds.jsonl").open(encoding="utf-8"):
        j = json.loads(l); rounds[j["qid"]] = j
print(f"合并：E2 {len(e2)} 题，E3 {len(rounds)} 题")

recs, memacc = [], collections.defaultdict(lambda: [0, 0])
for qid, rd in rounds.items():
    q = qmap.get(qid)
    if not q: continue
    at = q["answer_type"]; nch = len(q["choices"]) if q.get("choices") else None
    mem = []
    for p in rd["positions"]:
        v = p["stance_label"] or None
        c = None
        if v:
            c, _, _, _ = verdict.judge_from_text(at, "答案：" + str(v), q["gold"], n_choices=nch)
        if c is not None:
            memacc[p["agent_id"]][1] += 1; memacc[p["agent_id"]][0] += (c is True)
        mem.append({"a": p["agent_id"], "v": v, "c": c})
    recs.append({"qid": qid, "at": at, "gold": q["gold"], "nch": nch, "mem": mem})
AT = {r["qid"]: r["at"] for r in recs}

W_all = {a: v[0] / max(v[1], 1) for a, v in memacc.items()}
print("成员准确率（全样本，仅作对照）: "
      + "  ".join(f"{a}={v:.1%}" for a, v in sorted(W_all.items(), key=lambda x: -x[1])))


def fit_W(subset):
    """只在给定子集上估计成员能力（折外口径的关键）。"""
    acc = collections.defaultdict(lambda: [0, 0])
    for r in subset:
        for m in r["mem"]:
            if m["c"] is not None:
                acc[m["a"]][1] += 1; acc[m["a"]][0] += (m["c"] is True)
    return {a: v[0] / max(v[1], 1) for a, v in acc.items()}


def vote(mem, weighted, W):
    vals = [(m["v"], m) for m in mem if m["v"]]
    if not vals: return None
    if not weighted:
        rep, _, _ = verdict.majority_vote([v for v, _ in vals], "numeric"); return rep
    sc, rp = collections.defaultdict(float), {}
    for v, m in vals:
        a = min(max(W.get(m["a"], 0.5), 0.05), 0.95)
        k = verdict.normalize_answer(v, "numeric")
        sc[k] += float(np.log(a / (1 - a))); rp.setdefault(k, v)
    return rp[max(sc, key=sc.get)]


def decide(rec, weighted, W):
    pick = vote(rec["mem"], weighted, W)
    if pick is None: return None
    c, _, _, _ = verdict.judge_from_text(rec["at"], "答案：" + str(pick), rec["gold"],
                                         n_choices=rec["nch"])
    return c


def run_all(weighted, W):
    det = {}
    for r in recs:
        c = decide(r, weighted, W)
        if c is not None:
            det[r["qid"]] = c
    return det


K = 5
folds = np.arange(len(recs)) % K
det_cv, W_folds = {}, []
for f in range(K):
    tr = [recs[i] for i in range(len(recs)) if folds[i] != f]
    te = [recs[i] for i in range(len(recs)) if folds[i] == f]
    W_tr = fit_W(tr)                      # 权重只用训练折
    W_folds.append(W_tr)
    for r in te:                          # 测试折只评分
        c = decide(r, True, W_tr)
        if c is not None:
            det_cv[r["qid"]] = c

# 诊断：折内权重偏离全样本多少？换权重后有多少题判定翻转？
# 两者都很小时，折外与内拟合数字相同是正常结论，而不是"没做交叉验证"。
_dev = [abs(W_tr.get(a, 0.5) - W_all.get(a, 0.5)) for W_tr in W_folds for a in W_all]
det_in = run_all(True, W_all)
_flip = sum(1 for q in det_cv if q in det_in and det_cv[q] is not det_in[q])
print(f"折外诊断：折内权重偏离全样本 平均 {100*float(np.mean(_dev)):.2f}pt / 最大 "
      f"{100*float(np.max(_dev)):.2f}pt；换权重后判定翻转 {_flip}/{len(det_cv)} 题")

VARIANTS = [
    ("未加权", run_all(False, W_all), "无参数"),
    ("能力加权(全样本拟合)", run_all(True, W_all), "内拟合，乐观"),
    ("能力加权(5折外拟合)", det_cv, "折外，正式口径"),
]

print("\n" + "=" * 100)
print(f"{'聚合':22s}{'n':>6s}{'E2':>9s}{'E3':>9s}{'Δ':>10s}{'不一致':>8s}{'比':>10s}{'p':>10s}  口径")
print("=" * 100)
summary = {}
for tag, det, note in VARIANTS:
    per = collections.defaultdict(lambda: [0, 0])
    for qid, c in det.items():
        at = AT.get(qid, "?")
        per[at][1] += 1; per[at][0] += (c is True)
    pairs = [(e2[q]["correct"], det[q]) for q in det if q in e2 and e2[q]["correct"] is not None]
    if not pairs:
        print(f"{tag:22s} 无配对样本"); continue
    b2 = sum(1 for a, b in pairs if a); b3 = sum(1 for a, b in pairs if b)
    o2 = sum(1 for a, b in pairs if a and not b); o3 = sum(1 for a, b in pairs if b and not a)
    nd = o2 + o3
    p = 1.0 if nd == 0 else min(1.0, 2 * sum(comb(nd, i) for i in range(min(o2, o3) + 1)) / 2 ** nd)
    print(f"{tag:22s}{len(pairs):>6d}{b2/len(pairs):>9.1%}{b3/len(pairs):>9.1%}"
          f"{100*(b3-b2)/len(pairs):>+9.1f}pt{nd:>8d}{f'{o2}:{o3}':>10s}{p:>10.4f}  {note}")
    summary[tag] = dict(n=len(pairs), e2=b2/len(pairs), e3=b3/len(pairs),
                        delta=b3/len(pairs)-b2/len(pairs), nd=nd, o2=o2, o3=o3, p=p,
                        note=note,
                        per_at={k: v[0]/max(v[1], 1) for k, v in per.items()})
print("=" * 100)

print("\n分题型（能力加权 5 折外拟合）:")
for k, v in summary.get("能力加权(5折外拟合)", {}).get("per_at", {}).items():
    print(f"  {k:8s} {v:.1%}")

d = summary["未加权"]["delta"]; p = summary["未加权"]["p"]
print(f"\n主结论（未加权）：Δ = {100*d:+.1f}pt, p = {p:.4f}, "
      f"{'显著' if p < 0.05 else '仍未达显著'}")
for tag in ("能力加权(全样本拟合)", "能力加权(5折外拟合)"):
    if tag in summary:
        dw, pw = summary[tag]["delta"], summary[tag]["p"]
        print(f"{tag}：Δ = {100*dw:+.1f}pt, p = {pw:.4f} -> "
              f"{'未达显著' if pw > 0.05 else '显著差异'}")
print("\n注：'全样本拟合'与'折外拟合'的差就是内拟合带来的乐观偏差；报告以折外为准。")

pathlib.Path(_R(r"runs\pooled300.json")).write_text(
    json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
print("\nsaved -> runs/pooled300.json")