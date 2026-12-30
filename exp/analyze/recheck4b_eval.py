"""4b 全量 3 轮复检的评估：4b 稳定性 + 用「4b 稳定对」重算难度四级。

用法：python exp\analyze\recheck4b_eval.py
输入：runs/probe4b_recheck/results.jsonl（600 题 x 3 轮，temp 0.7）
输出：runs/analysis/recheck4b_eval.json
"""
from __future__ import annotations

import collections
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def jl(p):
    p = ROOT / p
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()] if p.exists() else []


def main():
    rows = jl("runs/probe4b_recheck/results.jsonl")
    by = collections.defaultdict(list)
    for r in rows:
        by[r["qid"]].append(r)
    c1 = {d["qid"]: d for d in jl("runs/arm600-c1-k8/questions.jsonl")}
    c2 = {d["qid"]: d for d in jl("runs/arm600-c2-k8/questions.jsonl")}
    base = {d["qid"]: d for d in jl("runs/probe4b_baseline/results.jsonl")}

    dist = collections.Counter()
    per = {}
    for q, rs in by.items():
        n_ok = sum(1 for r in rs if r.get("correct") is True)
        n_none = sum(1 for r in rs if r.get("correct") is None)
        dist[(len(rs), n_ok, n_none)] += 1
        per[q] = (n_ok, len(rs))

    out = {"n_qids": len(by), "rows": len(rows),
           "dist_(rounds,correct,none)": {f"{k[0]},{k[1]},{k[2]}": v for k, v in sorted(dist.items())}}
    if len(by) < 600:
        out["note"] = f"只覆盖 {len(by)}/600 qids（可能还在跑）"
    # 稳定分类（3 轮）
    stable_right = {q for q, (k, n) in per.items() if n == 3 and k == 3}
    stable_wrong = {q for q, (k, n) in per.items() if n == 3 and k == 0}
    out["stable_right"] = len(stable_right)
    out["stable_wrong"] = len(stable_wrong)
    out["mixed"] = len(by) - len(stable_right) - len(stable_wrong)
    # 与 baseline（temp 0 一次）对照
    bk = set(base)
    out["baseline_agree_n"] = len([q for q in per if q in bk])
    b_right = {q for q in per if q in bk and base[q].get("correct") is True}
    out["baseline_right"] = len(b_right)
    if b_right:
        out["of_baseline_right_stable3"] = len(b_right & stable_right)
    # 用「4b 稳定对」重算难度四级
    def lv(q):
        w1 = c1[q].get("correct") is not True
        w2 = c2[q].get("correct") is not True
        sr = q in stable_right
        if w1 and w2 and sr: return "异常"
        if w1 and w2: return "难"
        if sr: return "简单"
        return "中间"
    lv_counter = collections.Counter(lv(q) for q in per if q in c1 and q in c2)
    out["difficulty_stable_base"] = dict(lv_counter)
    # 旧的（4b baseline 对=简单）四级
    def lv_old(q):
        w1 = c1[q].get("correct") is not True
        w2 = c2[q].get("correct") is not True
        b = base[q].get("correct") is True if q in base else False
        if w1 and w2 and b: return "异常"
        if w1 and w2: return "难"
        if b: return "简单"
        return "中间"
    out["difficulty_old_base"] = dict(collections.Counter(lv_old(q) for q in per if q in c1 and q in c2))
    print(json.dumps(out, ensure_ascii=False, indent=1))
    (ROOT / "runs" / "analysis" / "recheck4b_eval.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()