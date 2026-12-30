"""35B 基准：只给题目（与 4b 基准同题面），量 35B solo 准确率。

端点默认 http://127.0.0.1:19200；自动识别接口协议：
  - OpenAI 兼容：GET /v1/models + POST /v1/chat/completions
  - Ollama：     GET /api/tags  + POST /api/chat
用法：
  python scripts\baseline35b.py                       # 全量 600（自动探测协议/模型名）
  python scripts\baseline35b.py --limit 5             # 冒烟
  python scripts\baseline35b.py --model <模型id> --api openai|ollama|auto
输出：runs/probe35b_baseline/results.jsonl（断点续跑；字段与 baseline4b 一致）
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.request
import urllib.error
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.judge import judge
from core.probe import build_messages, parse_probe_json, normalize_answer, RETRY_SUFFIX
from core.prompt import render_question


def _get(url, timeout=10.0):
    req = urllib.request.Request(url, method="GET")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.status, json.loads(r.read().decode("utf-8") or "{}")


def _post(url, body, timeout=300.0):
    req = urllib.request.Request(url, data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
                                 headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def detect(endpoint: str, api: str, model: str):
    """返回 (api, model)。"""
    ep = endpoint.rstrip("/")
    if api in ("auto", "openai"):
        try:
            st, j = _get(ep + "/v1/models")
            ids = [m.get("id") for m in (j.get("data") or []) if m.get("id")]
            if st == 200 and ids:
                if not model:
                    pick = [i for i in ids if "35" in i.lower() or "a3b" in i.lower()]
                    model = pick[0] if pick else ids[0]
                return "openai", model
        except Exception:
            if api == "openai":
                raise
    if api in ("auto", "ollama"):
        try:
            st, j = _get(ep + "/api/tags")
            names = [m.get("name") for m in (j.get("models") or []) if m.get("name")]
            if st == 200 and names:
                if not model:
                    pick = [i for i in names if "35" in i.lower() or "a3b" in i.lower()]
                    model = pick[0] if pick else names[0]
                return "ollama", model
        except Exception:
            if api == "ollama":
                raise
    raise SystemExit(f"无法识别端点协议: {endpoint}（试过 /v1/models 与 /api/tags）")


def chat(api, endpoint, model, messages, timeout, max_tokens):
    ep = endpoint.rstrip("/")
    if api == "openai":
        body = {"model": model, "messages": messages, "temperature": 0.0,
                "max_tokens": int(max_tokens), "response_format": {"type": "json_object"}}
        try:
            j = _post(ep + "/v1/chat/completions", body, timeout)
        except urllib.error.HTTPError:
            body.pop("response_format", None)
            j = _post(ep + "/v1/chat/completions", body, timeout)
        txt = ((j.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
        u = j.get("usage") or {}
        return txt, int(u.get("prompt_tokens", 0) or 0), int(u.get("completion_tokens", 0) or 0)
    body = {"model": model, "messages": messages, "stream": False, "format": "json",
            "options": {"temperature": 0.0, "num_predict": int(max_tokens)}}
    j = _post(ep + "/api/chat", body, timeout)
    return ((j.get("message") or {}).get("content") or "",
            int(j.get("prompt_eval_count", 0) or 0), int(j.get("eval_count", 0) or 0))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--endpoint", default="http://127.0.0.1:19200")
    ap.add_argument("--api", default="auto", choices=["auto", "openai", "ollama"])
    ap.add_argument("--model", default="")
    ap.add_argument("--set", dest="set_path", default="data/sets/arm600.json")
    ap.add_argument("--out", default="runs/probe35b_baseline/results.jsonl")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--offset", type=int, default=0)
    ap.add_argument("--timeout", type=float, default=300.0)
    ap.add_argument("--max-tokens", type=int, default=256)
    ap.add_argument("--workers", type=int, default=1, help="并发请求数（vLLM 支持并发，单请求 ~35 tok/s）")
    a = ap.parse_args()

    api, model = detect(a.endpoint, a.api, a.model)
    print(f"[35b] api={api} model={model} endpoint={a.endpoint}")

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

    def run_one(qid):
        g = rows.get(qid)
        if g is None:
            return None
        at = g.get("answer_type") or "numeric"
        nc = len(g.get("choices") or []) or None
        msgs = build_messages(render_question(g), cond="solo")
        t0 = time.time()
        try:
            raw, pin, pout = chat(api, a.endpoint, model, msgs, a.timeout, a.max_tokens)
            obj, err = parse_probe_json(raw)
            attempt = 1
            if obj is None:
                raw, pin, pout = chat(api, a.endpoint, model,
                                      list(msgs) + [{"role": "user", "content": RETRY_SUFFIX}],
                                      a.timeout, a.max_tokens)
                obj, err = parse_probe_json(raw)
                attempt = 2
            status = "ok" if obj is not None else "parse_fail"
        except Exception as e:
            obj, err, status, raw, attempt = None, f"{type(e).__name__}:{e}", "error", "", 1
            pin = pout = 0
        ans = obj.get("answer") if obj else None
        na = normalize_answer(ans, at, nc) if obj else None
        ok, reason = judge(na, g.get("gold"), answer_type=at, n_choices=nc) if obj else (None, err)
        return {"qid": qid, "probe_model": model, "api": api, "cond": "solo", "status": status,
                "attempt": attempt, "answer": ans, "norm_answer": na, "correct": ok,
                "reason": reason, "raw": raw, "in_tokens": pin, "out_tokens": pout,
                "latency_ms": int((time.time() - t0) * 1000),
                "conf": obj.get("confidence") if obj else None,
                "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}

    from concurrent.futures import ThreadPoolExecutor
    workers = max(1, int(a.workers))
    ex = ThreadPoolExecutor(max_workers=workers) if workers > 1 else None
    it = (ex.map(run_one, qids) if ex is not None else (run_one(q) for q in qids))
    with out.open("a", encoding="utf-8") as f:
      for rec in it:
          if rec is None:
              continue
          f.write(json.dumps(rec, ensure_ascii=False) + "\n")
          f.flush()
          n_tot += 1
          n_ok += 1 if rec.get("correct") is True else 0
          n_one += 1 if rec.get("correct") is None else 0
          if n_tot % 25 == 0:
              print(f"[{n_tot}] acc={n_ok/n_tot:.3f} none={n_one/n_tot:.3f}")
    if ex is not None:
        ex.shutdown(wait=True)
    print(f"done {n_tot} -> {out}")
    if n_tot:
        print(f"35b solo acc = {n_ok}/{n_tot} = {n_ok/n_tot:.1%}  (none {n_one/n_tot:.1%})")


if __name__ == "__main__":
    main()