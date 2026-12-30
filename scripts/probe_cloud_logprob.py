"""探测 DeepSeek API 是否支持 logprobs，并用答案 token 的平均 logprob 当「内部置信」信号。

用法：
  $env:MA_KEY_DEEPSEEK = "sk-..."
  python scripts\probe_cloud_logprob.py --dry-run
  python scripts\probe_cloud_logprob.py            # 100 题子集；每題 1 次；max_tokens 64
输出：runs\probe_cloud_logprob\results.jsonl（qid, ok, mean_logprob, tokens, raw_choice_head, err）
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.prompt import render_question   # noqa: E402

BASE = "https://api.deepseek.com"


def chat_logprob(model, prompt, key, temperature=0.0, max_tokens=64, timeout=120.0):
    body = {"model": model, "messages": [{"role": "user", "content": prompt}],
            "temperature": temperature, "max_tokens": max_tokens, "stream": False,
            "thinking": {"type": "disabled"},
            "logprobs": True, "top_logprobs": 5}
    req = urllib.request.Request(BASE + "/chat/completions",
                                 data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
                                 headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        j = json.loads(r.read().decode("utf-8"))
    return j


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="deepseek-flash")
    ap.add_argument("--subset", default="runs/probe_cloud_signals/subset100.json")
    ap.add_argument("--out", default="runs/probe_cloud_logprob/results.jsonl")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--max-tokens", type=int, default=64)
    ap.add_argument("--temperature", type=float, default=0.0)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    key = os.environ.get("MA_KEY_DEEPSEEK", "").strip()
    bank = {r["qid"]: r for r in (json.loads(l) for l in (ROOT / "data" / "questions.jsonl").read_text(encoding="utf-8").splitlines() if l.strip())}
    qids = json.loads((ROOT / a.subset).read_text(encoding="utf-8"))["qids"]
    if a.dry_run:
        print("qids", len(qids), "key set", bool(key), "model", a.model)
        print("prompt:\n" + render_question(bank[qids[0]]))
        return

    out = ROOT / a.out; out.parent.mkdir(parents=True, exist_ok=True)
    done = set()
    if out.exists():
        for l in out.read_text(encoding="utf-8").splitlines():
            if l.strip():
                d = json.loads(l)
                if not d.get("err"):
                    done.add(d["qid"])
    todo = [q for q in qids if q not in done]
    if a.limit:
        todo = todo[:a.limit]
    print("todo", len(todo))
    with out.open("a", encoding="utf-8") as f:
        for i, q in enumerate(todo, 1):
            g = bank[q]; prompt = render_question(g)
            t0 = time.time()
            try:
                j = chat_logprob(a.model, prompt, key, temperature=a.temperature, max_tokens=a.max_tokens)
                ch = (j.get("choices") or [{}])[0]
                lp = ch.get("logprobs")
                mt = ch.get("message") or {}
                if lp and lp.get("content"):
                    lps = [c.get("logprob") for c in lp["content"] if c.get("logprob") is not None]
                    mean_lp = sum(lps) / len(lps) if lps else None
                    first_lp = lps[0] if lps else None
                    n_tok = len(lps)
                    err = None
                else:
                    mean_lp = first_lp = n_tok = None
                    err = "no_logprobs_field"
                content = mt.get("content") or ""
                raw_lp_head = json.dumps(lp, ensure_ascii=False)[:600] if lp else ""
                if mt.get("reasoning_content"):
                    err = (err or "") + "|has_reasoning"
            except Exception as e:
                mean_lp = first_lp = n_tok = None; content = ""; raw_lp_head = ""; err = f"{type(e).__name__}:{e}"
            f.write(json.dumps({"qid": q, "mean_logprob": mean_lp, "first_logprob": first_lp,
                                "n_tok": n_tok, "content": content[:200], "lp_head": raw_lp_head, "err": err,
                                "latency_ms": int((time.time() - t0) * 1000)}, ensure_ascii=False) + "\n")
            f.flush()
            if i % 10 == 0:
                print(f"  {i}/{len(todo)} err={err}")
    print("done ->", out)


if __name__ == "__main__":
    main()