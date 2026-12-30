"""云模型（deepseek-flash）信号基准确认：100 题子集上跑与 4b 相同的三种信号。

   A) consensus : 同题采样 N 次（temp 0.8）→ 一致度/熵/类别数/空答
   B) confnum   : 自报 0–100 置信度 + 0–100 需不需要辩论
   C) reflect   : 先答 → 自评最可能错在哪 → 若改口记 revised

子集：按 source 分层抽 100 题（25/源，seed 固定）→ 存 subset100.json 可复现。
用法：
  $env:MA_KEY_DEEPSEEK = "sk-..."
  python scripts\probe_cloud_signals.py --dry-run
  python scripts\probe_cloud_signals.py --modes consensus confnum reflect --n 5
输出：runs\probe_cloud_signals\{subset100.json,consensus.jsonl,confnum.jsonl,reflect.jsonl}
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.prompt import render_question     # noqa: E402
from core.judge import judge                 # noqa: E402
from core.probe import build_messages, normalize_answer, parse_probe_json  # noqa: E402

CONFNUM_ASK = ("\n\n给出你的答案；再给两个 0–100 的整数：你对这个答案的置信度，以及你认为"
               "这道题需要多个模型讨论的程度。只输出一个 JSON 对象：\n"
               '{"answer": "（字母/数字/表达式）", "confidence_100": 50, "debate_need_100": 50, "reason": "<=60字"}')

REFLECT_ASK = ("\n\n先给出你的答案；然后检查你的推理，指出最可能出错的一步；如果发现有错，给出修改后的答案，"
               "如果没发现错误，就重复原答案。只输出一个 JSON 对象：\n"
               '{"answer": "（原答案）", "self_critique": "<=80字", "revised_answer": "（改后答案；没改则同原答案）"}')


def parse_obj(raw):
    o, err = parse_probe_json(raw)
    if o is not None:
        return o, ""
    t = (raw or "").strip(); i, j = t.find("{"), t.rfind("}")
    if i >= 0 and j > i:
        try:
            return json.loads(t[i:j + 1]), ""
        except Exception as e:
            return None, f"bad_json:{e}"
    return None, "no_json"


def mk_judge(g, ans):
    at = g.get("answer_type") or "numeric"; nc = len(g.get("choices") or []) or None
    na = normalize_answer(ans, at, nc) if ans is not None else None
    if na is not None and str(g.get("gold")).strip() in ("True", "False"):
        from core.boolean import canon_bool
        na = canon_bool(na) or na
    if na is None:
        return None, None
    ok, why = judge(na, g.get("gold"), answer_type=at, n_choices=nc)
    return na, ok


def make_subset(bank, qids, n=100, seed=20261230):
    import random
    rnd = random.Random(seed)
    by = {}
    for q in qids:
        by.setdefault(q.split(":")[0], []).append(q)
    per = max(1, n // max(1, len(by)))
    sub = []
    for s in sorted(by):
        pool = sorted(by[s]); rnd.shuffle(pool); sub.extend(pool[:per])
    return sorted(sub)[:n]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="deepseek-flash")
    ap.add_argument("--set", dest="set_path", default="data/sets/arm600.json")
    ap.add_argument("--out-dir", default="runs/probe_cloud_signals")
    ap.add_argument("--modes", nargs="+", default=["consensus", "confnum", "reflect"])
    ap.add_argument("--n", type=int, default=5)
    ap.add_argument("--n-subset", type=int, default=100)
    ap.add_argument("--temp", type=float, default=0.8)
    ap.add_argument("--max-tokens", type=int, default=1024)
    ap.add_argument("--timeout", type=float, default=180.0)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    bank = {r["qid"]: r for r in (json.loads(l) for l in (ROOT / "data" / "questions.jsonl").read_text(encoding="utf-8").splitlines() if l.strip())}
    qids = json.loads((ROOT / a.set_path).read_text(encoding="utf-8"))["qids"]
    outdir = ROOT / a.out_dir; outdir.mkdir(parents=True, exist_ok=True)
    subp = outdir / "subset100.json"
    if subp.exists():
        sub = json.loads(subp.read_text(encoding="utf-8"))["qids"]
    else:
        sub = make_subset(bank, qids, a.n_subset)
        subp.write_text(json.dumps({"n": len(sub), "seed": 20261230, "rule": "stratified by source",
                                    "qids": sub}, ensure_ascii=False, indent=1), encoding="utf-8")
    if a.dry_run:
        print("subset n", len(sub), "modes", a.modes, "n", a.n, "model", a.model)
        print("first", sub[:3], "sources", [q.split(':')[0] for q in sub[:8]])
        return

    from core.deepseek import DeepSeekClient
    cli = DeepSeekClient(model=a.model, timeout=a.timeout)

    def call(prompt, temperature, max_tokens):
        txt, us, cost = cli.chat([{"role": "user", "content": prompt}], temperature=temperature, max_tokens=max_tokens)
        return txt, us.prompt_tokens, us.completion_tokens, cost

    def jl_file(p):
        return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()] if p.exists() else []

    if "consensus" in a.modes:
        fp = outdir / "consensus.jsonl"
        done = {(d["qid"], d["i"]) for d in jl_file(fp) if not d.get("err")}
        todo = [(q, i) for q in sub for i in range(1, a.n + 1) if (q, i) not in done]
        print("consensus todo", len(todo))
        with fp.open("a", encoding="utf-8") as f:
            for k, (q, i) in enumerate(todo, 1):
                g = bank[q]; prompt = build_messages(render_question(g), cond="solo")[0]["content"]
                t0 = time.time()
                try:
                    txt, pin, pout, cost = call(prompt, a.temp, a.max_tokens); obj, err = parse_obj(txt)
                except Exception as e:
                    txt, pin, pout, cost, obj, err = "", 0, 0, 0.0, None, f"{type(e).__name__}:{e}"
                ans = obj.get("answer") if obj else None
                na, ok = mk_judge(g, ans)
                f.write(json.dumps({"qid": q, "i": i, "answer": ans, "norm_answer": na, "correct": ok,
                                    "raw": txt, "in_tokens": pin, "out_tokens": pout, "cost_usd": cost,
                                    "err": err, "latency_ms": int((time.time() - t0) * 1000)}, ensure_ascii=False) + "\n")
                f.flush()
                if k % 20 == 0:
                    print(f"  consensus {k}/{len(todo)}", flush=True)

    if "confnum" in a.modes:
        fp = outdir / "confnum.jsonl"
        done = {d["qid"] for d in jl_file(fp) if not d.get("err")}
        todo = [q for q in sub if q not in done]
        print("confnum todo", len(todo))
        with fp.open("a", encoding="utf-8") as f:
            for k, q in enumerate(todo, 1):
                g = bank[q]; prompt = render_question(g) + CONFNUM_ASK
                t0 = time.time()
                try:
                    txt, pin, pout, cost = call(prompt, 0.0, a.max_tokens); obj, err = parse_obj(txt)
                except Exception as e:
                    txt, pin, pout, cost, obj, err = "", 0, 0, 0.0, None, f"{type(e).__name__}:{e}"
                ans = obj.get("answer") if obj else None
                na, ok = mk_judge(g, ans)
                f.write(json.dumps({"qid": q, "answer": ans, "norm_answer": na, "correct": ok,
                                    "confidence_100": obj.get("confidence_100") if obj else None,
                                    "debate_need_100": obj.get("debate_need_100") if obj else None,
                                    "reason": obj.get("reason") if obj else None,
                                    "raw": txt, "err": err, "cost_usd": cost,
                                    "latency_ms": int((time.time() - t0) * 1000)}, ensure_ascii=False) + "\n")
                f.flush()
                if k % 20 == 0:
                    print(f"  confnum {k}/{len(todo)}", flush=True)

    if "reflect" in a.modes:
        fp = outdir / "reflect.jsonl"
        done = {d["qid"] for d in jl_file(fp) if not d.get("err")}
        todo = [q for q in sub if q not in done]
        print("reflect todo", len(todo))
        with fp.open("a", encoding="utf-8") as f:
            for k, q in enumerate(todo, 1):
                g = bank[q]; prompt = render_question(g) + REFLECT_ASK
                t0 = time.time()
                try:
                    txt, pin, pout, cost = call(prompt, 0.0, a.max_tokens); obj, err = parse_obj(txt)
                except Exception as e:
                    txt, pin, pout, cost, obj, err = "", 0, 0, 0.0, None, f"{type(e).__name__}:{e}"
                a1 = obj.get("answer") if obj else None
                a2 = obj.get("revised_answer") if obj else None
                na1, ok1 = mk_judge(g, a1)
                na2, ok2 = mk_judge(g, a2) if a2 is not None else (None, None)
                f.write(json.dumps({"qid": q, "answer": a1, "norm_answer": na1, "correct": ok1,
                                    "revised_answer": a2, "revised_norm": na2, "revised_correct": ok2,
                                    "self_critique": obj.get("self_critique") if obj else None,
                                    "raw": txt, "err": err, "cost_usd": cost,
                                    "latency_ms": int((time.time() - t0) * 1000)}, ensure_ascii=False) + "\n")
                f.flush()
                if k % 20 == 0:
                    print(f"  reflect {k}/{len(todo)}", flush=True)
    print("done ->", outdir)


if __name__ == "__main__":
    main()