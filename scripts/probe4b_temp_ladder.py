"""温度阶梯：对 pass@k 命中的 43 题，在 T=0.3/0.6/0.9 各采 k=8 次，看低温能不能中。

用法：
  python scripts\probe4b_temp_ladder.py --dry-run
  python scripts\probe4b_temp_ladder.py            # 默认 T 0.3 0.6 0.9, k=8
  python scripts\probe4b_temp_ladder.py --temps 0.3 0.6 0.9 --k 8
输出：runs\probe4b_temp_ladder\results.jsonl（断点续跑）

读法：
  低温档就命中（n_correct>0）→ 答案概率质量较高（不只是高温尾巴）
  只有高温档命中 → 低概率尾巴
"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.request
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.prompt import render_question                        # noqa: E402
from core.probe import build_messages, parse_probe_json, normalize_answer  # noqa: E402
from core.judge import judge                                    # noqa: E402


def jl(p):
    out = []
    for l in Path(p).read_text(encoding="utf-8").split("\n"):
        l = l.rstrip("\r")
        if l.strip():
            out.append(json.loads(l))
    return out


def clean_obj(o):
    if isinstance(o, str):
        return o.encode("utf-8", "ignore").decode("utf-8")
    if isinstance(o, list):
        return [clean_obj(x) for x in o]
    if isinstance(o, dict):
        return {k: clean_obj(v) for k, v in o.items()}
    return o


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
    ap.add_argument("--sampling", default="runs/probe4b_topk_sampling/results.jsonl")
    ap.add_argument("--pool", default="data/sets/new_pool_5600.jsonl")
    ap.add_argument("--temps", nargs="+", type=float, default=[0.3, 0.6, 0.9])
    ap.add_argument("--k", type=int, default=8)
    ap.add_argument("--max-tokens", type=int, default=512)
    ap.add_argument("--model", default="qwen3-vl:4b-instruct-q4_K_M")
    ap.add_argument("--endpoint", default="http://127.0.0.1:11434")
    ap.add_argument("--out", default="runs/probe4b_temp_ladder/results.jsonl")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    rows = jl(ROOT / a.sampling)
    qids = [r["qid"] for r in rows if r.get("any_correct") is True]
    print("any_correct qids:", len(qids))
    bank = {r["qid"]: r for r in jl(ROOT / a.pool)}
    qids = [q for q in qids if q in bank]
    if a.limit:
        qids = qids[: a.limit]
    if a.dry_run:
        print("temps", a.temps, "k", a.k, "n", len(qids))
        for q in qids[:5]:
            print(" ", q, bank[q].get("answer_type"), "gold", str(bank[q].get("gold"))[:30])
        return

    out = ROOT / a.out
    out.parent.mkdir(parents=True, exist_ok=True)
    done = set()
    if out.exists():
        for d in jl(out):
            if d.get("status") == "ok":
                done.add(d["qid"])
    todo = [q for q in qids if q not in done]
    print("todo", len(todo))

    with out.open("a", encoding="utf-8") as f:
        for i, qid in enumerate(todo, 1):
            q = bank[qid]
            prompt = build_messages(render_question(q), cond="solo")[0]["content"]
            rec = {"qid": qid, "source": q.get("source"), "answer_type": q.get("answer_type"),
                   "gold": q.get("gold"), "k": a.k, "temps": [float(t) for t in a.temps],
                   "by_temp": {}, "status": "ok"}
            try:
                for t in a.temps:
                    cs = 0
                    ans_list = []
                    for j in range(a.k):
                        raw, ot = chat(a.endpoint, a.model, prompt, t, a.max_tokens, seed=2000 + j)
                        obj, _ = parse_probe_json(raw)
                        na, ok = judge_one(q, obj)
                        if ok is True:
                            cs += 1
                        ans_list.append(na)
                    rec["by_temp"][str(t)] = {"n_correct": cs, "any": cs > 0,
                                              "answers": [str(x)[:60] for x in ans_list]}
            except Exception as e:
                rec["status"] = "error"; rec["err"] = f"{type(e).__name__}:{e}"
            f.write(json.dumps(clean_obj(rec), ensure_ascii=False) + "\n"); f.flush()
            if i % 5 == 0:
                print(f"[{i}/{len(todo)}]", flush=True)

    rs = [r for r in jl(out) if r.get("status") == "ok"]
    print("n", len(rs))
    for t in a.temps:
        hit = sum(1 for r in rs if r.get("by_temp", {}).get(str(t), {}).get("any"))
        tot = sum(r.get("by_temp", {}).get(str(t), {}).get("n_correct", 0) for r in rs)
        print(f"  T={t}: any_correct {hit}/{len(rs)} = {100*hit/max(1,len(rs)):.1f}%  (总命中 {tot})")


if __name__ == "__main__":
    main()