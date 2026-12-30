"""4b 本地信号采集（只耗电费）：三种"想试试能不能搏好结果"的差信号。

  A) consensus : 4b 同题采样 N 次（temp 0.8）→ 一致度/熵/类别数/空答率
  B) confnum   : 4b 自报 0–100 置信度 + 0–100 "需不需要辩论"
  C) reflect   : 4b 先答 → 自评"最可能错在哪" → 若改口，记 revised

用法：
  python scripts\probe4b_signals.py --dry-run
  python scripts\probe4b_signals.py --modes consensus confnum reflect --n 5
输出：runs\probe4b_signals\{consensus,confnum,reflect}.jsonl（各自断点续跑）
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

from core.prompt import render_question          # noqa: E402
from core.judge import judge                      # noqa: E402
from core.probe import build_messages, normalize_answer, parse_probe_json  # noqa: E402

CONFNUM_ASK = ("\n\n给出你的答案；再给两个 0–100 的整数：你对这个答案的置信度，以及你认为"
               "这道题需要多个模型讨论的程度。只输出一个 JSON 对象：\n"
               '{"answer": "（字母/数字/表达式）", "confidence_100": 50, "debate_need_100": 50, "reason": "<=60字"}')

REFLECT_ASK = ("\n\n先给出你的答案；然后检查你的推理，指出最可能出错的一步；如果发现有错，给出修改后的答案，"
               "如果没发现错误，就重复原答案。只输出一个 JSON 对象：\n"
               '{"answer": "（原答案）", "self_critique": "<=80字", "revised_answer": "（改后答案；没改则同原答案）"}')


def chat(endpoint, model, prompt, temperature=0.0, max_tokens=512, timeout=120.0, seed=None, fmt="json"):
    opts = {"temperature": float(temperature), "num_predict": int(max_tokens)}
    if seed is not None:
        opts["seed"] = int(seed)
    body = {"model": model, "messages": [{"role": "user", "content": prompt}], "stream": False, "options": opts}
    if fmt:
        body["format"] = fmt
    req = urllib.request.Request(endpoint.rstrip("/") + "/api/chat",
                                 data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        j = json.loads(r.read().decode("utf-8"))
    return ((j.get("message") or {}).get("content") or "",
            int(j.get("prompt_eval_count", 0) or 0), int(j.get("eval_count", 0) or 0))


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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="qwen3-vl:4b-instruct-q4_K_M")
    ap.add_argument("--endpoint", default="http://127.0.0.1:11434")
    ap.add_argument("--set", dest="set_path", default="data/sets/arm600.json")
    ap.add_argument("--out-dir", default="runs/probe4b_signals")
    ap.add_argument("--modes", nargs="+", default=["consensus", "confnum", "reflect"])
    ap.add_argument("--n", type=int, default=5)
    ap.add_argument("--temp", type=float, default=0.8)
    ap.add_argument("--max-tokens", type=int, default=512)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    bank = {r["qid"]: r for r in (json.loads(l) for l in (ROOT / "data" / "questions.jsonl").read_text(encoding="utf-8").splitlines() if l.strip())}
    qids = json.loads((ROOT / a.set_path).read_text(encoding="utf-8"))["qids"]
    outdir = ROOT / a.out_dir; outdir.mkdir(parents=True, exist_ok=True)
    if a.dry_run:
        g = bank[qids[0]]; qt = render_question(g)
        print("qids", len(qids), "modes", a.modes, "n", a.n, "model", a.model)
        print("-- consensus prompt --\n", build_messages(qt, cond="solo")[0]["content"][:400])
        print("-- confnum prompt tail --\n", (qt + CONFNUM_ASK)[-200:])
        print("-- reflect prompt tail --\n", (qt + REFLECT_ASK)[-200:])
        return

    def jl_file(p):
        if not p.exists():
            return []
        return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]

    # ---------- A) consensus ----------
    if "consensus" in a.modes:
        fp = outdir / "consensus.jsonl"
        done = {(d["qid"], d["i"]) for d in jl_file(fp) if not d.get("err")}   # 出错的行不算完成，重跑会重试
        todo = [(q, i) for q in qids for i in range(1, a.n + 1) if (q, i) not in done]
        if a.limit: todo = todo[:a.limit]
        print("consensus todo", len(todo))
        with fp.open("a", encoding="utf-8") as f:
            for k, (q, i) in enumerate(todo, 1):
                g = bank[q]; qt = render_question(g)
                prompt = build_messages(qt, cond="solo")[0]["content"]
                t0 = time.time()
                try:
                    raw, pin, pout = chat(a.endpoint, a.model, prompt, a.temp, a.max_tokens, seed=1000 + i)
                    obj, err = parse_obj(raw)
                except Exception as e:
                    raw, pin, pout, obj, err = "", 0, 0, None, f"{type(e).__name__}:{e}"
                ans = obj.get("answer") if obj else None
                na, ok = mk_judge(g, ans)
                f.write(json.dumps({"qid": q, "i": i, "answer": ans, "norm_answer": na, "correct": ok,
                                    "raw": raw, "in_tokens": pin, "out_tokens": pout, "err": err,
                                    "latency_ms": int((time.time() - t0) * 1000)}, ensure_ascii=False) + "\n")
                f.flush()
                if k % 30 == 0:
                    print(f"  consensus {k}/{len(todo)}", flush=True)

    # ---------- B) confnum ----------
    if "confnum" in a.modes:
        fp = outdir / "confnum.jsonl"
        done = {d["qid"] for d in jl_file(fp) if not d.get("err")}   # 出错的行不算完成
        todo = [q for q in qids if q not in done]
        if a.limit: todo = todo[:a.limit]
        print("confnum todo", len(todo))
        with fp.open("a", encoding="utf-8") as f:
            for k, q in enumerate(todo, 1):
                g = bank[q]; prompt = render_question(g) + CONFNUM_ASK
                t0 = time.time()
                try:
                    raw, pin, pout = chat(a.endpoint, a.model, prompt, 0.0, a.max_tokens)
                    obj, err = parse_obj(raw)
                except Exception as e:
                    raw, pin, pout, obj, err = "", 0, 0, None, f"{type(e).__name__}:{e}"
                ans = obj.get("answer") if obj else None
                na, ok = mk_judge(g, ans)
                f.write(json.dumps({"qid": q, "answer": ans, "norm_answer": na, "correct": ok,
                                    "confidence_100": obj.get("confidence_100") if obj else None,
                                    "debate_need_100": obj.get("debate_need_100") if obj else None,
                                    "reason": obj.get("reason") if obj else None,
                                    "raw": raw, "err": err,
                                    "latency_ms": int((time.time() - t0) * 1000)}, ensure_ascii=False) + "\n")
                f.flush()
                if k % 30 == 0:
                    print(f"  confnum {k}/{len(todo)}", flush=True)

    # ---------- C) reflect ----------
    if "reflect" in a.modes:
        fp = outdir / "reflect.jsonl"
        done = {d["qid"] for d in jl_file(fp) if not d.get("err")}   # 出错的行不算完成
        todo = [q for q in qids if q not in done]
        if a.limit: todo = todo[:a.limit]
        print("reflect todo", len(todo))
        with fp.open("a", encoding="utf-8") as f:
            for k, q in enumerate(todo, 1):
                g = bank[q]; prompt = render_question(g) + REFLECT_ASK
                t0 = time.time()
                try:
                    raw, pin, pout = chat(a.endpoint, a.model, prompt, 0.0, a.max_tokens)
                    obj, err = parse_obj(raw)
                except Exception as e:
                    raw, pin, pout, obj, err = "", 0, 0, None, f"{type(e).__name__}:{e}"
                a1 = obj.get("answer") if obj else None
                a2 = obj.get("revised_answer") if obj else None
                na1, ok1 = mk_judge(g, a1)
                na2, ok2 = mk_judge(g, a2) if a2 is not None else (None, None)
                f.write(json.dumps({"qid": q, "answer": a1, "norm_answer": na1, "correct": ok1,
                                    "revised_answer": a2, "revised_norm": na2, "revised_correct": ok2,
                                    "self_critique": obj.get("self_critique") if obj else None,
                                    "raw": raw, "err": err,
                                    "latency_ms": int((time.time() - t0) * 1000)}, ensure_ascii=False) + "\n")
                f.flush()
                if k % 30 == 0:
                    print(f"  reflect {k}/{len(todo)}", flush=True)
    print("done ->", outdir)


if __name__ == "__main__":
    main()