"""从 run 产物生成 4b/35b 旁路队列（PREREG §7；lsdata README §10.1/§11.3）。

用法：
  python scripts/make_probe_queue.py --run runs/arm600-c2-k8 --out runs/_probe4b_queue.jsonl

每条：{qid, arm, question_text, answer_type, n_choices, cloud_final, summary, summary_sha}
（不含 gold；摘要同一条给 4b 的 after 与 35b 复用）
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.prompt import render_question      # noqa: E402
from core.summary import summarize, verify    # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--out", default="runs/_probe4b_queue.jsonl")
    ap.add_argument("--arm", default="")
    a = ap.parse_args()
    run = Path(a.run) if Path(a.run).is_absolute() else ROOT / a.run
    arm = a.arm or run.name
    qrows = {}
    for line in (ROOT / "data" / "questions.jsonl").read_text(encoding="utf-8").splitlines():
        if line.strip():
            r = json.loads(line)
            qrows[r["qid"]] = r
    finals = {}
    for line in (run / "questions.jsonl").read_text(encoding="utf-8").splitlines():
        if line.strip():
            d = json.loads(line)
            finals[d["qid"]] = d
    last_round = {}
    rp = run / "rounds.jsonl"
    if rp.exists():
        for line in rp.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            d = json.loads(line)
            q = d["qid"]
            if q not in last_round or int(d.get("round", 0)) >= int(last_round[q].get("round", 0)):
                last_round[q] = d
    out = Path(a.out) if Path(a.out).is_absolute() else ROOT / a.out
    out.parent.mkdir(parents=True, exist_ok=True)
    n = 0
    with out.open("a", encoding="utf-8") as f:
        for qid, qr in finals.items():
            row = qrows.get(qid)
            if row is None:
                continue
            final = qr.get("final_answer")
            pos = (last_round.get(qid) or {}).get("positions") or []
            s = summarize(final, pos)
            ok = verify(s, final)
            rec = {"qid": qid, "arm": arm, "answer_type": row.get("answer_type"),
                   "n_choices": len(row.get("choices") or []) or None,
                   "question_text": render_question(row), "cloud_final": final,
                   "summary": s["text"], "summary_sha": s["sha"],
                   "summary_chars": s["chars"], "summary_ok": bool(ok)}
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            n += 1
    print("queue rows:", n, "->", out)


if __name__ == "__main__":
    main()