"""用 4b 自己给「这题需不需要辩论」打标签（不引入其他模型、无讨论），供判断这标签可不可用。

用法：
  python scripts\gate_probe4b.py --dry-run
  python scripts\gate_probe4b.py                  # 600 题 x 1 次（temp 0），断点续跑
输出：runs\gate_probe4b\results.jsonl
字段：qid, answer, norm_answer, correct, need_debate(bool), confidence, reason, raw, tokens, latency, ts

prompt：题面 + 让 4b 先答，再判断“这题是否需要多个模型讨论才更可靠”，只回 JSON：
  {"answer": "...", "need_debate": true/false, "confidence": "high|medium|low", "reason": "<=60字"}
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

from core.prompt import render_question      # noqa: E402
from core.judge import judge                  # noqa: E402
from core.probe import normalize_answer        # noqa: E402

ASK = ("\n\n先给出你的答案；然后判断：这道题是否需要多个模型讨论后才更可靠？"
       "只输出一个 JSON 对象，不要任何其它文字：\n"
       '{"answer": "（字母/数字/表达式）", "need_debate": true或false, '
       '"confidence": "high|medium|low", "reason": "（<=60字）"}')


def chat(endpoint, model, prompt, temperature=0.0, max_tokens=512, timeout=120.0):
    body = {"model": model, "messages": [{"role": "user", "content": prompt}], "stream": False,
            "format": "json", "options": {"temperature": float(temperature), "num_predict": int(max_tokens)}}
    req = urllib.request.Request(endpoint.rstrip("/") + "/api/chat",
                                 data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        j = json.loads(r.read().decode("utf-8"))
    return ((j.get("message") or {}).get("content") or "",
            int(j.get("prompt_eval_count", 0) or 0), int(j.get("eval_count", 0) or 0))


def parse(raw: str):
    t = (raw or "").strip()
    i, j = t.find("{"), t.rfind("}")
    if i < 0 or j <= i:
        return None
    try:
        o = json.loads(t[i:j + 1])
        return o if isinstance(o, dict) else None
    except Exception:
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="qwen3-vl:4b-instruct-q4_K_M")
    ap.add_argument("--endpoint", default="http://127.0.0.1:11434")
    ap.add_argument("--set", dest="set_path", default="data/sets/arm600.json")
    ap.add_argument("--out", default="runs/gate_probe4b/results.jsonl")
    ap.add_argument("--temperature", type=float, default=0.0)
    ap.add_argument("--max-tokens", type=int, default=512)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    bank = {r["qid"]: r for r in (json.loads(l) for l in (ROOT / "data" / "questions.jsonl").read_text(encoding="utf-8").splitlines() if l.strip())}
    qids = json.loads((ROOT / a.set_path).read_text(encoding="utf-8"))["qids"]
    if a.dry_run:
        g = bank[qids[0]]
        print("qids", len(qids), "model", a.model)
        print("prompt sample:\n", render_question(g) + ASK)
        return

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
    todo = [q for q in qids if q not in done]
    if a.limit:
        todo = todo[:a.limit]
    print(f"todo {len(todo)} / {len(qids)}")

    n = n_ok = 0
    with out.open("a", encoding="utf-8") as f:
        for i, q in enumerate(todo, 1):
            g = bank.get(q)
            if g is None:
                continue
            at = g.get("answer_type") or "numeric"; nc = len(g.get("choices") or []) or None
            prompt = render_question(g) + ASK
            t0 = time.time()
            try:
                raw, pin, pout = chat(a.endpoint, a.model, prompt, a.temperature, a.max_tokens)
                obj = parse(raw)
                err = None if obj is not None else "parse_fail"
            except Exception as e:
                raw, pin, pout, obj, err = "", 0, 0, None, f"{type(e).__name__}:{e}"
            ans = obj.get("answer") if obj else None
            na = normalize_answer(ans, at, nc) if ans is not None else None
            if na is not None and str(g.get("gold")).strip() in ("True", "False"):
                from core.boolean import canon_bool
                na = canon_bool(na) or na
            ok, why = judge(na, g.get("gold"), answer_type=at, n_choices=nc) if na is not None else (None, err or "")
            nd = obj.get("need_debate") if obj else None
            if isinstance(nd, str):
                nd = nd.strip().lower() in ("true", "yes", "1", "是")
            rec = {"qid": q, "answer": ans, "norm_answer": na, "correct": ok,
                   "need_debate": (bool(nd) if nd is not None else None),
                   "confidence": obj.get("confidence") if obj else None,
                   "reason": obj.get("reason") if obj else None,
                   "raw": raw, "in_tokens": pin, "out_tokens": pout,
                   "latency_ms": int((time.time() - t0) * 1000), "err": err,
                   "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
            f.write(json.dumps(rec, ensure_ascii=False) + "\n"); f.flush()
            n += 1; n_ok += 1 if obj is not None else 0
            if n % 20 == 0:
                print(f"[{i}/{len(todo)}] parsed={n_ok/n:.2f}")
    print(f"done {n} -> {out}")


if __name__ == "__main__":
    main()