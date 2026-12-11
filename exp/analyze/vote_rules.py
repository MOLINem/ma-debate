import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
"""三种投票规则下的 M 曲线：暴露先前"严格多数"在偶数 M 上要求全体一致的缺陷。

C-087：原实现有**三重内拟合**——成员准确率 ACC、强成员子集 S 的选择、
以及每个 M 上"取最好的子集"（`max(fn(sub) for sub in combinations(S, m))`），
全部在同一批题上完成并报告。现在给出折外口径：
  * ACC 与 S 只用训练折估计；
  * 每个 M 的子集选择也只在训练折上做，测试折只评分；
  * 5 折平均，并保留原内拟合表作对照（标注为乐观上界）。

C-088：**这套表根本不是"答案投票"**。归档里只有每题的成员**正确性标签**
（`runs/icc-probe/<qid>.json` 的 `correct`），没有成员答案文本，所以所有规则都在
`int(bool(correct))` 上跑：多数规则统计的是"多少成员答对"，平票规则用真实正确性
划分 yes/no 两侧——都含金标信息（oracle）。
因此：
  * 「严格多数」一行可以作为**真实答案多数投票的下界**：M 为奇数且金标唯一时，
    >M/2 成员答对必然使金标在答案票里过半而胜出；错误答案全部撞在一起时取到等号。
  * 「平票按最强裁决」「能力加权」两行只是**正确性聚合的启发式**，没有下界或上界
    保证，不能当作可部署投票规则的效果。
"""
import sys, json, pathlib, itertools
sys.path.insert(0, _ROOT_S)
import numpy as np
from core import verdict

ICC = pathlib.Path(_R(r"runs\icc-probe"))
KIMI = pathlib.Path(_R(r"runs\kimi120"))
icc = {}
for f in ICC.glob("*.json"):
    if f.name == "icc.json":
        continue
    j = json.loads(f.read_text(encoding="utf-8"))
    if "qid" in j: icc[j["qid"]] = j
ki = {json.loads(f.read_text(encoding="utf-8"))["qid"]:
      json.loads(f.read_text(encoding="utf-8")) for f in KIMI.glob("*.json")}

AG = ["a_math", "a_phys", "a_cs", "a_stat", "a_kimi"]
rows = []
for q in sorted(set(icc) & set(ki)):
    c = icc[q].get("correct") or {}
    if any(c.get(a) is None for a in AG[:4]): continue
    kv = ki[q].get("val")
    if kv is None: continue
    ck, _, _, _ = verdict.judge_from_text("numeric", "答案：" + str(kv), icc[q]["gold"])
    if ck is None: continue
    r = {a: int(bool(c.get(a))) for a in AG[:4]}
    r["a_kimi"] = int(bool(ck))
    rows.append(r)
n = len(rows)
ACC = {a: float(np.mean([r[a] for r in rows])) for a in AG}
order = sorted(AG, key=lambda a: -ACC[a])
print(f"n={n}  准确率: " + "  ".join(f"{a}={ACC[a]:.3f}" for a in order))
print("  输入是**正确性标签**（含金标信息），不是成员答案："
      "严格多数可视作真实答案投票的下界，另两条规则只是启发式。")


def acc_of(sub, idx):
    return float(np.mean([sum(r[a] for a in sub) * 2 > len(sub) for i, r in enumerate(rows) if i in idx]))


def vote_strict(sub, idx):
    return acc_of(sub, idx)


def vote_tie_best(sub, idx, acc):
    """平票时按『该侧最高准确率成员』裁决（acc 来自训练折）。"""
    ok = 0
    for i, r in enumerate(rows):
        if i not in idx: continue
        yes = [a for a in sub if r[a]]
        no = [a for a in sub if not r[a]]
        if len(yes) > len(no): ok += 1
        elif len(yes) < len(no): pass
        else:
            if yes and no:
                ok += (max(acc[a] for a in yes) > max(acc[a] for a in no))
    return ok / max(len(idx), 1)


def vote_weighted(sub, idx, acc):
    """按准确率加权（以 logit 为权重），平票取高权重侧。"""
    ok = 0
    for i, r in enumerate(rows):
        if i not in idx: continue
        pos = sum(np.log(acc[a] / (1 - acc[a])) for a in sub if r[a])
        neg = sum(np.log(acc[a] / (1 - acc[a])) for a in sub if not r[a])
        ok += (pos > neg)
    return ok / max(len(idx), 1)


RULES = {
    "严格多数(原实现)": lambda sub, idx, acc: vote_strict(sub, idx),
    "平票按最强裁决": vote_tie_best,
    "能力加权": vote_weighted,
}

ALL_IDX = set(range(n))
print(f"\n{'='*92}\n内拟合口径（原实现，乐观上界）\n{'='*92}")
for label, S in (("全部 5 成员", AG), ("仅强成员(≥70%)", [a for a in order if ACC[a] >= 0.70])):
    print(f"\n{label}  |S|={len(S)}")
    print(f"  {'规则':18s}" + "".join(f"{'M='+str(m):>10s}" for m in range(1, len(S) + 1)))
    for rn, fn in RULES.items():
        accs = [max(fn(sub, ALL_IDX, ACC) for sub in itertools.combinations(S, m))
                for m in range(1, len(S) + 1)]
        print(f"  {rn:18s}" + "".join(f"{a:>10.1%}" for a in accs))

# ---------------- 折外 ----------------
K = 5
folds = np.arange(n) % K


def cv_row(rn, fn, policy):
    """返回每个 M 的折外准确率；无候选子集时给 None。

    policy="all"   : 候选子集固定为全部 5 人
    policy="strong": 候选子集为训练折上 ACC>=0.70 的人（不足 2 人时退回全体）
    """
    cells = [None] * len(AG)
    for m in range(1, len(AG) + 1):
        fa, seen = [], False
        for f in range(K):
            tr = {i for i in range(n) if folds[i] != f}
            te = {i for i in range(n) if folds[i] == f}
            acc_tr = {a: float(np.mean([r[a] for i, r in enumerate(rows) if i in tr])) for a in AG}
            if policy == "all":
                S_tr = list(AG)
            else:
                S_tr = [a for a in sorted(AG, key=lambda a: -acc_tr[a]) if acc_tr[a] >= 0.70]
                if len(S_tr) < 2:
                    S_tr = list(AG)
            cands = list(itertools.combinations(S_tr, m))
            if not cands:
                continue
            seen = True
            best = max(cands, key=lambda s2: fn(s2, tr, acc_tr))
            fa.append(fn(best, te, acc_tr))
        cells[m - 1] = None if not seen else float(np.mean(fa))
    return cells


print(f"\n{'='*92}\n5 折外口径（ACC 与子集选择只在训练折上做，测试折只评分）\n{'='*92}")
cv_table = {}
for policy, plabel in (("all", "全部 5 成员"), ("strong", "仅强成员(训练折 ACC>=70%)")):
    print(f"\n{plabel}")
    print(f"  {'规则':18s}" + "".join(f"{'M='+str(m):>10s}" for m in range(1, len(AG) + 1)))
    for rn, fn in RULES.items():
        cells = cv_row(rn, fn, policy)
        cv_table[f"{policy}|{rn}"] = cells
        print(f"  {rn:18s}" + "".join(
            ("      —   " if c is None else f"{c:>10.1%}") for c in cells))

print("\n" + "=" * 92)
print("结论：M=2 的崩塌是否由投票规则造成（折外，全部 5 成员）")
print("=" * 92)
for rn in RULES:
    c = cv_table[f"all|{rn}"]
    m1, m2, m3 = c[0], c[1], c[2]
    print(f"  {rn:18s} M1={m1:.1%}  M2={m2:.1%}  M3={m3:.1%}   M2相对M1 {100*(m2-m1):+.1f}pt")
print("\n注 1：折外与内拟合的差即子集选择偏差；'—' 表示训练折的强成员子集不足以"
      "凑出该 M（不是 0）。")
print("注 2：本表在**正确性标签**上计算，规则本身用到金标（oracle）。"
      "M=2 的改善只能读作「平票处理方式对正确性聚合的影响」，"
      "不能读作真实辩论投票的可部署收益。")

pathlib.Path(_R(r"runs\vote_rules_cv.json")).write_text(
    json.dumps({"n": n, "acc": ACC, "cv": cv_table,
                "note": "ACC/子集/M 选择均在训练折内完成，5 折平均",
                "input": "correctness_labels_only（归档无成员答案文本）",
                "caveat": "规则在 int(bool(correct)) 上运行，含金标信息。"
                          "严格多数一行是真实答案多数投票的下界（奇数 M），"
                          "平票/加权两行只是正确性聚合启发式，不可作可部署投票规则效果。",
                "citable": {"strict_majority": "lower_bound",
                            "tie_best": "heuristic_only",
                            "weighted": "heuristic_only"}},
               ensure_ascii=False, indent=1), encoding="utf-8")
print("saved -> runs/vote_rules_cv.json")