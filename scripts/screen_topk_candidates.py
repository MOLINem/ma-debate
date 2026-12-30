"""近失筛查：从 4b 的 reason 文本里找「算对了但没选对」的候选（② topk 的自动扩样）。

用法：
  python scripts\screen_topk_candidates.py
输出：
  runs\analysis\topk_candidates.csv     全部 1874 错题 + 4 个 flag + score
  runs\analysis\topk_candidates_top.json 打分最高的 200 条
flags（对 choice / numeric 分开算）:
  num_in_options       : reason 里的数字命中某个选项的数字（但最终答案不是那个选项）
  num_equals_gold      : reason 里出现 gold 的数字（答案其实算对，但最终写的不是它）
  says_other_choice    : reason 里出现 "选G"/"选项G"/"故选 X" 且 X != 最终答案
  says_option_missing  : reason 出现 "选项无"/"题目有误"/"题目可能" 之类
"""
from __future__ import annotations

import csv
import json
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LETTERS = "ABCDEFGHIJ"

NUM_RE = re.compile(r"[-+]?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?")
SAY_CHOICE = re.compile(r"(?:选项|故选|应选|选)\s*[（(]?\s*([A-J])(?![A-Za-z])")
SAY_MISSING = re.compile(r"选项(无|没有|缺|中无)|题目(有误|可能|出错)|可能题目|题干有误|未见|不符合选项")


def jl(p):
    out = []
    for l in Path(p).read_text(encoding="utf-8").split("\n"):
        l = l.rstrip("\r")
        if l.strip():
            out.append(json.loads(l))
    return out


def nums(s):
    return set(NUM_RE.findall(str(s or "")))


def main():
    rows = jl(ROOT / "runs/probe4b_newpool/results_a_rejudged.jsonl")
    bank = {r["qid"]: r for r in jl(ROOT / "data/sets/new_pool_5600.jsonl")}
    lab = {}
    lp = ROOT / "runs/analysis/newpool_wrong_group_review.csv"
    if lp.exists():
        for r in csv.DictReader(lp.open(encoding="utf-8")):
            lab[r["qid"]] = r.get("verdict", "")

    out = []
    for r in rows:
        if r.get("correct") is True or r["qid"] not in bank:
            continue
        b = bank[r["qid"]]
        raw = r.get("raw") or ""
        try:
            o = json.loads(raw); why = str(o.get("reason") or "")
        except Exception:
            why = ""
        at = r.get("answer_type"); gold = str(r.get("gold") or ""); ans = str(r.get("answer") or "")
        rn = nums(why)
        f = {"num_in_options": 0, "num_equals_gold": 0, "says_other_choice": 0, "says_option_missing": 0}
        if at == "choice":
            ch = b.get("choices") or []
            for i, c in enumerate(ch):
                L = LETTERS[i]
                if L == str(ans).strip().upper()[:1]:
                    continue
                if nums(c) & rn:
                    f["num_in_options"] = 1; break
        else:
            if nums(gold) & rn:
                f["num_equals_gold"] = 1
        m = SAY_CHOICE.findall(why)
        if m and any(x != str(ans).strip().upper()[:1] for x in m):
            f["says_other_choice"] = 1
        if SAY_MISSING.search(why):
            f["says_option_missing"] = 1
        score = sum(f.values())
        out.append({"qid": r["qid"], "source": r.get("source"), "answer_type": at,
                    "gold": gold, "answer": ans, "verdict_human": lab.get(r["qid"], ""),
                    "score": score, **f, "reason": why[:400]})

    out.sort(key=lambda x: -x["score"])
    cp = ROOT / "runs/analysis/topk_candidates.csv"
    with cp.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(out[0].keys())); w.writeheader(); w.writerows(out)
    top = [o for o in out if o["score"] >= 1][:200]
    (ROOT / "runs/analysis/topk_candidates_top.json").write_text(
        json.dumps(top, ensure_ascii=False, indent=1), encoding="utf-8")
    print("rows", len(out), "score>=1", sum(1 for o in out if o["score"] >= 1),
          "score>=2", sum(1 for o in out if o["score"] >= 2))
    print("flag counts", {k: sum(o[k] for o in out) for k in ("num_in_options", "num_equals_gold", "says_other_choice", "says_option_missing")})
    if lab:
        tp = [o for o in out if o["verdict_human"] == "topk"]
        print("human topk:", len(tp), "| of them flagged:", sum(1 for o in tp if o["score"] >= 1))
        print("precision@flag:", round(sum(1 for o in out if o["score"] >= 1 and o["verdict_human"] == "topk") / max(1, sum(1 for o in out if o["score"] >= 1)), 3))


if __name__ == "__main__":
    main()