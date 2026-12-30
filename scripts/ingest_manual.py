"""把 manual_template.csv（人工输入的答案）收成 results.jsonl，判对错、打 acc。

用法：
  python scripts\ingest_manual.py                         # 读 runs/probe_tianxi/manual_template.csv
  python scripts\ingest_manual.py --model tianxi --csv <path>
输出：runs/probe_tianxi/results.jsonl（与 probe 同字段）并打印 acc
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.judge import judge
from core.probe import normalize_answer


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", nargs="+", default=["runs/probe_tianxi/manual_template.csv"])
    ap.add_argument("--model", default="tianxi")
    ap.add_argument("--out", default="runs/probe_tianxi/results.jsonl")
    a = ap.parse_args()

    rows = {json.loads(l)["qid"]: json.loads(l)
            for l in (ROOT / "data" / "questions.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()}
    csvps = [ROOT / c for c in (a.csv if isinstance(a.csv, list) else [a.csv])]
    out = ROOT / a.out
    out.parent.mkdir(parents=True, exist_ok=True)
    n = ok = none = 0
    with out.open("w", encoding="utf-8") as f:
        rows_in = []
        for p_ in csvps:
            if p_.exists():
                rows_in += list(csv.DictReader(p_.open(encoding="utf-8-sig")))
        for r in rows_in:
            qid = (r.get("qid") or "").strip()
            ans = (r.get("answer") or "").strip()
            if not qid or not ans:
                continue          # 空行（还没填的）不写进 results
            g = rows.get(qid)
            if g is None:
                continue
            at = g.get("answer_type") or "numeric"
            nc = len(g.get("choices") or []) or None
            na = normalize_answer(ans, at, nc) if ans else None
            c, reason = judge(na, g.get("gold"), answer_type=at, n_choices=nc) if ans else (None, "empty")
            rec = {"qid": qid, "probe_model": a.model, "cond": "solo", "source": "manual",
                   "status": "ok" if ans else "empty", "answer": ans, "norm_answer": na,
                   "correct": c, "reason": reason,
                   "reason_text": (r.get("reason") or "").strip(),
                   "conf": (r.get("confidence") or "").strip().lower() or None,
                   "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            n += 1
            ok += 1 if c is True else 0
            none += 1 if c is None else 0
    print(f"ingested {n} -> {out}")
    if n:
        print(f"acc = {ok}/{n} = {ok/n:.1%}  (none {none/n:.1%})")


if __name__ == "__main__":
    main()