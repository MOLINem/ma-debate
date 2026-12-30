"""按 source × answer_type 分组抽题（替代退化的文本聚类），每组建 20 题供人工判「真实能力不足」。

用法：
  python exp\analyze\newpool_wrong_group_sample.py --dry-run
  python exp\analyze\newpool_wrong_group_sample.py
输出：
  runs\analysis\newpool_wrong_group_review.csv  （verdict 列留空：是/否/不确定）
  runs\analysis\newpool_wrong_group_review.md
  runs\analysis\newpool_wrong_group_summary.json
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def jl(p):
    out = []
    for l in Path(p).read_text(encoding="utf-8").split("\n"):
        l = l.rstrip("\r")
        if l.strip():
            out.append(json.loads(l))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--in", dest="inp", default="runs/probe4b_newpool/results_a_rejudged.jsonl")
    ap.add_argument("--pool", default="data/sets/new_pool_5600.jsonl")
    ap.add_argument("--per-group", type=int, default=20)
    ap.add_argument("--seed", type=int, default=20261231)
    ap.add_argument("--out", default="runs/analysis/newpool_wrong_group_review.csv")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    if a.out.endswith(".csv"):
        a.out = a.out[:-4]
    rows = jl(ROOT / a.inp)
    bank = {r["qid"]: r for r in jl(ROOT / a.pool)}
    wrong = [r for r in rows if r.get("correct") is not True and r["qid"] in bank]
    groups = defaultdict(list)
    for r in wrong:
        groups[(r.get("source"), r.get("answer_type"))].append(r)

    rng = np.random.default_rng(a.seed)
    review = []
    summ = []
    for g, rs in sorted(groups.items()):
        n = len(rs); take = min(a.per_group, n)
        pick = rng.choice(n, size=take, replace=False) if take else []
        summ.append({"source": g[0], "type": g[1], "n_wrong": n, "sampled": int(take)})
        for i in pick:
            r = rs[int(i)]; b = bank[r["qid"]]
            review.append({"group": f"{g[0]}|{g[1]}", "qid": r["qid"], "source": g[0],
                           "answer_type": g[1], "gold": r.get("gold"), "model_answer": r.get("answer"),
                           "correct": r.get("correct"), "reason": r.get("reason"),
                           "question": (b.get("question") or "").replace("\n", " ")[:400],
                           "choices": " | ".join(str(x) for x in (b.get("choices") or []))[:400],
                           "verdict": "", "note": ""})
    print("n_wrong", len(wrong), "groups", len(groups), "review rows", len(review))
    for s in summ:
        print(f"  {s['source']:14s} {s['type']:10s} n_wrong={s['n_wrong']:4d} sampled={s['sampled']:2d}")
    if a.dry_run:
        return

    outp = ROOT / (a.out + ".csv")
    outp.parent.mkdir(parents=True, exist_ok=True)
    with outp.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(review[0].keys()))
        w.writeheader(); w.writerows(review)

    lines = ["# 4b 错题按 source×answer_type 分组抽样", ""]
    for s in summ:
        lines.append(f"- {s['source']} / {s['type']}: n_wrong={s['n_wrong']}, sampled={s['sampled']}")
    lines.append("")
    for r in review:
        lines.append(f"### [{r['group']}] {r['qid']}")
        lines.append(f"gold={r['gold']} | 4b答={r['model_answer']} | correct={r['correct']} | reason={r['reason']}")
        lines.append(r["question"][:300])
        if r["choices"]:
            lines.append("选项: " + r["choices"][:300])
        lines.append("")
    (ROOT / (a.out + ".md")).write_text("\n".join(lines), encoding="utf-8")
    (ROOT / (a.out + "_summary.json")).write_text(json.dumps(
        {"n_wrong": len(wrong), "groups": summ, "n_review": len(review)}, ensure_ascii=False, indent=1),
        encoding="utf-8")
    print("saved", outp)


if __name__ == "__main__":
    main()