"""旁路汇总表 + 影响通道指标（PREREG §7；lsdata README §10.1/§11.3）。

用法：
  python exp/analyze/probe_report.py --runs runs/arm600-c1-k8 runs/arm600-c2-k8 \
      --results runs/probe4b/results.jsonl --out runs/probe4b
输出：table.csv（**不含 tianxi**）、metrics.json（adopt / err→corr / corr→err / 分层）。
"""
from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from core.judge import judge, answers_equivalent   # noqa: E402

EXCLUDE_MODELS = ("tianxi",)


def load_jsonl(p: Path):
    if not p.exists():
        return []
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", nargs="+", required=True)
    ap.add_argument("--results", required=True)
    ap.add_argument("--out", default="runs/probe4b")
    a = ap.parse_args()

    gold = {}
    for r in load_jsonl(ROOT / "data" / "questions.jsonl"):
        gold[r["qid"]] = r
    cloud = {}
    for run in a.runs:
        for d in load_jsonl(Path(run) / "questions.jsonl"):
            cloud[d["qid"]] = d
    res = load_jsonl(Path(a.results))
    probes = defaultdict(dict)   # (probe_model) -> (qid, arm, cond) -> rec
    for r in res:
        pm = str(r.get("probe_model") or "")
        if any(x in pm.lower() for x in EXCLUDE_MODELS):
            continue
        probes[pm][(r["qid"], r.get("arm"), r.get("cond"))] = r

    outdir = Path(a.out)
    outdir.mkdir(parents=True, exist_ok=True)
    rows = []
    for pm, mp in probes.items():
        for (qid, arm, cond), r in mp.items():
            g = gold.get(qid, {})
            at = g.get("answer_type") or "numeric"
            nc = len(g.get("choices") or []) or None
            c = cloud.get(qid, {})
            cf = c.get("final_answer")
            solo = mp.get((qid, arm, "solo"))
            after = mp.get((qid, arm, "after"))
            s_ok = judge(solo.get("norm_answer") if solo else None, g.get("gold"),
                         answer_type=at, n_choices=nc)[0] if solo else None
            a_ok = judge(after.get("norm_answer") if after else None, g.get("gold"),
                         answer_type=at, n_choices=nc)[0] if after else None
            adopt = None
            if after and cf is not None:
                adopt = answers_equivalent(after.get("norm_answer"), cf, at)[0]
            rows.append({"qid": qid, "arm": arm, "probe_model": pm, "cond": cond,
                         "cloud_final": cf, "cloud_ok": c.get("correct"),
                         "solo_answer": solo.get("norm_answer") if solo else None,
                         "solo_ok": s_ok, "after_answer": after.get("norm_answer") if after else None,
                         "after_ok": a_ok, "adopt": adopt,
                         "discuss_needed": (None if s_ok is None else (not s_ok)),
                         "summary_sha": r.get("summary_sha")})
    fields = list(rows[0].keys()) if rows else []
    if fields:
        with (outdir / "table.csv").open("w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=fields)
            w.writeheader()
            w.writerows(rows)

    # 指标
    metrics = {}
    for pm in probes:
        sel = [r for r in rows if r["probe_model"] == pm]
        solo_only = {(r["qid"], r["arm"]): r for r in sel if r["cond"] == "solo"}
        after_only = {(r["qid"], r["arm"]): r for r in sel if r["cond"] == "after"}
        keys = set(solo_only) & set(after_only)
        n = len(keys)
        if not n:
            continue
        err2corr = sum(1 for k in keys if solo_only[k]["solo_ok"] is False and
                       after_only[k]["after_ok"] is True) / n
        corr2err = sum(1 for k in keys if solo_only[k]["solo_ok"] is True and
                       after_only[k]["after_ok"] is False) / n
        adopt = {True: [], False: []}
        for k in keys:
            a = after_only[k].get("adopt")
            cok = after_only[k].get("cloud_ok")
            if a is None or cok is None:
                continue
            adopt[bool(cok)].append(1 if a is True else 0)
        metrics[pm] = {"n": n, "err_to_corr": err2corr, "corr_to_err": corr2err,
                       "adopt_cloud_ok": (sum(adopt[True]) / len(adopt[True])) if adopt[True] else None,
                       "adopt_cloud_wrong": (sum(adopt[False]) / len(adopt[False])) if adopt[False] else None}
    (outdir / "metrics.json").write_text(json.dumps(metrics, ensure_ascii=False, indent=1),
                                         encoding="utf-8")
    print(json.dumps(metrics, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()