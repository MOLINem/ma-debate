"""新池 4b 结果重判：text 放宽归一 + 去重 + 输出「全量 acc / 可判子集 acc」。

用法：
  python exp\analyze\rejudge_newpool.py --in runs\probe4b_newpool\results_a.jsonl
输出：
  runs\probe4b_newpool\results_a_rejudged.jsonl
  runs\analysis\rejudge_newpool_summary.json（并打印）

text 放宽规则（只对 answer_type=text 生效）：
  - 小写、去首尾空白、压缩空白、去标点；
  - 前导 "(A)"/"A." 这类 → 取字母；
  - yes/true/y/正确/对/是/成立 → true；no/false/n/错误/错/否/不成立 → false；
  - 归一后字符串相等 → True；不等 → False（不再判 None）。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def jl(p):
    out = []
    for l in Path(p).read_text(encoding="utf-8").split("\n"):
        l = l.rstrip("\r")
        if l.strip():
            out.append(json.loads(l))
    return out


TRUE_W = {"true", "yes", "y", "t", "正确", "对", "是", "成立", "对的", "正确的"}
FALSE_W = {"false", "no", "n", "f", "错误", "错", "否", "不成立", "错的", "不对"}


def ntext(s):
    t = str(s if s is not None else "").strip().lower()
    t = re.sub(r"\s+", " ", t)
    t = t.strip(" .。!！?？,，;；:：\"'`（）()[]【】")
    if t in TRUE_W:
        return "true"
    if t in FALSE_W:
        return "false"
    m = re.fullmatch(r"[（(]?([a-j])[)）.、]?", t)
    if m:
        return m.group(1)
    return t


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--in", dest="inp", default="runs/probe4b_newpool/results_a.jsonl")
    ap.add_argument("--out", default="runs/probe4b_newpool/results_a_rejudged.jsonl")
    ap.add_argument("--summary", default="runs/analysis/rejudge_newpool_summary.json")
    a = ap.parse_args()

    rows = jl(ROOT / a.inp)
    # 去重（保留第一次出现）
    seen = set(); uniq = []
    for r in rows:
        if r["qid"] in seen:
            continue
        seen.add(r["qid"]); uniq.append(r)
    n_dup = len(rows) - len(uniq)

    changed = 0
    for r in uniq:
        if r.get("answer_type") == "text":
            g = ntext(r.get("gold")); p = ntext(r.get("answer")) if r.get("answer") is not None else None
            old = r.get("correct")
            if p is None or p == "":
                new = False; why = "text_relaxed|pred_missing"
            elif p == g:
                new = True; why = "text_relaxed|equal"
            else:
                new = False; why = "text_relaxed|unequal"
            if new != old:
                changed += 1
            r["correct_old"] = old
            r["correct"] = new
            r["reason"] = why
            r["gold_norm"] = g
            r["pred_norm"] = p

    outp = ROOT / a.out
    with outp.open("w", encoding="utf-8") as f:
        for r in uniq:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    def acc(rs):
        ok = sum(1 for r in rs if r.get("correct") is True)
        return ok, len(rs), round(ok / max(1, len(rs)) * 100, 1)

    tot = uniq
    dec = [r for r in uniq if r.get("correct") is not None]
    out = {"in": a.inp, "rows_raw": len(rows), "rows_unique": len(uniq), "dup_removed": n_dup,
           "text_changed": changed,
           "full": {"ok": acc(tot)[0], "n": acc(tot)[1], "acc_pct": acc(tot)[2]},
           "decidable": {"ok": acc(dec)[0], "n": acc(dec)[1], "acc_pct": acc(dec)[2]},
           "by_type_full": {}, "by_type_decidable": {}, "by_source_decidable": {}}
    for t in sorted({r.get("answer_type") for r in uniq}):
        rs = [r for r in uniq if r.get("answer_type") == t]
        rd = [r for r in rs if r.get("correct") is not None]
        out["by_type_full"][t] = acc(rs); out["by_type_decidable"][t] = acc(rd) if rd else None
    for s in sorted({r.get("source") for r in uniq}):
        rd = [r for r in dec if r.get("source") == s]
        out["by_source_decidable"][s] = acc(rd)

    print(json.dumps(out, ensure_ascii=False, indent=1))
    (ROOT / a.summary).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()