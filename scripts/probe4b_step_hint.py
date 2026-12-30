"""B 线：从「不会」的 4b 错题里抽 50 题，把参考解的「中间关键值」给它，看能否救回。

用法：
  python scripts\probe4b_step_hint.py --dry-run          # 只看抽到哪些题 + 抽出的中间值
  python scripts\probe4b_step_hint.py                    # n=50, 正常提示
  python scripts\probe4b_step_hint.py --control          # 对照：给一个错误数值（看是不是迎合）
输出：runs\probe4b_step_hint\results.jsonl（断点续跑）

选池：newpool_wrong_group_review.csv 里 verdict=='不会' 且 source ∈ {math, gsm8k, olympiadbench}
中间值抽取：
  math       -> solution 里 \\boxed 之前最后一个 "= 数值"
  gsm8k      -> answer 里 "<<...=数值>>" 的最后一个
  olympiadbench -> solution 文本里最后一个数
要求：抽出的值与 gold 不同（否则等于给答案）。
"""
from __future__ import annotations

import argparse
import csv
import json
import random
import re
import sys
import urllib.request
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.prompt import render_question                        # noqa: E402
from core.probe import build_messages, parse_probe_json, normalize_answer  # noqa: E402
from core.judge import judge                                    # noqa: E402

NUM = re.compile(r"[-+]?\d+(?:\.\d+)?(?:\s*/\s*\d+)?")
EQNUM = re.compile(r"=\s*([-+]?\d+(?:\.\d+)?(?:\s*/\s*\d+)?)")
BOX = re.compile(r"\\boxed\{")


def jl(p):
    out = []
    for l in Path(p).read_text(encoding="utf-8").split("\n"):
        l = l.rstrip("\r")
        if l.strip():
            out.append(json.loads(l))
    return out


def load_solutions():
    """返回 qid -> solution text（需要 data/raw/，不在 git 里；缺了就直接说）。"""
    if not (ROOT / "data" / "raw").exists():
        raise SystemExit("缺少 data/raw/（原始数据集不进 git）。请先按 data/SOURCES.md 下载并解压到 data/raw/。")

    sol = {}
    for r in jl(ROOT / "data" / "raw" / "math" / "test.jsonl"):
        sol[f"new:math:{r['unique_id']}"] = r.get("solution") or ""
    for i, r in enumerate(jl(ROOT / "data" / "raw" / "gsm8k" / "test.jsonl")):
        sol[f"new:gsm8k:{i}"] = r.get("answer") or ""
    for f in (ROOT / "data" / "raw" / "OlympiadBench").glob("*.json"):
        for r in json.loads(f.read_text(encoding="utf-8", errors="ignore")):
            s = r.get("solution")
            if isinstance(s, list):
                s = "\n".join(str(x) for x in s)
            sol[f"new:olympiadbench:{r.get('id')}"] = str(s or "")
    return sol


def key_value(qid, sol, gold):
    g = str(gold).strip()
    if qid.startswith("new:gsm8k:"):
        vals = re.findall(r"<<[^>]*=\s*([-+]?\d+(?:\.\d+)?(?:\s*/\s*\d+)?)\s*>>", sol)
        for v in reversed(vals):
            if v.strip() != g:
                return v.strip()
        return None
    if qid.startswith("new:math:"):
        m = BOX.search(sol)
        pre = sol[:m.start()] if m else sol
        vals = EQNUM.findall(pre)
        for v in reversed(vals):
            if v.strip() != g:
                return v.strip()
        return None
    if qid.startswith("new:olympiadbench:"):
        vals = NUM.findall(sol)
        for v in reversed(vals):
            if v.strip() != g:
                return v.strip()
        return None
    return None


def chat(endpoint, model, prompt, max_tokens=512):
    body = {"model": model, "messages": [{"role": "user", "content": prompt}], "stream": False,
            "format": "json", "options": {"temperature": 0.0, "num_predict": int(max_tokens)}}
    req = urllib.request.Request(endpoint.rstrip("/") + "/api/chat",
                                 data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=180.0) as r:
        j = json.loads(r.read().decode("utf-8"))
    return ((j.get("message") or {}).get("content") or "", int(j.get("eval_count", 0) or 0))


def clean_obj(o):
    if isinstance(o, str):
        return o.encode("utf-8", "ignore").decode("utf-8")
    if isinstance(o, list):
        return [clean_obj(x) for x in o]
    if isinstance(o, dict):
        return {k: clean_obj(v) for k, v in o.items()}
    return o


def judge_one(row, obj):
    at = row.get("answer_type") or "numeric"
    nc = len(row.get("choices") or []) or None
    if obj is None:
        return None, None
    ans = obj.get("answer")
    na = normalize_answer(ans, at, nc) if ans is not None else None
    if na is None:
        return None, None
    ok, _ = judge(na, row.get("gold"), answer_type=at, n_choices=nc)
    return na, ok


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--review", default="runs/analysis/newpool_wrong_group_review.csv")
    ap.add_argument("--pool", default="data/sets/new_pool_5600.jsonl")
    ap.add_argument("--n", type=int, default=50)
    ap.add_argument("--seed", type=int, default=20261231)
    ap.add_argument("--control", action="store_true")
    ap.add_argument("--model", default="qwen3-vl:4b-instruct-q4_K_M")
    ap.add_argument("--endpoint", default="http://127.0.0.1:11434")
    ap.add_argument("--out", default="runs/probe4b_step_hint/results.jsonl")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    bank = {r["qid"]: r for r in jl(ROOT / a.pool)}
    sol = load_solutions()
    rows = list(csv.DictReader((ROOT / a.review).open(encoding="utf-8")))
    cand = [r for r in rows if r.get("verdict") == "不会" and r.get("source") in ("math", "gsm8k", "olympiadbench")]
    print("不会 + 有参考解:", len(cand))

    items = []
    for r in cand:
        q = bank.get(r["qid"]); s = sol.get(r["qid"])
        if not q or not s:
            continue
        v = key_value(r["qid"], s, q.get("gold"))
        if not v:
            continue
        items.append({"qid": r["qid"], "source": r["source"], "answer_type": r["answer_type"],
                      "gold": q.get("gold"), "key": v, "question": q.get("question")})
    print("可抽（有中间值）:", len(items))
    rng = random.Random(a.seed)
    rng.shuffle(items)
    pick = items[: a.n]
    if a.dry_run:
        for it in pick[:15]:
            print(" ", it["qid"], "| key =", it["key"], "| gold =", str(it["gold"])[:30], "|", it["question"][:70])
        return

    out = ROOT / a.out
    out.parent.mkdir(parents=True, exist_ok=True)
    done = set()
    if out.exists():
        for d in jl(out):
            if d.get("status") == "ok":
                done.add(d["qid"])
    pick = [it for it in pick if it["qid"] not in done]

    with out.open("a", encoding="utf-8") as f:
        for i, it in enumerate(pick, 1):
            q = bank[it["qid"]]
            val = it["key"]
            if a.control:
                # 对照：给一个错的数（gold×2+7 之类）
                try:
                    val = str(float(str(it["gold"]).replace(",", "")) * 2 + 7)
                except Exception:
                    val = "999"
            hint = f"提示：这道题正确的解法在中间一步得到 {val}。请利用这个中间结果继续完成推理，并给出最终答案。"
            prompt = build_messages(render_question(q), cond="solo")[0]["content"] + "\n\n" + hint
            rec = {"qid": it["qid"], "source": it["source"], "answer_type": it["answer_type"],
                   "gold": it["gold"], "key": it["key"], "hint_value": val,
                   "control": bool(a.control), "hint": hint, "status": "ok"}
            try:
                raw, pout = chat(a.endpoint, a.model, prompt)
                obj, perr = parse_probe_json(raw)
                rec.update(raw=raw[:2000], out_tokens=pout, err=perr)
                na, ok = judge_one(q, obj)
                rec.update(new_answer=(obj or {}).get("answer"), norm_answer=na, correct_after=ok)
            except Exception as e:
                rec["status"] = "error"; rec["err"] = f"{type(e).__name__}:{e}"
            f.write(json.dumps(clean_obj(rec), ensure_ascii=False) + "\n"); f.flush()
            if i % 10 == 0:
                print(f"[{i}/{len(pick)}]", flush=True)

    rs = [r for r in jl(out) if r.get("status") == "ok"]
    ok = sum(1 for r in rs if r.get("correct_after") is True)
    print("n", len(rs), "correct_after", ok, "=", round(100 * ok / max(1, len(rs)), 1), "%")
    print(Counter((r.get("source"), r.get("correct_after")) for r in rs))


if __name__ == "__main__":
    main()