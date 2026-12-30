"""新 run 的离线体检（PREREG §4/§5 的断言落地）。

用法：python exp/eval/audit_new_runs.py runs/arm600-c2-k8 [runs/arm600-c1-k8 ...]
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from core import budget as B   # noqa: E402


def jl(p: Path):
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()] if p.exists() else []


def audit(run: Path) -> dict:
    q = jl(run / "questions.jsonl")
    r = jl(run / "rounds.jsonl")
    s = jl(run / "samples.jsonl")
    meta = json.loads((run / "meta.json").read_text(encoding="utf-8")) if (run / "meta.json").exists() else {}
    Bk = meta.get("B")
    over = [d["qid"] for d in q if Bk and float(d.get("wtok", 0)) > Bk + 1e-6]
    rounds_n = Counter(d["qid"] for d in r)
    m_dist = Counter(round(len(d.get("positions", [])), 0) for d in r)
    chains = 0
    for base in (run / "per_q", run):
        d = base / "chains"
        if d.exists() and base == run:
            chains = len(list(d.glob("**/*.json")))
            break
    if (run / "per_q").exists():
        chains = len(list((run / "per_q").glob("*/chains/*.json")))
    calls = sum(int(d.get("calls_n", 0)) for d in q)
    return {"run": run.name, "n": len(q), "over_budget": len(over),
            "runs_rounds_dist": dict(Counter(rounds_n.values())),
            "m_distribution": dict(m_dist),
            "first_round_agreement_rate": (sum(1 for d in q if d.get("first_round_agreement")) / len(q)) if q else None,
            "tie_rate": (sum(1 for d in q if d.get("tie")) / len(q)) if q else None,
            "none_rate": (sum(1 for d in q if d.get("correct") is None) / len(q)) if q else None,
            "chains_files": chains, "calls_n": calls,
            "quality": dict(Counter(d.get("equal_cost_quality") for d in q)),
            "budget_ok": not over}


def main():
    for arg in sys.argv[1:]:
        print(json.dumps(audit(Path(arg)), ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()