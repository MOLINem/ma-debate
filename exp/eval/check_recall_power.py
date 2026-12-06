import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
"""回答两个问题：学科 agent 召回率；样本量是否足够。"""
import json, pathlib, collections
import numpy as np
from math import comb

R = pathlib.Path(_R(r"runs"))
bank = json.loads((pathlib.Path(_R(r"data")) / "bank_index.json").read_text(encoding="utf-8"))
lab = {q: l for q, l in zip(bank["qids"], bank["labels"])}

print("=" * 92)
print("A. 学科 agent 召回（v7-mfix，24 题）")
print("=" * 92)
rt = [json.loads(l) for l in (R / "v7-mfix" / "routing.jsonl").open(encoding="utf-8")]
inc = insc = has = nocov = 0
detail = []
for x in rt:
    truth = set(lab.get(x["qid"], []))
    if not truth:
        nocov += 1
        detail.append((x["qid"], "无原生标签", "-", "-"))
        continue
    has += 1
    c_ok = bool(truth & set(x["cand_ids"]))
    s_ok = bool(truth & set(x["selected"]))
    inc += c_ok; insc += s_ok
    detail.append((x["qid"][:30], ",".join(sorted(truth))[:14],
                   "在K内" if c_ok else "不在K内", "已选" if s_ok else "未选"))
print(f"  有原生学科标签的题 {has}/{len(rt)}（其余 {nocov} 题无标签，无法评测召回）")
print(f"  真值学科 ∈ 候选池 K=30 : {inc}/{has} = {inc/max(has,1):.1%}")
print(f"  真值学科 ∈ 实际入选 M : {insc}/{has} = {insc/max(has,1):.1%}")
print()
print(f"  {'qid':30s}{'真值学科':16s}{'K内':12s}{'入选':8s}")
for d in detail[:24]:
    print(f"  {d[0]:30s}{str(d[1]):16s}{str(d[2]):12s}{str(d[3]):8s}")

print("\n" + "=" * 92)
print("B. 样本量：当前 24 题能分辨多大的差异？")
print("=" * 92)
def need_n(disc_rate, ratio_hi=2/3, power=0.8, alpha=0.05):
    """McNemar 需要的题量：给定不一致率与不一致对内的比例。"""
    z_a, z_b = 1.959964, 0.8416212
    psi = np.log(ratio_hi / (1 - ratio_hi))
    n_disc = ((z_a * np.sqrt(1) + z_b * np.sqrt(1 - psi**2 * (1/ratio_hi/(1-ratio_hi)))) / psi) ** 2
    return n_disc, n_disc / disc_rate if disc_rate > 0 else float("inf")

lb = [json.loads(l) for l in (R / "v7-mfix" / "labels.jsonl").open(encoding="utf-8")]
r1 = {x["qid"][:-3]: x["correct"] for x in lb if x["qid"].endswith("#R1")}
r2 = {x["qid"][:-3]: x["correct"] for x in lb if x["qid"].endswith("#R2")}
ks = [k for k in r1 if k in r2 and r1[k] is not None and r2[k] is not None]
nd = sum(1 for k in ks if r1[k] != r2[k])
print(f"  R1 vs R2：配对 {len(ks)} 题，不一致对 {nd}，不一致率 {nd/len(ks):.1%}")
nd_need, n_need = need_n(nd/len(ks))
print(f"  以 2:1 不一致比、80% 功效、α=0.05 计：需约 {nd_need:.0f} 个不一致对 → 约 {n_need:.0f} 题")
print(f"  当前 {len(ks)} 题，覆盖率 {len(ks)/n_need:.0%}")

e2l = [json.loads(l) for l in (R / "v7-e2" / "labels.jsonl").open(encoding="utf-8")]
e2 = {x["qid"]: x["correct"] for x in e2l}
ks2 = [k for k in e2 if k in r2 and e2[k] is not None and r2[k] is not None]
nd2 = sum(1 for k in ks2 if e2[k] != r2[k])
print(f"\n  E2 vs v7-R2：配对 {len(ks2)} 题，不一致对 {nd2}，不一致率 {nd2/len(ks2):.1%}")
nd_need2, n_need2 = need_n(nd2/len(ks2) if nd2 else 0.09)
print(f"  需约 {nd_need2:.0f} 个不一致对 → 约 {n_need2:.0f} 题")
print(f"  当前 {len(ks2)} 题，覆盖率 {len(ks2)/n_need2:.0%}")

print("\n" + "=" * 92)
print("C. 数据使用情况")
print("=" * 92)
tot = sum(1 for _ in open(_R(r"data\questions.jsonl"), encoding="utf-8"))
print(f"  题库总量 {tot} 题；终版使用 24 题 = {24/tot:.2%}")
print(f"  run 目录数 {len(list(R.glob('v*')))}")
