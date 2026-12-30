"""4b 基准：只给题目（不给云答案、不给摘要），量 4b solo 准确率。

用法：
  python scripts/baseline4b.py --model qwen3-vl:4b-instruct --endpoint http://127.0.0.1:11434
  可选：--set data/sets/arm600.json  --limit 50  --out runs/probe4b_baseline/results.jsonl
特性：断点续跑（按 qid 去重）；强制 JSON；只写自己的结果；不花钱（本地）。
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.judge import judge                      # noqa: E402
from core.probe import build_messages, parse_probe_json, normalize_answer, RETRY_SUFFIX  # noqa: E402
from core.prompt import render_question           # noqa: E402


def chat(endpoint, model, messages, timeout=120.0, max_tokens=512):
    body = {"model": model, "messages": messages, "stream": False, "format": "json",
            "options": {"temperature": 0.0, "num_predict": int(max_tokens)}}
    req = urllib.request.Request(endpoint.rstrip("/") + "/api/chat",
                                 data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        j = json.loads(r.read().decode("utf-8"))
    return (j.get("message") or {}).get("content") or "", int(j.get("prompt_eval_count", 0) or 0), int(j.get("eval_count", 0) or 0)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="qwen3-vl:4b-instruct-q4_K_M")
    ap.add_argument("--endpoint", default="http://127.0.0.1:11434")
    ap.add_argument("--set", dest="set_path", default="data/sets/arm600.json")
    ap.add_argument("--out", default="runs/probe4b_baseline/results.jsonl")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--offset", type=int, default=0)
    ap.add_argument("--timeout", type=float, default=120.0)
    ap.add_argument("--max-tokens", type=int, default=512)
    a = ap.parse_args()

    rows = {json.loads(l)["qid"]: json.loads(l)
            for l in (ROOT / "data" / "questions.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()}
    qids = json.loads((ROOT / a.set_path).read_text(encoding="utf-8"))["qids"]
    out = ROOT / a.out
    out.parent.mkdir(parents=True, exist_ok=True)
    done = set()
    if out.exists():
        for l in out.read_text(encoding="utf-8").splitlines():
            if l.strip():
                try:
                    done.add(json.loads(l)["qid"])
                except Exception:
                    pass
    qids = [q for q in qids if q not in done]
    qids = qids[a.offset: a.offset + a.limit] if a.limit else qids[a.offset:]

    n_ok = n_one = n_tot = 0
    with out.open("a", encoding="utf-8") as f:
        for i, qid in enumerate(qids):
            g = rows.get(qid)
            if g is None:
                continue
            at = g.get("answer_type") or "numeric"
            nc = len(g.get("choices") or []) or None
            qtext = render_question(g)
            msgs = build_messages(qtext, cond="solo")
            t0 = time.time()
            try:
                raw, pin, pout = chat(a.endpoint, a.model, msgs, a.timeout, a.max_tokens)
                obj, err = parse_probe_json(raw)
                attempt = 1
                if obj is None:
                    raw2, pin2, pout2 = chat(a.endpoint, a.model, list(msgs) + [{"role": "user", "content": RETRY_SUFFIX}], a.timeout, a.max_tokens)
                    obj, err = parse_probe_json(raw2)
                    raw, attempt = raw2, 2
                status = "ok" if obj is not None else "parse_fail"
            except Exception as e:
                obj, err, status, raw, attempt = None, f"{type(e).__name__}:{e}", "error", "", 1
                pin = pout = 0
            ans = obj.get("answer") if obj else None
            na = normalize_answer(ans, at, nc) if obj else None
            ok, reason = judge(na, g.get("gold"), answer_type=at, n_choices=nc) if obj else (None, err)
            rec = {"qid": qid, "probe_model": a.model, "cond": "solo", "status": status,
                   "attempt": attempt, "answer": ans, "norm_answer": na, "correct": ok,
                   "reason": reason, "raw": raw, "in_tokens": pin, "out_tokens": pout,
                   "latency_ms": int((time.time() - t0) * 1000), "conf": obj.get("confidence") if obj else None,
                   "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            f.flush()
            n_tot += 1
            n_ok += 1 if ok is True else 0
            n_one += 1 if ok is None else 0
            if n_tot % 25 == 0:
                print(f"[{n_tot}] acc={n_ok/n_tot:.3f} none={n_one/n_tot:.3f}")
    print(f"done {n_tot} -> {out}")
    if n_tot:
        print(f"4b solo acc = {n_ok}/{n_tot} = {n_ok/n_tot:.1%}  (none {n_one/n_tot:.1%})")


if __name__ == "__main__":
    main()