"""从 C1 的 chains 原文重截「无答案思维要点」，生成不同字数的队列（给 4b 看）。

用法：
  python scripts\make_chainonly_queues.py                     # 默认 300/600/1000，题集 = 现在这 120 题
  python scripts\make_chainonly_queues.py --lengths 300 600 1000
输入：runs/arm600-c1-k8/{questions,rounds}.jsonl（+ chains 原文在 positions[].answer 里）
输出：runs/_queue_c1_chainonly_<N>.jsonl（每档一份；summary 不含「答案」行）
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.prompt import render_question   # noqa: E402


def jl(p):
    return [json.loads(l) for l in Path(p).read_text(encoding="utf-8").splitlines() if l.strip()]


def strip_answer_head(text: str) -> str:
    lines = [l.strip() for l in str(text or "").splitlines() if l.strip()]
    keep = [l for l in lines if not (l.startswith("答案") or l.startswith("依赖"))]
    return " ".join(keep).strip()


def cut(s: str, n: int) -> str:
    s = " ".join(s.split())
    if len(s) <= n:
        return s
    head = s[:n]
    for ch in "。；;！!？?\n":
        i = head.rfind(ch)
        if i >= n * 0.6:
            return head[: i + 1]
    return head.rstrip() + "…"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--qids-from", default="runs/_queue_c1_4bwrong_chainonly.jsonl")
    ap.add_argument("--lengths", nargs="+", type=int, default=[300, 600, 1000])
    ap.add_argument("--outdir", default="runs")
    a = ap.parse_args()

    bank = {r["qid"]: r for r in jl(ROOT / "data" / "questions.jsonl")}
    c1 = {d["qid"]: d for d in jl(ROOT / "runs" / "arm600-c1-k8" / "questions.jsonl")}
    rounds = collections.defaultdict(dict)
    for d in jl(ROOT / "runs" / "arm600-c1-k8" / "rounds.jsonl"):
        rounds[d["qid"]][d["round"]] = d
    qids = [json.loads(l)["qid"] for l in (ROOT / a.qids_from).read_text(encoding="utf-8").splitlines() if l.strip()]

    def make(n: int):
        rows = []
        for q in qids:
            g = bank.get(q)
            if not g:
                continue
            rd = rounds[q].get(max(rounds[q])) if rounds[q] else {}
            pos = (rd or {}).get("positions") or []
            labs = [p.get("stance_label") for p in pos if p.get("stance_label") is not None]
            if not labs:
                continue
            top = collections.Counter(labs).most_common(1)[0][0]
            cand = [strip_answer_head(p.get("answer")) for p in pos if p.get("stance_label") == top]
            cand = [x for x in cand if x]
            if not cand:
                continue
            reason = cut(max(cand, key=len), n)
            if len(reason) < 20:
                continue
            div = collections.Counter(labs)
            divtxt = "无分歧" if len(div) == 1 else " ".join(f"{k}:{v}" for k, v in div.most_common())
            summ = f"要点：{reason}\n分歧：{divtxt}"
            if "答案" in summ:
                # 严禁答案行：去掉含「答案：」的片段
                summ = summ.replace("答案：", "").replace("答案", "")
            rows.append({"qid": q, "arm": "c1", "answer_type": g.get("answer_type"),
                         "n_choices": len(g.get("choices") or []) or None,
                         "question_text": render_question(g),
                         "summary": summ, "summary_sha": hashlib.sha256(summ.encode()).hexdigest(),
                         "summary_chars": len(summ), "summary_ok": True, "summary_len_target": n})
        out = ROOT / a.outdir / f"_queue_c1_chainonly_{n}.jsonl"
        out.parent.mkdir(parents=True, exist_ok=True)
        with out.open("w", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
        print(f"len={n}: rows={len(rows)} -> {out}")

    for n in a.lengths:
        make(n)


if __name__ == "__main__":
    main()