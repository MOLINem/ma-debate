"""生成门控特征表：题面文本 + 占位符补齐到统一长度（N=1024 字符）+ 难度四级标签。

label（难度四级）：
  难   = C1 与 C2 都错 且 4b 也错         (128)
  异常 = C1 与 C2 都错 且 4b 对           (26)
  中间 = 4b 错 但 C1 或 C2 至少一个对     (236)
  简单 = 4b 对 且 非「云都错」            (210)

用法：
  python scripts\make_gate_features.py
输出：runs/gate_features/gate_features.jsonl  label_map.json  stats.json
"""
from __future__ import annotations

import argparse
import json
import statistics as st
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.prompt import render_question   # noqa: E402

N = 1024
PAD = "<pad>"


def jl(p):
    return [json.loads(l) for l in Path(p).read_text(encoding="utf-8").splitlines() if l.strip()]


def pad_to(text: str, n: int = N, pad: str = PAD):
    """截断/补齐到恰好 n 个字符；返回 (padded, truncated)。"""
    if len(text) > n:
        return text[:n], True
    out = text
    while len(out) < n:
        out += pad
    return out[:n], False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", default="runs/gate_features")
    a = ap.parse_args()
    bank = {r["qid"]: r for r in jl(ROOT / "data" / "questions.jsonl")}
    qids = json.loads((ROOT / "data" / "sets" / "arm600.json").read_text(encoding="utf-8"))["qids"]
    c1 = {d["qid"]: d for d in jl(ROOT / "runs" / "arm600-c1-k8" / "questions.jsonl")}
    c2 = {d["qid"]: d for d in jl(ROOT / "runs" / "arm600-c2-k8" / "questions.jsonl")}
    b4 = {d["qid"]: d for d in jl(ROOT / "runs" / "probe4b_baseline" / "results.jsonl")}

    rows = []
    ntr = 0
    lens = []
    for q in qids:
        g = bank[q]
        text = render_question(g)
        lens.append(len(text))
        padded, tr = pad_to(text)
        ntr += 1 if tr else 0
        w1 = c1[q].get("correct") is not True
        w2 = c2[q].get("correct") is not True
        b4ok = b4[q].get("correct") is True
        if w1 and w2 and b4ok:
            lab = "异常"
        elif w1 and w2:
            lab = "难"
        elif b4ok:
            lab = "简单"
        else:
            lab = "中间"
        rows.append({"qid": q, "padded_text": padded, "truncated": tr, "label": lab,
                     "answer_type": g.get("answer_type"), "source": g.get("source"),
                     "raw_len": len(text)})
    out = ROOT / a.out_dir
    out.mkdir(parents=True, exist_ok=True)
    (out / "gate_features.jsonl").write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
    (out / "label_map.json").write_text(json.dumps({
        "label_definition": {
            "难": "C1 与 C2 都错 且 4b 也错",
            "异常": "C1 与 C2 都错 且 4b 对",
            "中间": "4b 错 但 C1 或 C2 至少一个对",
            "简单": "4b 对 且 非「云都错」"},
        "label_counts": {k: sum(1 for r in rows if r["label"] == k) for k in ("难", "异常", "中间", "简单")},
        "N": N, "pad_token": PAD, "field": "padded_text（render_question 题面）"}, ensure_ascii=False, indent=1), encoding="utf-8")
    (out / "stats.json").write_text(json.dumps({
        "n": len(rows), "N": N, "pad_token": PAD, "truncated": ntr,
        "raw_len": {"min": min(lens), "median": int(st.median(lens)), "p90": sorted(lens)[int(len(lens) * .9)],
                    "p95": sorted(lens)[int(len(lens) * .95)], "max": max(lens)},
        "label_counts": {k: sum(1 for r in rows if r["label"] == k) for k in ("难", "异常", "中间", "简单")}},
        ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({"n": len(rows), "truncated": ntr,
                      "counts": {k: sum(1 for r in rows if r["label"] == k) for k in ("难", "异常", "中间", "简单")}},
                     ensure_ascii=False))


if __name__ == "__main__":
    main()