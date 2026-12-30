"""离线重判（装好 sympy / 升了判定器之后用）—— 不花 API 钱、不重跑模型。

用法：
  python scripts/rejudge_offline.py --kind baseline --in runs/baseline4b/results.jsonl
  python scripts/rejudge_offline.py --kind arm      --in runs/arm600-c1-k8/questions.jsonl

规则：
  - 用当前 core.judge.judge 重判（gold 从 data/questions.jsonl 取，题型/选项数同源）；
  - 原文件不动，另写 <in>.rejudged.jsonl（保留 ok_old / reason_old 便于对账）；
  - 只改 ok 与 judge_reason，其它字段原样带过；
  - 末尾打印 old→new 转移表与按题型的准确率对比。

注意：sympy 缺失时 symbolic tier 会整片返回 None（2026-12-28 实测：4b 85/90、C1 49/90）。
"""
from __future__ import annotations

import argparse
import collections
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.judge import judge, JUDGE_VERSION   # noqa: E402


def load_questions() -> dict:
    out = {}
    for line in (ROOT / "data" / "questions.jsonl").read_text(encoding="utf-8").splitlines():
        if line.strip():
            d = json.loads(line)
            out[d["qid"]] = d
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--kind", required=True, choices=["baseline", "arm"])
    ap.add_argument("--in", dest="inp", required=True)
    ap.add_argument("--out", default="")
    a = ap.parse_args()

    qs = load_questions()
    inp = Path(a.inp) if Path(a.inp).is_absolute() else ROOT / a.inp
    outp = Path(a.out) if a.out else inp.with_suffix(".rejudged.jsonl")
    rows = [json.loads(l) for l in inp.read_text(encoding="utf-8").splitlines() if l.strip()]

    trans = collections.Counter()
    by = collections.defaultdict(lambda: {"n": 0, "old": 0, "new": 0, "none_new": 0})
    out = []
    for r in rows:
        q = qs.get(r["qid"], {})
        at = q.get("answer_type") or "numeric"
        nc = len(q.get("choices") or []) or None
        pred = r.get("norm_answer") if a.kind == "baseline" else r.get("final_answer")
        ok, why = judge(pred, q.get("gold"), answer_type=at, n_choices=nc)
        old = r.get("ok") if a.kind == "baseline" else r.get("correct")
        trans[(old, ok)] += 1
        b = by[at]
        b["n"] += 1
        b["old"] += 1 if old is True else 0
        b["new"] += 1 if ok is True else 0
        b["none_new"] += 1 if ok is None else 0
        nr = dict(r)
        if a.kind == "baseline":
            nr["ok_old"] = old
        else:
            nr["correct_old"] = old
            nr["correct"] = ok
            nr["reason_old"] = r.get("reason")
            nr["reason"] = why
        if a.kind == "baseline":
            nr["ok"] = ok
            nr["judge_reason"] = why
        nr["judge_version"] = JUDGE_VERSION
        out.append(nr)

    with outp.open("w", encoding="utf-8") as f:
        for nr in out:
            f.write(json.dumps(nr, ensure_ascii=False) + "\n")

    n = len(out)
    print("rows=%d judge=%s -> %s" % (n, JUDGE_VERSION, outp))
    print("transitions (old -> new):")
    for k in sorted(trans, key=lambda x: (str(x[0]), str(x[1]))):
        print("   ", k, trans[k])
    for at, b in sorted(by.items()):
        print("  %-9s n=%3d old=%.3f new=%.3f  none_new=%d"
              % (at, b["n"], b["old"] / b["n"], b["new"] / b["n"], b["none_new"]))
    print("overall old=%.4f new=%.4f" % (sum(b["old"] for b in by.values()) / n,
                                         sum(b["new"] for b in by.values()) / n))


if __name__ == "__main__":
    main()