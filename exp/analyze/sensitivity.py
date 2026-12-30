"""分层敏感性（PREREG §6/§7）：Δ 按 answer_type / tie / None / discuss_needed 分层。

用法：
  python exp/analyze/sensitivity.py --c1 runs/arm600-c1-k8 --c2 runs/arm600-c2-k8 \
      --table runs/probe4b/table.csv
"""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from exp.analyze.bootstrap_ci import analyze   # noqa: E402


def load(p: Path) -> dict:
    out = {}
    for l in p.read_text(encoding="utf-8").splitlines():
        if l.strip():
            d = json.loads(l)
            out[d["qid"]] = d
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--c1", required=True)
    ap.add_argument("--c2", required=True)
    ap.add_argument("--table", default="")
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    c1 = load(Path(a.c1) / "questions.jsonl")
    c2 = load(Path(a.c2) / "questions.jsonl")
    keys = sorted(set(c1) & set(c2))
    out = {"overall": analyze(c1, c2, n_boot=2000)}
    # 按答案类型
    for at in ("choice", "numeric", "symbolic"):
        sub = [k for k in keys if (c1[k].get("answer_type") == at)]
        if len(sub) >= 20:
            out[f"answer_type={at}"] = analyze({k: c1[k] for k in sub}, {k: c2[k] for k in sub}, n_boot=1000)["delta_pt"]
    # 平票
    tie = [k for k in keys if c2[k].get("tie")]
    out["c2_tie_rate"] = len(tie) / len(keys)
    out["c1_tie_rate"] = sum(1 for k in keys if c1[k].get("tie")) / len(keys)
    # None（不可判）
    out["c1_none_rate"] = sum(1 for k in keys if c1[k].get("correct") is None) / len(keys)
    out["c2_none_rate"] = sum(1 for k in keys if c2[k].get("correct") is None) / len(keys)
    # discuss_needed（若给了 table.csv）
    if a.table:
        rows = list(csv.DictReader(Path(a.table).open(encoding="utf-8")))
        dn = {}
        for r in rows:
            if r.get("probe_model", "").lower().startswith("tianxi"):
                continue
            if r.get("discuss_needed") in ("True", "False"):
                dn.setdefault(r["qid"], r["discuss_needed"] == "True")
        for flag in (True, False):
            sub = [k for k in keys if dn.get(k) is flag]
            if len(sub) >= 20:
                out[f"discuss_needed={flag}"] = analyze(
                    {k: c1[k] for k in sub}, {k: c2[k] for k in sub}, n_boot=1000)["delta_pt"]
    txt = json.dumps(out, ensure_ascii=False, indent=1)
    print(txt)
    if a.out:
        Path(a.out).write_text(txt, encoding="utf-8")


if __name__ == "__main__":
    main()