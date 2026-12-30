"""② topk 的提示干预：把 4b 自己算出的数当提示还给它，看能否改回正确。

用法：
  python scripts\probe4b_topk_hint.py --min-score 2 --dry-run
  python scripts\probe4b_topk_hint.py --min-score 2          # 42 条高置信
  python scripts\probe4b_topk_hint.py --min-score 1          # 448 条
  python scripts\probe4b_topk_hint.py --sametype             # 同类型候选（A 份 176 条）
输出：runs\probe4b_topk_hint\results.jsonl（断点续跑）
字段：qid, group, hint, new_answer, correct_after, changed, err
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
import time
import urllib.request
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.prompt import render_question                        # noqa: E402
from core.probe import build_messages, parse_probe_json, normalize_answer  # noqa: E402
from core.judge import judge                                    # noqa: E402

LETTERS = "ABCDEFGHIJ"
NUM_RE = re.compile(r"[-+]?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?")
NUM_NORM = re.compile(r"\s+")


def jl(p):
    out = []
    for l in Path(p).read_text(encoding="utf-8").split("\n"):
        l = l.rstrip("\r")
        if l.strip():
            out.append(json.loads(l))
    return out


def nums(s):
    return {x.lower() for x in NUM_RE.findall(str(s or ""))}


def chat(endpoint, model, prompt, max_tokens=512, timeout=120.0):
    body = {"model": model, "messages": [{"role": "user", "content": prompt}], "stream": False,
            "format": "json", "options": {"temperature": 0.0, "num_predict": int(max_tokens)}}
    req = urllib.request.Request(endpoint.rstrip("/") + "/api/chat",
                                 data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        j = json.loads(r.read().decode("utf-8"))
    return ((j.get("message") or {}).get("content") or "",
            int(j.get("eval_count", 0) or 0))


def make_hint(row, bank):
    """返回 (hint_text, hint_kind) ——从 4b 自己的 reason 里抽「它算出的数」。"""
    q = bank.get(row["qid"], {})
    at = row.get("answer_type")
    gold = str(row.get("gold") or "")
    why = str(row.get("reason") or "")
    rn = nums(why)
    if at == "choice":
        ch = q.get("choices") or []
        chosen = str(row.get("answer") or "").strip().upper()[:1]
        for i, c in enumerate(ch):
            L = LETTERS[i]
            if L == chosen:
                continue
            inter = nums(c) & rn
            if inter:
                x = sorted(inter)[0]
                return f"提示：你上一次的推理里算出的数是 {x}，它就在选项 {L} 里。请检查并重新作答。", "choice_num"
        return None, None
    else:
        inter = nums(gold) & rn
        if inter:
            return f"提示：你上一次的推理里已经出现了答案数字 {sorted(inter)[0]}。请据此重新作答。", "gold_num"
        return None, None


def judge_one(row, obj):
    at = row.get("answer_type") or "numeric"
    nc = len(row.get("choices") or []) or None
    if obj is None:
        return None, None, "pred_missing"
    ans = obj.get("answer")
    na = normalize_answer(ans, at, nc) if ans is not None else None
    if na is None:
        return None, None, "pred_missing"
    ok, why = judge(na, row.get("gold"), answer_type=at, n_choices=nc)
    return na, ok, why


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cand", default="runs/analysis/topk_candidates.csv")
    ap.add_argument("--rejudged", default="runs/probe4b_newpool/results_a_rejudged.jsonl")
    ap.add_argument("--pool", default="data/sets/new_pool_5600.jsonl")
    ap.add_argument("--minscore", "--min-score", dest="minscore", type=int, default=1)
    ap.add_argument("--sametype", action="store_true")
    ap.add_argument("--sametype-csv", default="runs/analysis/type_mlp_same_type_candidates.csv")
    ap.add_argument("--model", default="qwen3-vl:4b-instruct-q4_K_M")
    ap.add_argument("--endpoint", default="http://127.0.0.1:11434")
    ap.add_argument("--out", default="runs/probe4b_topk_hint/results.jsonl")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    bank = {r["qid"]: r for r in jl(ROOT / a.pool)}
    res = {d["qid"]: d for d in jl(ROOT / a.rejudged)}
    cand = list(csv.DictReader((ROOT / a.cand).open(encoding="utf-8")))

    if a.sametype:
        st = {r["cand_qid"] for r in csv.DictReader((ROOT / a.sametype_csv).open(encoding="utf-8"))}
        cand = [r for r in cand if r["qid"] in st]
        print("sametype cands", len(cand))
    else:
        cand = [r for r in cand if int(float(r.get("score") or 0)) >= a.minscore]
        print("cands", len(cand), "minscore", a.minscore)

    todo = []
    skipped_hint = 0
    for r in cand:
        q = bank.get(r["qid"]); d = res.get(r["qid"])
        if not q or not d:
            continue
        rich = {"qid": r["qid"], "answer_type": r.get("answer_type"), "gold": r.get("gold"),
                "answer": d.get("answer"), "reason": None}
        try:
            rich["reason"] = json.loads(d.get("raw") or "{}").get("reason", "")
        except Exception:
            pass
        h, kind = make_hint(rich, bank)
        if not h:
            skipped_hint += 1; continue
        todo.append((rich, q, h, kind))
    print("todo", len(todo), "skipped(no hint)", skipped_hint)
    if a.limit:
        todo = todo[:a.limit]
    if a.dry_run:
        for rich, q, h, kind in todo[:5]:
            print("  ", rich["qid"], kind, "|", h[:80])
        return

    out = ROOT / a.out
    out.parent.mkdir(parents=True, exist_ok=True)
    done = set()
    if out.exists():
        for d in jl(out):
            if d.get("status") != "error":
                done.add(d["qid"])
    todo = [t for t in todo if t[0]["qid"] not in done]
    print("after resume todo", len(todo))

    with out.open("a", encoding="utf-8") as f:
        for i, (rich, q, hint, kind) in enumerate(todo, 1):
            prompt = build_messages(render_question(q), cond="solo")[0]["content"] + "\n\n" + hint
            rec = {"qid": rich["qid"], "answer_type": rich["answer_type"], "hint_kind": kind,
                   "hint": hint, "gold": rich["gold"], "answer_before": rich["answer"],
                   "status": "ok", "err": None}
            try:
                raw, pout = chat(a.endpoint, a.model, prompt)
                obj, perr = parse_probe_json(raw)
                rec.update(raw=raw, out_tokens=pout, err=perr)
                if obj is None:
                    rec["status"] = "parse_fail"
                na, ok, why = judge_one(q, obj)
                rec.update(new_answer=(obj or {}).get("answer"), norm_answer=na,
                           correct_after=ok, reason_after=why,
                           changed=(str(na) != str(rich["answer"])))
            except Exception as e:
                rec.update(status="error", err=f"{type(e).__name__}:{e}")
            f.write(json.dumps(rec, ensure_ascii=False) + "\n"); f.flush()
            if i % 25 == 0:
                print(f"[{i}/{len(todo)}]", flush=True)

    rows = jl(out)
    ok = sum(1 for r in rows if r.get("correct_after") is True)
    print("n", len(rows), "correct_after", ok, "=", round(ok / max(1, len(rows)) * 100, 1), "%")
    print("by kind", Counter((r.get("hint_kind"), r.get("correct_after")) for r in rows))


if __name__ == "__main__":
    main()