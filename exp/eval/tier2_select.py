"""从 4b 旁路结果里挑出二级子集（4b solo 错 且 after 也错）→ 给 35b 复用同一份摘要。

用法：
  python exp/eval/tier2_select.py --queue runs/_probe4b_queue.jsonl \
      --results runs/probe4b/results.jsonl --out runs/_tier2_queue.jsonl
可选：--model qwen3-vl:4b-instruct（默认只取该 probe_model 的行）
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from core.judge import judge   # noqa: E402


def jl(p: Path):
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()] if p.exists() else []


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--queue", required=True)
    ap.add_argument("--results", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--model", default="")
    a = ap.parse_args()

    gold = {r["qid"]: r for r in jl(ROOT / "data" / "questions.jsonl")}
    queue = {(d["qid"], d.get("arm")): d for d in jl(Path(a.queue))}
    rows = defaultdict(dict)
    for r in jl(Path(a.results)):
        if a.model and r.get("probe_model") != a.model:
            continue
        rows[(r["qid"], r.get("arm"))][r.get("cond")] = r

    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    n = 0
    with out.open("w", encoding="utf-8") as f:
        for key, conds in rows.items():
            solo, after = conds.get("solo"), conds.get("after")
            if not solo or not after:
                continue
            qid, arm = key
            g = gold.get(qid) or {}
            at = g.get("answer_type") or "numeric"
            nc = len(g.get("choices") or []) or None
            s_ok = judge(solo.get("norm_answer"), g.get("gold"), answer_type=at, n_choices=nc)[0]
            a_ok = judge(after.get("norm_answer"), g.get("gold"), answer_type=at, n_choices=nc)[0]
            if s_ok is False and a_ok is False:
                item = dict(queue.get((qid, arm)) or {})
                if not item:
                    continue
                item["tier2_reason"] = "4b_solo_wrong_and_not_corrected"
                item["probe_model_4b"] = solo.get("probe_model")
                f.write(json.dumps(item, ensure_ascii=False) + "\n")
                n += 1
    print("tier2 rows:", n, "->", out)


if __name__ == "__main__":
    main()