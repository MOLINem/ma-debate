"""4b 扰动一致性：把选项顺序打乱再问 4b，看答案（按选项内容比）变不变。

用法：
  python scripts\probe4b_perturb.py --dry-run
  python scripts\probe4b_perturb.py                    # 默认 100 题子集；只处理有 choices 的题
输出：runs\probe4b_perturb\results.jsonl（qid, orig, shuffled_letter, shuffled_content, same, ...）
"""
from __future__ import annotations

import argparse
import json
import random
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.prompt import render_question      # noqa: E402
from core.probe import build_messages, parse_probe_json, normalize_answer  # noqa: E402

LETTERS = "ABCDEFGHIJ"


def chat(endpoint, model, prompt, temperature=0.0, max_tokens=512, timeout=120.0):
    body = {"model": model, "messages": [{"role": "user", "content": prompt}], "stream": False,
            "format": "json", "options": {"temperature": float(temperature), "num_predict": int(max_tokens)}}
    req = urllib.request.Request(endpoint.rstrip("/") + "/api/chat",
                                 data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        j = json.loads(r.read().decode("utf-8"))
    return ((j.get("message") or {}).get("content") or "", int(j.get("eval_count", 0) or 0))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--subset", default="runs/probe_cloud_signals/subset100.json")
    ap.add_argument("--model", default="qwen3-vl:4b-instruct-q4_K_M")
    ap.add_argument("--endpoint", default="http://127.0.0.1:11434")
    ap.add_argument("--out", default="runs/probe4b_perturb/results.jsonl")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    bank = {r["qid"]: r for r in (json.loads(l) for l in (ROOT / "data" / "questions.jsonl").read_text(encoding="utf-8").splitlines() if l.strip())}
    qids = json.loads((ROOT / a.subset).read_text(encoding="utf-8"))["qids"]
    b4 = {d["qid"]: d for d in (json.loads(l) for l in (ROOT / "runs/probe4b_baseline/results.jsonl").read_text(encoding="utf-8").splitlines() if l.strip())}
    work = [q for q in qids if bank[q].get("choices")]
    if a.dry_run:
        print("qids", len(qids), "with choices", len(work), "model", a.model)
        return

    out = ROOT / a.out; out.parent.mkdir(parents=True, exist_ok=True)
    done = set()
    if out.exists():
        for l in out.read_text(encoding="utf-8").splitlines():
            if l.strip():
                d = json.loads(l)
                if not d.get("err"):
                    done.add(d["qid"])
    todo = [q for q in work if q not in done]
    print("todo", len(todo), "/", len(work))
    rnd = random.Random(a.seed)
    with out.open("a", encoding="utf-8") as f:
        for i, q in enumerate(todo, 1):
            g = dict(bank[q])
            ch = list(g.get("choices") or [])
            orig_letter = (b4.get(q) or {}).get("norm_answer")
            idx = list(range(len(ch))); rnd.shuffle(idx)
            sh = [ch[j] for j in idx]
            g2 = dict(g); g2["choices"] = sh
            prompt = build_messages(render_question(g2), cond="solo")[0]["content"]
            t0 = time.time()
            try:
                raw, pout = chat(a.endpoint, a.model, prompt)
                obj, err = parse_probe_json(raw)
                if obj is None:
                    err = "parse_fail"
            except Exception as e:
                raw, pout, obj, err = "", 0, None, f"{type(e).__name__}:{e}"
            letter = (obj or {}).get("answer") if obj else None
            # 把信打乱的字母映射回原选项文本
            cont = None
            if letter is not None:
                s = str(letter).strip().upper()[:1]
                pos = LETTERS.find(s)
                if 0 <= pos < len(sh):
                    cont = sh[pos]
            # 原始答案对应的选项文本
            orig_cont = None
            if orig_letter and orig_letter in LETTERS:
                k = LETTERS.find(orig_letter)
                if 0 <= k < len(ch):
                    orig_cont = ch[k]
            same = (cont is not None and orig_cont is not None and str(cont).strip() == str(orig_cont).strip())
            f.write(json.dumps({"qid": q, "orig_letter": orig_letter, "orig_content": orig_cont,
                                "shuffled_letter": letter, "shuffled_content": cont,
                                "same": same, "raw": raw, "out_tokens": pout,
                                "err": err, "latency_ms": int((time.time() - t0) * 1000)},
                               ensure_ascii=False) + "\n")
            f.flush()
            if i % 20 == 0:
                print(f"  {i}/{len(todo)}")
    print("done ->", out)


if __name__ == "__main__":
    main()