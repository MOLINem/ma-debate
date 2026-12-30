"""异常溯源卡片：给一个 qid，把旁路结果 + 云终答 + 票型 + 链路径拉成一段可读输出。

用法：
  python exp/eval/trace_anomaly.py --qid "ceval:val:accountant:22" \
      --results runs/probe4b/results.jsonl --queue runs/_probe4b_queue.jsonl \
      --runs runs/arm600-c1-k8 runs/arm600-c2-k8
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def jl(p: Path):
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()] if p.exists() else []


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--qid", required=True)
    ap.add_argument("--results", default="runs/probe4b/results.jsonl")
    ap.add_argument("--queue", default="runs/_probe4b_queue.jsonl")
    ap.add_argument("--runs", nargs="*", default=[])
    ap.add_argument("--chars", type=int, default=300)
    a = ap.parse_args()
    qid = a.qid

    g = None
    for r in jl(ROOT / "data" / "questions.jsonl"):
        if r["qid"] == qid:
            g = r
            break
    print("=" * 70)
    print("QID :", qid)
    if g:
        print("SRC :", g.get("source"), "| TYPE:", g.get("answer_type"), "| GOLD:", g.get("gold"))
        print("Q   :", (g.get("question") or "")[:a.chars])
        if g.get("choices"):
            for i, c in enumerate(g["choices"]):
                print(f"   {chr(65+i)}. {c}")
    print("-" * 70)
    for run in a.runs:
        rp = Path(run) / "questions.jsonl"
        for d in jl(rp):
            if d.get("qid") == qid:
                print(f"[{run}] final={d.get('final_answer')} correct={d.get('correct')} "
                      f"tie={d.get('tie')} tie_type={d.get('tie_type')} wtok={d.get('wtok')}")
                for rd in jl(Path(run) / "rounds.jsonl"):
                    if rd.get("qid") == qid:
                        labs = [p.get("stance_label") for p in rd.get("positions", [])]
                        print(f"   round {rd.get('round')}: {labs}")
                qs = qid.replace(":", "_")
                for cand in (Path(run) / "per_q" / qs / "chains", Path(run) / "chains" / qs):
                    if cand.exists():
                        n = len(list(cand.glob("*.json")))
                        print("   chains:", cand, f"({n} files)")
                        break'
    print("-" * 70)
    for q in jl(Path(a.queue)):
        if q.get("qid") == qid:
            print("SUMMARY:", repr(q.get("summary")))
            print("SHA    :", q.get("summary_sha"))
    print("-" * 70)
    found = False
    for r in jl(Path(a.results)):
        if r.get("qid") == qid:
            found = True
            print(f"[{r.get('probe_model')}] cond={r.get('cond')} status={r.get('status')} "
                  f"answer={r.get('answer')!r} conf={r.get('confidence')!r}")
            print("   reason:", (r.get("reason") or "")[:200])
            print("   raw   :", (r.get("raw") or "")[:a.chars].replace("\n", " "))
    if not found:
        print("(no probe rows for this qid)")
    print("=" * 70)


if __name__ == "__main__":
    main()