"""4b 的「top-k 检验」：对答错的数值题，高温多采样 k 次，看有没有任何一次答对。

用法：
  python scripts\probe4b_topk_sampling.py --dry-run
  python scripts\probe4b_topk_sampling.py                   # 默认：A 份错题里的 numeric/symbolic，k=8, T=0.9
  python scripts\probe4b_topk_sampling.py --which flagged    # 只看近失 flag 的
  python scripts\probe4b_topk_sampling.py --k 4 --temp 0.7
输出：runs\probe4b_topk_sampling\results.jsonl（断点续跑；qid 级）

每个 qid 记：samples（k 条：answer/norm_answer/correct/tokens）、n_correct、any_correct、majority_answer、temp、k
判读：
  any_correct 显著 > 0（且数值题猜中率极低）→ 答案在采样分布内 → ②（top-k 内但没选到）
  any_correct ≈ 0 → 不在分布内 → ①/③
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

from core.prompt import render_question                        # noqa: E402
from core.probe import build_messages, parse_probe_json, normalize_answer  # noqa: E402
from core.judge import judge                                    # noqa: E402


def _clean(s):
    """去掉孤立 surrogate（raw 截断在 emoji 中间会产生 \udb44 之类，写盘会崩）。"""
    if not isinstance(s, str):
        return s
    return s.encode("utf-8", "ignore").decode("utf-8")


def clean_obj(o):
    if isinstance(o, str):
        return o.encode("utf-8", "ignore").decode("utf-8")
    if isinstance(o, list):
        return [clean_obj(x) for x in o]
    if isinstance(o, dict):
        return {k: clean_obj(v) for k, v in o.items()}
    return o


def jl(p):
    out = []
    for l in Path(p).read_text(encoding="utf-8").split("\n"):
        l = l.rstrip("\r")
        if l.strip():
            out.append(json.loads(l))
    return out


def chat(endpoint, model, prompt, temperature, max_tokens, seed=None):
    opts = {"temperature": float(temperature), "num_predict": int(max_tokens)}
    if seed is not None:
        opts["seed"] = int(seed)
    body = {"model": model, "messages": [{"role": "user", "content": prompt}], "stream": False,
            "format": "json", "options": opts}
    req = urllib.request.Request(endpoint.rstrip("/") + "/api/chat",
                                 data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=180.0) as r:
        j = json.loads(r.read().decode("utf-8"))
    return ((j.get("message") or {}).get("content") or "", int(j.get("eval_count", 0) or 0))


def judge_one(q, obj):
    at = q.get("answer_type") or "numeric"
    nc = len(q.get("choices") or []) or None
    if obj is None:
        return None, None
    ans = obj.get("answer")
    na = normalize_answer(ans, at, nc) if ans is not None else None
    if na is None:
        return None, None
    ok, _ = judge(na, q.get("gold"), answer_type=at, n_choices=nc)
    return na, ok


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rejudged", default="runs/probe4b_newpool/results_a_rejudged.jsonl")
    ap.add_argument("--pool", default="data/sets/new_pool_5600.jsonl")
    ap.add_argument("--which", default="numeric", choices=["numeric", "flagged", "allwrong"])
    ap.add_argument("--cand", default="runs/analysis/topk_candidates.csv")
    ap.add_argument("--k", type=int, default=8)
    ap.add_argument("--temp", type=float, default=0.9)
    ap.add_argument("--max-tokens", type=int, default=512)
    ap.add_argument("--model", default="qwen3-vl:4b-instruct-q4_K_M")
    ap.add_argument("--endpoint", default="http://127.0.0.1:11434")
    ap.add_argument("--out", default="runs/probe4b_topk_sampling/results.jsonl")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    bank = {r["qid"]: r for r in jl(ROOT / a.pool)}
    res = jl(ROOT / a.rejudged)
    wrong = [r for r in res if r.get("correct") is not True and r["qid"] in bank]
    if a.which == "numeric":
        sel = [r for r in wrong if r.get("answer_type") in ("numeric", "symbolic")]
    elif a.which == "flagged":
        import csv
        f = {x["qid"] for x in csv.DictReader((ROOT / a.cand).open(encoding="utf-8"))
             if int(float(x.get("score") or 0)) >= 1}
        sel = [r for r in wrong if r["qid"] in f]
    else:
        sel = wrong
    print("selected", len(sel), "which", a.which)
    if a.limit:
        sel = sel[: a.limit]
    if a.dry_run:
        for r in sel[:5]:
            print(" ", r["qid"], r["answer_type"], "gold", str(r["gold"])[:30])
        return

    out = ROOT / a.out
    out.parent.mkdir(parents=True, exist_ok=True)
    done = set()
    if out.exists():
        for d in jl(out):
            if d.get("status") == "ok":
                done.add(d["qid"])
    sel = [r for r in sel if r["qid"] not in done]
    print("todo", len(sel))

    with out.open("a", encoding="utf-8") as f:
        for i, r in enumerate(sel, 1):
            q = bank[r["qid"]]
            prompt = build_messages(render_question(q), cond="solo")[0]["content"]
            rec = {"qid": r["qid"], "source": q.get("source"), "answer_type": q.get("answer_type"),
                   "gold": q.get("gold"), "temp": a.temp, "k": a.k, "samples": [], "status": "ok"}
            try:
                for t in range(a.k):
                    raw, ot = chat(a.endpoint, a.model, prompt, a.temp, a.max_tokens, seed=1000 + t)
                    obj, perr = parse_probe_json(raw)
                    na, ok = judge_one(q, obj)
                    rec["samples"].append({"answer": (obj or {}).get("answer"), "na": na,
                                           "correct": ok, "out_tokens": ot, "raw": _clean(raw)[:2000]})
            except Exception as e:
                rec["status"] = "error"; rec["err"] = f"{type(e).__name__}:{e}"
            cs = [s for s in rec["samples"] if s["correct"] is True]
            rec["n_correct"] = len(cs)
            rec["any_correct"] = len(cs) > 0
            f.write(json.dumps(clean_obj(rec), ensure_ascii=False) + "\n"); f.flush()
            if i % 10 == 0:
                print(f"[{i}/{len(sel)}]", flush=True)

    rows = [r for r in jl(out) if r.get("status") == "ok"]
    print("n", len(rows), "any_correct", sum(1 for r in rows if r.get("any_correct")),
          "=", round(100 * sum(1 for r in rows if r.get("any_correct")) / max(1, len(rows)), 1), "%")
    print("n_correct dist", Counter(r.get("n_correct") for r in rows).most_common())


if __name__ == "__main__":
    main()