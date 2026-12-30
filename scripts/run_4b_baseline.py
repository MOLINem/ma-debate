"""本地 4b 基准（solo）运行器 —— 只跑 q4b_solo（PREREG §7 旁路读数）。

定义：同一题面 + PROBE_JSON_HINT，不给云端答案、不给摘要，条件 cond="solo"。
产物与 scripts/probe4b.py 同形，可直接被 exp/analyze/probe_report.py 读
（它只用 norm_answer 重判，solo_ok 口径一致）。

用法（本地 ollama，不花 API 钱）：
  python scripts/run_4b_baseline.py --model qwen3-vl:4b-instruct-q4_K_M \
      --endpoint http://127.0.0.1:11434 --out runs/baseline4b/results.jsonl
  python scripts/run_4b_baseline.py --dry-run --limit 20          # 不联网，只查 prompt/上下文
  python scripts/run_4b_baseline.py --limit 5                     # 冒烟 5 题
  python scripts/run_4b_baseline.py --offset 100 --limit 50       # 分批

约束（4b 上下文只有 3 万 token）：
  - 显式传 num_ctx=--ctx-limit（默认 30720），不靠 ollama 默认值（常被设成 4096 静默截断）；
  - 估算 prompt 长度 + max_tokens + 余量 超过 ctx_limit 的题不猜、不截断，记 status=ctx_skip；
  - 每题独立上下文（ctx=fresh），不跨题带历史；单条 prompt 目前最长 2039 字符。

断点续跑：按 qid 去重（结果文件已有该题就跳过），可随时 Ctrl+C。
"""
from __future__ import annotations

import argparse
import collections
import json
import math
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.judge import judge                                          # noqa: E402
from core.prompt import render_question                                # noqa: E402
from core.probe import (build_messages, parse_probe_json,              # noqa: E402
                        normalize_answer, RETRY_SUFFIX)

# 4b 上下文上限 30k；留 1024 给输出 + 512 余量
DEFAULT_CTX_LIMIT = 30720
DEFAULT_MARGIN = 512


def est_tokens(s: str) -> int:
    """保守估 token：CJK 一字 1 token，其他字符 1/3 token。只为上下文守卫，不做计价。"""
    cjk = sum(1 for ch in s if "\u4e00" <= ch <= "\u9fff")
    other = len(s) - cjk
    return int(math.ceil(cjk + other / 3.0))


def _load_set(path: Path) -> list:
    obj = json.loads(path.read_text(encoding="utf-8"))
    qids = [str(q) for q in obj["qids"]]
    rows = {}
    for line in (ROOT / "data" / "questions.jsonl").read_text(encoding="utf-8").splitlines():
        if line.strip():
            r = json.loads(line)
            rows[r["qid"]] = r
    return [rows[q] for q in qids if q in rows]


def _load_done(p: Path) -> set:
    done = set()
    if p.exists():
        for line in p.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                d = json.loads(line)
                if d.get("status") in ("ok", "parse_fail", "ctx_skip"):
                    done.add(d["qid"])
            except Exception:
                pass
    return done


def _ollama_chat(endpoint: str, model: str, messages: list, timeout: float,
                 max_tokens: int, num_ctx: int, temperature: float):
    """返回 (text, usage)。usage 取 ollama 的 prompt_eval_count / eval_count。"""
    url = endpoint.rstrip("/") + "/api/chat"
    body = {"model": model, "messages": messages, "stream": False,
            "format": "json",
            "options": {"temperature": float(temperature),
                        "num_predict": int(max_tokens),
                        "num_ctx": int(num_ctx)}}
    data = json.dumps(body, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=data,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        j = json.loads(r.read().decode("utf-8"))
    usage = {"prompt_eval_count": j.get("prompt_eval_count"),
             "eval_count": j.get("eval_count"),
             "total_duration_ms": None if j.get("total_duration") is None
             else int(j["total_duration"] / 1e6)}
    return (j.get("message") or {}).get("content") or "", usage


def ask(endpoint, model, question_text, timeout, max_tokens, num_ctx, temperature):
    msgs = build_messages(question_text, cond="solo")
    raw, usage = _ollama_chat(endpoint, model, msgs, timeout, max_tokens, num_ctx, temperature)
    obj, err = parse_probe_json(raw)
    attempt = 1
    if obj is None:
        msgs2 = list(msgs) + [{"role": "user", "content": RETRY_SUFFIX}]
        raw, usage = _ollama_chat(endpoint, model, msgs2, timeout, max_tokens, num_ctx, temperature)
        obj, err = parse_probe_json(raw)
        attempt = 2
    return raw, obj, err, attempt, usage


def _summary(rows: list) -> dict:
    n = len(rows)
    by = collections.defaultdict(lambda: {"n": 0, "ok": 0})
    for r in rows:
        at = r.get("answer_type") or "unknown"
        by[at]["n"] += 1
        if r.get("ok") is True:
            by[at]["ok"] += 1
    ok_all = sum(1 for r in rows if r.get("ok") is True)
    return {
        "model": rows[0].get("probe_model") if rows else None,
        "n": n,
        "accuracy_overall": (ok_all / n) if n else None,
        "by_answer_type": {k: {"n": v["n"], "ok": v["ok"],
                               "acc": (v["ok"] / v["n"]) if v["n"] else None}
                           for k, v in sorted(by.items())},
        "status": dict(collections.Counter(r.get("status") for r in rows)),
        "judge_none": sum(1 for r in rows if r.get("ok") is None),
        "attempt_2": sum(1 for r in rows if r.get("attempt") == 2),
        "avg_prompt_eval": (sum(int(r.get("prompt_eval_count") or 0) for r in rows) / n) if n else None,
        "avg_eval": (sum(int(r.get("eval_count") or 0) for r in rows) / n) if n else None,
    }


def _model_hint(endpoint: str) -> str:
    """模型名写错时把 ollama 现有 tag 打出来，免得白跑 600 条 error。"""
    try:
        with urllib.request.urlopen(endpoint.rstrip("/") + "/api/tags", timeout=5) as r:
            j = json.loads(r.read().decode("utf-8"))
        return "available: " + ", ".join(m.get("name", "") for m in j.get("models", []))
    except Exception:
        return "available: <could not list /api/tags>"

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="qwen3-vl:4b-instruct-q4_K_M")
    ap.add_argument("--endpoint", default="http://127.0.0.1:11434")
    ap.add_argument("--out", default="runs/baseline4b/results.jsonl")
    ap.add_argument("--summary-out", default="")
    ap.add_argument("--set", dest="set_path", default="data/sets/arm600.json")
    ap.add_argument("--arm", default="baseline4b")
    ap.add_argument("--ctx-limit", type=int, default=DEFAULT_CTX_LIMIT)
    ap.add_argument("--max-tokens", type=int, default=512)
    ap.add_argument("--temperature", type=float, default=0.0)
    ap.add_argument("--timeout", type=float, default=240.0)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--offset", type=int, default=0)
    ap.add_argument("--sleep", type=float, default=0.0)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    rows = _load_set(ROOT / a.set_path)
    out = Path(a.out) if Path(a.out).is_absolute() else ROOT / a.out
    done = _load_done(out)
    todo = [r for r in rows if r["qid"] not in done]
    todo = todo[a.offset: a.offset + a.limit] if a.limit else todo[a.offset:]

    def build(row):
        at = row.get("answer_type") or "numeric"
        nc = len(row.get("choices") or []) or None
        return render_question(row), at, nc

    ests, skipped = [], []
    for r in todo:
        qtext, at, nc = build(r)
        user = build_messages(qtext, cond="solo")[0]["content"]
        e = est_tokens(user)
        ests.append(e)
        if e + a.max_tokens + DEFAULT_MARGIN > a.ctx_limit:
            skipped.append((r["qid"], e))
    es = sorted(ests) or [0]
    print("set=%s total=%d todo=%d ctx_limit=%d"
          % (a.set_path, len(rows), len(todo), a.ctx_limit))
    print("prompt tokens(est): median=%d p99=%d max=%d ctx_skip=%d"
          % (es[len(es) // 2], es[int(len(es) * .99)], es[-1], len(skipped)))
    if a.dry_run:
        for qid, e in skipped[:10]:
            print("  would_skip", qid, e)
        return

    out.parent.mkdir(parents=True, exist_ok=True)
    f = out.open("a", encoding="utf-8")
    n_new = 0
    for i, row in enumerate(todo):
        qid = row["qid"]
        qtext, at, nc = build(row)
        user = build_messages(qtext, cond="solo")[0]["content"]
        e = est_tokens(user)
        if e + a.max_tokens + DEFAULT_MARGIN > a.ctx_limit:
            rec = {"qid": qid, "arm": a.arm, "cond": "solo", "probe_model": a.model,
                   "status": "ctx_skip", "attempt": 0, "answer": None, "reason": None,
                   "confidence": None, "norm_answer": None, "ok": None,
                   "judge_reason": "ctx_over", "answer_type": at, "n_choices": nc,
                   "est_prompt_tokens": e, "prompt_eval_count": 0, "eval_count": 0,
                   "num_ctx": a.ctx_limit, "latency_ms": 0,
                   "ctx": "fresh", "raw": "", "err": "prompt exceeds ctx guard",
                   "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            f.flush()
            continue

        t0 = time.time()
        try:
            raw, obj, err, attempt, usage = ask(a.endpoint, a.model, qtext, a.timeout,
                                                a.max_tokens, a.ctx_limit, a.temperature)
            status = "ok" if obj is not None else "parse_fail"
        except Exception as ex:
            raw, obj, err, attempt, usage = "", None, "%s:%s" % (type(ex).__name__, ex), 1, {}
            status = "timeout" if "timed out" in str(ex).lower() else "error"
            if status == "error" and ("404" in str(ex) or "not found" in str(ex).lower()):
                print("  model not found ->", _model_hint(a.endpoint))
                raise SystemExit(2)

        norm = None if obj is None else normalize_answer(obj.get("answer"), at, nc)
        if norm is None:
            ok, why = None, "not_judged"
        else:
            ok, why = judge(norm, row.get("gold"), answer_type=at, n_choices=nc)
        rec = {"qid": qid, "arm": a.arm, "cond": "solo", "probe_model": a.model,
               "status": status, "attempt": attempt,
               "answer": None if obj is None else obj.get("answer"),
               "reason": None if obj is None else obj.get("reason"),
               "confidence": None if obj is None else obj.get("confidence"),
               "norm_answer": norm, "ok": ok, "judge_reason": why,
               "answer_type": at, "n_choices": nc,
               "est_prompt_tokens": e,
               "prompt_eval_count": usage.get("prompt_eval_count") or 0,
               "eval_count": usage.get("eval_count") or 0,
               "num_ctx": a.ctx_limit, "latency_ms": int((time.time() - t0) * 1000),
               "ctx": "fresh", "raw": raw, "err": err,
               "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        f.flush()
        n_new += 1
        if i % 10 == 0:
            print("[%d/%d] %s ok=%s status=%s lat=%d" % (i + 1, len(todo), qid,
                                                         ok, status, rec["latency_ms"]))
        if a.sleep:
            time.sleep(a.sleep)
    f.close()

    allrows = [json.loads(l) for l in out.read_text(encoding="utf-8").splitlines() if l.strip()]
    s = _summary(allrows)
    s["model"] = a.model
    s["new_rows"] = n_new
    s["endpoint"] = a.endpoint
    s["num_ctx"] = a.ctx_limit
    s["max_tokens"] = a.max_tokens
    s["temperature"] = a.temperature
    s["ts"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    sout = Path(a.summary_out) if a.summary_out else out.parent / "summary.json"
    sout.write_text(json.dumps(s, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(s, ensure_ascii=False, indent=1))
    print("->", out, sout)


if __name__ == "__main__":
    main()