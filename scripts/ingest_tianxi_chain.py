"""收异质云AI「同一条链」的 120 题结果：算被带对率，和 4b 对比（跨厂商链迁移验证）。

用法：
  python scripts\ingest_tianxi_chain.py
输出：runs/probe_tianxi_chain/summary.json（打印）
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path
from collections import Counter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.judge import judge
from core.probe import normalize_answer


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", default="runs/probe_tianxi_chain/chainonly_1000_template.csv")
    ap.add_argument("--out", default="runs/probe_tianxi_chain/summary.json")
    a = ap.parse_args()

    bank = {r["qid"]: r for r in (json.loads(l) for l in (ROOT / "data" / "questions.jsonl").read_text(encoding="utf-8").splitlines() if l.strip())}
    rows = list(csv.DictReader((ROOT / a.csv).open(encoding="utf-8-sig")))
    subs = [r for r in rows if (r.get("answer") or "").strip()]
    res = {}
    ok = none = 0
    by = Counter()
    for r in subs:
        g = bank[r["qid"]]; at = g.get("answer_type") or "numeric"; nc = len(g.get("choices") or []) or None
        na = normalize_answer((r.get("answer") or "").strip(), at, nc)
        c, _ = judge(na, g.get("gold"), answer_type=at, n_choices=nc)
        ok += 1 if c is True else 0; none += 1 if c is None else 0
        res[r["qid"]] = c is True
        by[at] += 1 if c is True else 0
    out = {"n_rows": len(rows), "n_filled": len(subs),
           "acc": round(ok / max(1, len(subs)), 4), "correct": ok, "none": none,
           "n_by_type": dict(Counter(bank[r["qid"]].get("answer_type") for r in subs))}
    # 参照：4b 同一条链（1000字）的结果
    ref = ROOT / "runs" / "probe4b_c1lead_chainonly_1000" / "results.jsonl"
    if ref.exists():
        rb = {}
        for l in ref.read_text(encoding="utf-8").splitlines():
            if not l.strip():
                continue
            d = json.loads(l); q = d["qid"]; g = bank[q]; at = g.get("answer_type") or "numeric"
            nc = len(g.get("choices") or []) or None
            na = d.get("norm_answer")
            c, _ = judge(na, g.get("gold"), answer_type=at, n_choices=nc) if na is not None else (None, "")
            rb[q] = (c is True)
        hit = sum(1 for q, okk in res.items() if q in rb and rb[q] == okk)
        out["vs_4b_same_chain"] = {"n": len([q for q in res if q in rb]), "both_agree": hit,
                                    "4b_acc": round(sum(1 for q in rb if rb[q]) / max(1, len(rb)), 4)}
    solo = ROOT / "runs" / "probe_tianxi" / "results.jsonl"
    if solo.exists():
        s = {json.loads(l)["qid"]: json.loads(l) for l in solo.read_text(encoding="utf-8").splitlines() if l.strip()}
        qq = [q for q in res if q in s]
        s_ok = sum(1 for q in qq if s[q].get("correct") is True)
        out["tianxi_solo_same_120"] = {"n": len(qq), "correct": s_ok, "acc": round(s_ok / max(1, len(qq)), 4)}
        out["flips_vs_solo"] = {"wrong_to_right": sum(1 for q in qq if s[q].get("correct") is not True and res[q]),
                                "right_to_wrong": sum(1 for q in qq if s[q].get("correct") is True and not res[q])}
    (ROOT / a.out).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()