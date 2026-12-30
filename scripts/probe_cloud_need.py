"""只问云模型一句：这道题需不需要「多个模型投票/讨论」？只许回 true 或 false（不给答案）。

用法：
  $env:MA_KEY_DEEPSEEK = "sk-..."
  python scripts\probe_cloud_need.py --dry-run
  python scripts\probe_cloud_need.py                 # 默认 100 题子集（runs/probe_cloud_signals/subset100.json）
  python scripts\probe_cloud_need.py --subset runs\probe_cloud_signals\subset100.json
输出：runs\probe_cloud_need\results.jsonl（qid, need_debate(bool), raw, tokens, cost, ts；断点续跑）
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.prompt import render_question   # noqa: E402

ASK = ("\n\n判断这道题：是否需要多个模型投票 / 互相讨论之后再定？"
       "只回答 true 或 false，不要输出任何其他文字。")


def clean_qtext(g) -> str:
    """去掉 render_question 末尾的「只回答选项字母」——否则与 true/false 指令打架。"""
    t = render_question(g)
    return t.replace("\n\n只回答选项字母，不要输出选项内容。", "")


def parse_bool(raw: str):
    t = (raw or "").strip().lower()
    if t.startswith("true") or t == "t" or t.startswith("yes"):
        return True
    if t.startswith("false") or t == "f" or t.startswith("no"):
        return False
    # 容错：找第一次出现的 true/false
    i_t = t.find("true"); i_f = t.find("false")
    if i_t >= 0 and (i_f < 0 or i_t < i_f):
        return True
    if i_f >= 0:
        return False
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="deepseek-flash")
    ap.add_argument("--subset", default="runs/probe_cloud_signals/subset100.json")
    ap.add_argument("--out", default="runs/probe_cloud_need/results.jsonl")
    ap.add_argument("--temperature", type=float, default=0.0)
    ap.add_argument("--max-tokens", type=int, default=64)
    ap.add_argument("--timeout", type=float, default=180.0)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    bank = {r["qid"]: r for r in (json.loads(l) for l in (ROOT / "data" / "questions.jsonl").read_text(encoding="utf-8").splitlines() if l.strip())}
    qids = json.loads((ROOT / a.subset).read_text(encoding="utf-8"))["qids"]
    if a.dry_run:
        print("qids", len(qids), "model", a.model)
        print("prompt:\n" + clean_qtext(bank[qids[0]]) + ASK)
        return

    from core.deepseek import DeepSeekClient
    cli = DeepSeekClient(model=a.model, timeout=a.timeout)
    out = ROOT / a.out; out.parent.mkdir(parents=True, exist_ok=True)
    done = {json.loads(l)["qid"] for l in out.read_text(encoding="utf-8").splitlines() if l.strip()} if out.exists() else set()
    todo = [q for q in qids if q not in done]
    print("todo", len(todo), "/", len(qids))
    with out.open("a", encoding="utf-8") as f:
        for i, q in enumerate(todo, 1):
            g = bank[q]
            prompt = clean_qtext(g) + ASK
            t0 = time.time()
            try:
                txt, us, cost = cli.chat([{"role": "user", "content": prompt}],
                                         temperature=a.temperature, max_tokens=a.max_tokens)
                nd = parse_bool(txt); err = None if nd is not None else "parse_fail"
            except Exception as e:
                txt, cost, nd, err = "", 0.0, None, f"{type(e).__name__}:{e}"
            f.write(json.dumps({"qid": q, "need_debate": nd, "raw": txt, "cost_usd": cost,
                                "err": err, "latency_ms": int((time.time() - t0) * 1000),
                                "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())},
                               ensure_ascii=False) + "\n")
            f.flush()
            if i % 20 == 0:
                print(f"  {i}/{len(todo)}")
    print("done ->", out)


if __name__ == "__main__":
    main()