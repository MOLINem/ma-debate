"""4b 在新池（new_pool_5600.jsonl）上的准确率基准：solo 作答；撞 cap 自动 3x 重试。

用法：
  python scripts\probe4b_newpool.py --dry-run
  python scripts\probe4b_newpool.py --split a          # 默认 A 份（3378 题）
  python scripts\probe4b_newpool.py --split all --limit 100
  python scripts\probe4b_newpool.py --summary-only     # 只看已跑结果的准确率
输出：runs\probe4b_newpool\results_<split>.jsonl（断点续跑；error 行会重试）
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.request
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.prompt import render_question           # noqa: E402
from core.probe import build_messages, parse_probe_json, normalize_answer  # noqa: E402
from core.judge import judge                       # noqa: E402

LETTERS = "ABCDEFGHIJ"


def jl(p):
    # 只按 \n 切（题干里可能有 U+2028，splitlines 会切坏）
    out = []
    for l in p.read_text(encoding="utf-8").split("\n"):
        l = l.rstrip("\r")
        if l.strip():
            out.append(json.loads(l))
    return out


def chat(endpoint, model, prompt, temperature=0.0, max_tokens=512, seed=None, timeout=120.0):
    opts = {"temperature": float(temperature), "num_predict": int(max_tokens)}
    if seed is not None:
        opts["seed"] = int(seed)
    body = {"model": model, "messages": [{"role": "user", "content": prompt}], "stream": False,
            "format": "json", "options": opts}
    req = urllib.request.Request(endpoint.rstrip("/") + "/api/chat",
                                 data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        j = json.loads(r.read().decode("utf-8"))
    return ((j.get("message") or {}).get("content") or "",
            int(j.get("prompt_eval_count", 0) or 0), int(j.get("eval_count", 0) or 0))


def judge_one(row, obj):
    """obj: parse_probe_json 的 dict 或 None -> (na, ok, reason)"""
    g = row; at = g.get("answer_type") or "numeric"; nc = len(g.get("choices") or []) or None
    if obj is None:
        return None, None, ""
    ans = obj.get("answer")
    na = normalize_answer(ans, at, nc) if ans is not None else None
    if na is None:
        return None, None, "pred_missing"
    if str(g.get("gold")).strip() in ("True", "False"):
        from core.boolean import canon_bool
        na = canon_bool(na) or na
    ok, why = judge(na, g.get("gold"), answer_type=at, n_choices=nc)
    return na, ok, why


def summarize(rows):
    print("n =", len(rows))
    by = defaultdict(lambda: [0, 0])
    for r in rows:
        key = (r.get("source"), r.get("answer_type"))
        by[key][1] += 1
        if r.get("correct") is True:
            by[key][0] += 1
    tot_ok = sum(1 for r in rows if r.get("correct") is True)
    print("overall acc = %d/%d = %.1f%%" % (tot_ok, len(rows), 100 * tot_ok / max(1, len(rows))))
    print("by type:", dict(Counter(r.get("answer_type") for r in rows)))
    print("by correct:", dict(Counter(str(r.get("correct")) for r in rows)))
    for (s, t), (ok, n) in sorted(by.items()):
        print(f"  {s:14s} {t:10s} {ok:4d}/{n:4d} = {ok/max(1,n)*100:5.1f}%")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", dest="set_path", default="data/sets/new_pool_5600.jsonl")
    ap.add_argument("--split", default="a", help="a / b / c / all")
    ap.add_argument("--model", default="qwen3-vl:4b-instruct-q4_K_M")
    ap.add_argument("--endpoint", default="http://127.0.0.1:11434")
    ap.add_argument("--out", default="")
    ap.add_argument("--cap", type=int, default=512)
    ap.add_argument("--retry-cap", type=int, default=1536)
    ap.add_argument("--temperature", type=float, default=0.0)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--summary-only", action="store_true")
    a = ap.parse_args()

    rows = jl(ROOT / a.set_path)
    if a.split != "all":
        rows = [r for r in rows if r.get("split") == a.split]
    out = ROOT / a.out if a.out else ROOT / "runs" / "probe4b_newpool" / f"results_{a.split}.jsonl"

    if a.summary_only:
        if not out.exists():
            print("no file:", out); return
        summarize(jl(out)); return
    if a.dry_run:
        print("rows", len(rows), "model", a.model, "out", out)
        r = rows[0]
        print("sample:", r["qid"], r["answer_type"], "gold", str(r["gold"])[:40])
        print(render_question(r)[:300])
        return

    out.parent.mkdir(parents=True, exist_ok=True)
    done = set()
    if out.exists():
        for d in jl(out):
            if d.get("status") != "error":
                done.add(d["qid"])
    todo = [r for r in rows if r["qid"] not in done]
    if a.limit:
        todo = todo[:a.limit]
    print("todo", len(todo), "/", len(rows))

    n = 0
    with out.open("a", encoding="utf-8") as f:
        for i, r in enumerate(todo, 1):
            at = r.get("answer_type") or "numeric"; nc = len(r.get("choices") or []) or None
            prompt = build_messages(render_question(r), cond="solo")[0]["content"]
            t0 = time.time()
            res = {"status": "ok", "raw": "", "pin": 0, "pout": 0, "err": None, "cap_used": a.cap, "retry": False}
            try:
                raw, pin, pout = chat(a.endpoint, a.model, prompt, a.temperature, a.cap)
                if pout >= a.cap:      # 撞上限 -> 3x 重试一次
                    raw2, pin2, pout2 = chat(a.endpoint, a.model, prompt, a.temperature, a.retry_cap)
                    raw, pin, pout = raw2, pin2, pout2
                    res["retry"] = True; res["cap_used"] = a.retry_cap
                res.update(raw=raw, pin=pin, pout=pout)
            except Exception as e:
                res.update(status="error", err=f"{type(e).__name__}:{e}")
            obj, perr = (parse_probe_json(res["raw"]) if res["raw"] else (None, "empty"))
            if obj is None and res["status"] == "ok":
                res["status"] = "parse_fail"
            na, ok, why = judge_one(r, obj)
            rec = {"qid": r["qid"], "source": r.get("source"), "split": r.get("split"),
                   "answer_type": at, "n_choices": nc, "gold": r.get("gold"),
                   "answer": (obj or {}).get("answer"), "norm_answer": na,
                   "correct": ok, "reason": why,
                   "raw": res["raw"], "in_tokens": res["pin"], "out_tokens": res["pout"],
                   "cap_used": res["cap_used"], "retry": res["retry"],
                   "truncated": res["pout"] >= res["cap_used"],
                   "status": res["status"], "err": res["err"] or perr,
                   "latency_ms": int((time.time() - t0) * 1000)}
            f.write(json.dumps(rec, ensure_ascii=False) + "\n"); f.flush()
            n += 1
            if i % 25 == 0:
                okcnt = sum(1 for x in jl(out) if x.get("correct") is True)
                print(f"[{i}/{len(todo)}] acc={okcnt/max(1,len(jl(out))):.3f}", flush=True)
    print("done", n, "->", out)
    summarize(jl(out))


if __name__ == "__main__":
    main()