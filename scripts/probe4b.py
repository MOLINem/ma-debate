"""旁路探针 worker（4b / 35b / 异质云AI共用；用户实跑）。

用法（例子）：
  python scripts/probe4b.py --queue runs/_probe4b_queue.jsonl \
      --out runs/probe4b/results.jsonl --model qwen3-vl:4b-instruct \
      --endpoint http://127.0.0.1:11434
  python scripts/probe4b.py --queue runs/_tier2_queue.jsonl --out runs/probe4b/results.jsonl \
      --model qwen3-35b-a3b --endpoint http://<wsl>:11434
  python scripts/probe4b.py --queue ... --model tianxi --endpoint ... --out runs/probe_tianxi/results.jsonl

特性：强制 JSON（format=json）+ 1 次重试；每行 append+flush；按 (qid, arm, cond, probe_model)
去重（--resume 默认开）；--offset/--limit 分批；--cond solo|after|both。
只读队列、只写自己的结果文件，不碰主实验产物。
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

from core.probe import (build_messages, parse_probe_json, normalize_answer,  # noqa: E402
                        RETRY_SUFFIX)


def _ollama_chat(endpoint: str, model: str, messages: list, timeout: float = 120.0,
                 max_tokens: int = 512, use_format_json: bool = True) -> str:
    url = endpoint.rstrip("/") + "/api/chat"
    body = {"model": model, "messages": messages, "stream": False,
            "options": {"temperature": 0.0, "num_predict": int(max_tokens)}}
    if use_format_json:
        body["format"] = "json"
    data = json.dumps(body, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=data,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        j = json.loads(r.read().decode("utf-8"))
    return (j.get("message") or {}).get("content") or ""


def _load_queue(p: Path):
    out = []
    if not p.exists():
        raise SystemExit(f"queue not found: {p}")
    for line in p.read_text(encoding="utf-8").splitlines():
        if line.strip():
            out.append(json.loads(line))
    return out


def _load_done(p: Path) -> set:
    done = set()
    if p.exists():
        for line in p.read_text(encoding="utf-8").splitlines():
            if line.strip():
                try:
                    d = json.loads(line)
                    done.add((d.get("qid"), d.get("arm"), d.get("cond"), d.get("probe_model")))
                except Exception:
                    pass
    return done


def ask(endpoint, model, question_text, cond, summary_text, timeout, max_tokens):
    msgs = build_messages(question_text, cond=cond, summary_text=summary_text)
    raw = _ollama_chat(endpoint, model, msgs, timeout, max_tokens)
    obj, err = parse_probe_json(raw)
    attempt = 1
    if obj is None:
        msgs2 = list(msgs) + [{"role": "user", "content": RETRY_SUFFIX}]
        raw = _ollama_chat(endpoint, model, msgs2, timeout, max_tokens)
        obj, err = parse_probe_json(raw)
        attempt = 2
    return raw, obj, err, attempt


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--queue", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--model", required=True)
    ap.add_argument("--endpoint", default="http://127.0.0.1:11434")
    ap.add_argument("--cond", default="both", choices=["solo", "after", "both"])
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--offset", type=int, default=0)
    ap.add_argument("--timeout", type=float, default=120.0)
    ap.add_argument("--max-tokens", type=int, default=512)
    ap.add_argument("--sleep", type=float, default=0.0)
    a = ap.parse_args()

    q = _load_queue(Path(a.queue))
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    done = _load_done(out)
    q = q[a.offset: a.offset + a.limit] if a.limit else q[a.offset:]
    conds = ["solo", "after"] if a.cond == "both" else [a.cond]

    n_new = 0
    with out.open("a", encoding="utf-8") as f:
        for item in q:
            qid = item["qid"]
            arm = item.get("arm", "")
            for cond in conds:
                key = (qid, arm, cond, a.model)
                if key in done:
                    continue
                if cond == "after" and not item.get("summary"):
                    continue
                t0 = time.time()
                try:
                    raw, obj, err, attempt = ask(a.endpoint, a.model, item["question_text"],
                                                 cond, item.get("summary"),
                                                 a.timeout, a.max_tokens)
                    status = "ok" if obj is not None else "parse_fail"
                except Exception as e:
                    raw, obj, err, attempt = "", None, f"{type(e).__name__}:{e}", 1
                    status = "timeout" if "timeout" in str(e).lower() else "error"
                rec = {"qid": qid, "arm": arm, "cond": cond, "probe_model": a.model,
                       "summary_sha": item.get("summary_sha"),
                       "status": status, "attempt": attempt,
                       "answer": None if obj is None else obj.get("answer"),
                       "reason": None if obj is None else obj.get("reason"),
                       "confidence": None if obj is None else obj.get("confidence"),
                       "norm_answer": None if obj is None else normalize_answer(
                           obj.get("answer"), item.get("answer_type"), item.get("n_choices")),
                       "ctx": "fresh", "raw": raw, "err": err, "latency_ms": int((time.time() - t0) * 1000),
                       "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                f.flush()
                n_new += 1
                if a.sleep:
                    time.sleep(a.sleep)
    print("new rows:", n_new, "->", out)


if __name__ == "__main__":
    main()