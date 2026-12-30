"""收异质云AI 3 次重复的答案：算稳定性（seed 噪声）与准确率。

用法：
  python scripts\ingest_tianxi_repeat.py
  python scripts\ingest_tianxi_repeat.py --csvs runs/probe_tianxi/repeat_template_r1.csv runs/probe_tianxi/repeat_template_r2.csv runs/probe_tianxi/repeat_template_r3.csv
输出：runs/probe_tianxi/repeat_summary.json（并打印）
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.judge import judge, answers_equivalent
from core.probe import normalize_answer


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--csvs", nargs="+", default=[
        "runs/probe_tianxi/repeat_template_r1.csv",
        "runs/probe_tianxi/repeat_template_r2.csv",
        "runs/probe_tianxi/repeat_template_r3.csv"])
    ap.add_argument("--out", default=str(Path("runs") / "probe_tianxi" / "repeat_summary.json"))
    a = ap.parse_args()

    bank = {r["qid"]: r for r in (json.loads(l) for l in (ROOT / "data" / "questions.jsonl").read_text(encoding="utf-8").splitlines() if l.strip())}
    per = defaultdict(dict)
    for i, p in enumerate(a.csvs, 1):
        path = ROOT / p
        if not path.exists():
            print("missing", path)
            continue
        for r in csv.DictReader(path.open(encoding="utf-8-sig")):
            ans = (r.get("answer") or "").strip()
            if not ans:
                continue
            g = bank.get(r["qid"])
            at = g.get("answer_type") or "numeric"
            nc = len(g.get("choices") or []) or None
            na = normalize_answer(ans, at, nc)
            c, _reason = judge(na, g.get("gold"), answer_type=at, n_choices=nc)
            per[r["qid"]][i] = {"na": na, "ok": c is True, "none": c is None,
                                "mode": (r.get("mode") or "").strip()}

    rounds = sorted({i for d in per.values() for i in d})
    out = {"n_qids": len(per), "rounds": rounds, "per_round": {}}
    for i in rounds:
        rows = [per[q][i] for q in per if i in per[q]]
        out["per_round"][str(i)] = {
            "n": len(rows),
            "acc": round(sum(1 for r in rows if r["ok"]) / max(1, len(rows)), 4),
            "none": sum(1 for r in rows if r["none"]),
            "modes": Counter(r["mode"] for r in rows).most_common(4),
        }

    # 稳定性：三次都给出等价答案（仅对有 >=2 轮的题算）
    full = [q for q in per if len(per[q]) >= 2]
    stable = 0; unstable = 0
    by_n = Counter()
    stable_wrong = 0; stable_right = 0
    unstable_right = 0; unstable_wrong = 0
    for q in full:
        d = per[q]
        idxs = sorted(d)
        ans = [d[i]["na"] for i in idxs]
        all_eq = all(answers_equivalent(ans[0], x, (bank[q].get("answer_type") or "numeric"))[0] is True for x in ans[1:])
        n_ok = sum(1 for i in idxs if d[i]["ok"])
        by_n[(len(idxs), n_ok)] += 1
        if all_eq:
            stable += 1
            if n_ok == 0: stable_wrong += 1
            else: stable_right += 1
        else:
            unstable += 1
            if n_ok >= 1: unstable_right += 1
            else: unstable_wrong += 1
    out["stability"] = {"n_full": len(full), "all_three_same": stable, "changed": unstable,
                        "stable_right": stable_right, "stable_wrong": stable_wrong,
                        "unstable_right": unstable_right, "unstable_wrong": unstable_wrong,
                        "cells_(rounds,n_correct)": {f"{k[0]},{k[1]}": v for k, v in sorted(by_n.items())}}
    txt = json.dumps(out, ensure_ascii=False, indent=1)
    print(txt)
    (ROOT / a.out).write_text(txt, encoding="utf-8")


if __name__ == "__main__":
    main()