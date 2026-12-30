"""单题单模型 solo 复检（无讨论）：看云模型对「4b 稳定对且 C1/C2 都错」的 15 题是不是厂商原因。

用法：
  set $env:MA_KEY_DEEPSEEK=...
  python scripts\solo_recheck.py --dry-run
  python scripts\solo_recheck.py --n 5 --model deepseek-flash        # 默认 15 题 x 5 次
  python scripts\solo_recheck.py --n 5 --model ollama:qwen3-vl:4b-instruct-q4_K_M
输出：runs\solo_recheck\results.jsonl（断点续跑：按 (qid, k, model) 去重）

每次调用：单条 user message（只有题面，无 persona、无其他成员、无历史、无讨论）。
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
sys.path.insert(0, str(ROOT / "exp" / "run"))

from core.prompt import render_question        # noqa: E402
from core.judge import judge                     # noqa: E402
from run_arm import _extract                     # noqa: E402


def call_deepseek(model, prompt, temperature, max_tokens, timeout):
    from core.deepseek import DeepSeekClient
    cli = DeepSeekClient(model=model, timeout=timeout)
    txt, us, cost = cli.chat([{"role": "user", "content": prompt}], temperature=temperature, max_tokens=max_tokens)
    return txt, us.prompt_tokens, us.completion_tokens, cost


def call_ollama(endpoint, name, prompt, temperature, max_tokens, timeout):
    body = {"model": name, "messages": [{"role": "user", "content": prompt}], "stream": False,
            "options": {"temperature": float(temperature), "num_predict": int(max_tokens)}}
    req = urllib.request.Request(endpoint.rstrip("/") + "/api/chat",
                                 data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        j = json.loads(r.read().decode("utf-8"))
    return ((j.get("message") or {}).get("content") or "",
            int(j.get("prompt_eval_count", 0) or 0), int(j.get("eval_count", 0) or 0), 0.0)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--qids-file", default="runs/analysis/ambiguous15_qids.txt")
    ap.add_argument("--n", type=int, default=5, help="每道题重复次数（互相独立）")
    ap.add_argument("--model", default="deepseek-flash", help="deepseek-flash 或 ollama:<name>")
    ap.add_argument("--ollama-endpoint", default="http://127.0.0.1:11434")
    ap.add_argument("--temperature", type=float, default=0.7)
    ap.add_argument("--max-tokens", type=int, default=1024)
    ap.add_argument("--timeout", type=float, default=180.0)
    ap.add_argument("--out", default="runs/solo_recheck/results.jsonl")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    bank = {json.loads(l)["qid"]: json.loads(l)
            for l in (ROOT / "data" / "questions.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()}
    qids = [q.strip() for q in (ROOT / a.qids_file).read_text(encoding="utf-8").splitlines() if q.strip()]
    jobs = [(q, k) for q in qids for k in range(1, a.n + 1)]
    if a.dry_run:
        print(f"qids={len(qids)} n={a.n} jobs={len(jobs)} model={a.model}")
        print("prompt sample:\n" + render_question(bank[qids[0]])[:300])
        return

    out = ROOT / a.out
    out.parent.mkdir(parents=True, exist_ok=True)
    done = set()
    if out.exists():
        for l in out.read_text(encoding="utf-8").splitlines():
            if l.strip():
                try:
                    d = json.loads(l)
                    if d.get("status") == "ok":      # 只有成功落盘的才算已完成；error 行会被重跑
                        done.add((d["qid"], int(d["k"]), d["model"]))
                except Exception:
                    pass
    todo = [j for j in jobs if (j[0], j[1], a.model) not in done]
    print(f"todo {len(todo)} / {len(jobs)}")

    is_oll = str(a.model).startswith("ollama:")
    n = n_ok = n_none = 0
    with out.open("a", encoding="utf-8") as f:
        for i, (qid, k) in enumerate(todo, 1):
            g = bank[qid]; at = g.get("answer_type") or "numeric"; nc = len(g.get("choices") or []) or None
            prompt = render_question(g)
            t0 = time.time()
            try:
                if is_oll:
                    txt, pin, pout, cost = call_ollama(a.ollama_endpoint, a.model.split(":", 1)[1], prompt,
                                                       a.temperature, a.max_tokens, a.timeout)
                else:
                    txt, pin, pout, cost = call_deepseek(a.model, prompt, a.temperature, a.max_tokens, a.timeout)
                err = None
            except Exception as e:
                txt, pin, pout, cost, err = "", 0, 0, 0.0, f"{type(e).__name__}:{e}"
            v, why = _extract(txt, at, nc) if txt else (None, "empty")
            if str(g.get("gold")).strip() in ("True", "False"):
                from core.boolean import canon_bool
                if v is not None:
                    v = canon_bool(v) or v
            ok, reason = judge(v, g.get("gold"), answer_type=at, n_choices=nc) if v is not None else (None, why or err or "")
            rec = {"qid": qid, "k": k, "model": a.model, "temperature": a.temperature,
                   "status": "ok" if err is None else "error", "err": err or "",
                   "extracted": v, "correct": ok,
                   "reason": reason, "raw": txt, "in_tokens": pin, "out_tokens": pout,
                   "cost_usd": cost, "latency_ms": int((time.time() - t0) * 1000),
                   "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
            f.write(json.dumps(rec, ensure_ascii=False) + "\n"); f.flush()
            n += 1; n_ok += 1 if ok is True else 0; n_none += 1 if ok is None else 0
            if n % 10 == 0:
                print(f"[{n}/{len(todo)}] acc={n_ok/n:.3f} none={n_none/n:.3f}")
    print(f"done {n} -> {out}")


if __name__ == "__main__":
    main()