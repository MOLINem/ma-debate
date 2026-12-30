"""4b 复检：对「4b 对 但 云/异质云AI错」的 57 题，solo 条件各跑 3 轮（看是不是蒙对）。

用法：
  python scripts\recheck4b.py --dry-run
  python scripts\recheck4b.py                       # 默认 57 题 x 3 轮，temp 0.7，seed=round
  python scripts\recheck4b.py --rounds 3 --temp 0.7 --model qwen3-vl:4b-instruct-q4_K_M
输出：runs\probe4b_recheck\results.jsonl（断点续跑：按 (qid, round) 去重）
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

from core.judge import judge                                   # noqa: E402
from core.probe import build_messages, parse_probe_json, normalize_answer, RETRY_SUFFIX  # noqa: E402
from core.prompt import render_question                        # noqa: E402


def chat(endpoint, model, messages, timeout=120.0, max_tokens=512, temperature=0.7, seed=None):
    opts = {"temperature": float(temperature), "num_predict": int(max_tokens)}
    if seed is not None:
        opts["seed"] = int(seed)
    body = {"model": model, "messages": messages, "stream": False, "format": "json", "options": opts}
    req = urllib.request.Request(endpoint.rstrip("/") + "/api/chat",
                                 data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        j = json.loads(r.read().decode("utf-8"))
    return ((j.get("message") or {}).get("content") or "",
            int(j.get("prompt_eval_count", 0) or 0), int(j.get("eval_count", 0) or 0))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--qids-file", default="runs/analysis/4b_right_others_wrong_qids.txt")
    ap.add_argument("--model", default="qwen3-vl:4b-instruct-q4_K_M")
    ap.add_argument("--endpoint", default="http://127.0.0.1:11434")
    ap.add_argument("--rounds", type=int, default=3)
    ap.add_argument("--temp", type=float, default=0.7)
    ap.add_argument("--out", default="runs/probe4b_recheck/results.jsonl")
    ap.add_argument("--timeout", type=float, default=120.0)
    ap.add_argument("--max-tokens", type=int, default=512)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    bank = {json.loads(l)["qid"]: json.loads(l)
            for l in (ROOT / "data" / "questions.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()}
    qids = [q.strip() for q in (ROOT / a.qids_file).read_text(encoding="utf-8").splitlines() if q.strip()]
    jobs = [(q, r) for q in qids for r in range(1, a.rounds + 1)]
    if a.dry_run:
        print(f"qids={len(qids)} rounds={a.rounds} jobs={len(jobs)}")
        print("first:", jobs[:3], "last:", jobs[-1])
        return

    out = ROOT / a.out
    out.parent.mkdir(parents=True, exist_ok=True)
    done = set()
    if out.exists():
        for l in out.read_text(encoding="utf-8").splitlines():
            if l.strip():
                try:
                    d = json.loads(l)
                    if d.get("status") != "error":          # error 行不算完成，重跑会重试
                        done.add((d["qid"], int(d.get("round", 1))))
                except Exception:
                    pass
    todo = [j for j in jobs if j not in done]
    print(f"todo {len(todo)} / {len(jobs)} (done {len(done)})")

    n_ok = 0; n_none = 0; n = 0
    with out.open("a", encoding="utf-8") as f:
        for i, (qid, rnd) in enumerate(todo, 1):
            g = bank.get(qid)
            if g is None:
                continue
            at = g.get("answer_type") or "numeric"
            nc = len(g.get("choices") or []) or None
            msgs = build_messages(render_question(g), cond="solo")
            t0 = time.time()
            try:
                raw, pin, pout = chat(a.endpoint, a.model, msgs, a.timeout, a.max_tokens, a.temp, seed=1000 + rnd)
                obj, err = parse_probe_json(raw)
                attempt = 1
                if obj is None:
                    raw2, pin2, pout2 = chat(a.endpoint, a.model, list(msgs) + [{"role": "user", "content": RETRY_SUFFIX}],
                                             a.timeout, a.max_tokens, a.temp, seed=2000 + rnd)
                    obj, err = parse_probe_json(raw2)
                    raw, attempt = raw2, 2
                status = "ok" if obj is not None else "parse_fail"
            except Exception as e:
                obj, err, status, raw, attempt = None, f"{type(e).__name__}:{e}", "error", "", 1
                pin = pout = 0
            ans = obj.get("answer") if obj else None
            na = normalize_answer(ans, at, nc) if obj else None
            ok, reason = judge(na, g.get("gold"), answer_type=at, n_choices=nc) if obj else (None, err)
            rec = {"qid": qid, "round": rnd, "probe_model": a.model, "cond": "solo",
                   "temp": a.temp, "seed": 1000 + rnd, "status": status, "attempt": attempt,
                   "answer": ans, "norm_answer": na, "correct": ok, "reason": reason,
                   "raw": raw, "in_tokens": pin, "out_tokens": pout,
                   "latency_ms": int((time.time() - t0) * 1000),
                   "conf": obj.get("confidence") if obj else None,
                   "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            f.flush()
            n += 1; n_ok += 1 if ok is True else 0; n_none += 1 if ok is None else 0
            if n % 20 == 0:
                print(f"[{i}/{len(todo)}] acc={n_ok/n:.3f} none={n_none/n:.3f}")
    print(f"done {n} -> {out}")
    if n:
        print(f"recheck acc = {n_ok}/{n} = {n_ok/n:.1%} (none {n_none/n:.1%})")


if __name__ == "__main__":
    main()