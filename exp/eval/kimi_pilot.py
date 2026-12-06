import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
import sys, json, pathlib
sys.path.insert(0, _ROOT_S)
import numpy as np
from core import kimi, verdict, extract

CONTRACT = "\n\n第一行只写：答案：<你的答案>\n然后再写推理过程。"
PERSONA = "你是严谨的跨学科专家，先给结论再补简要推导。"

base = pathlib.Path(_R(r"runs\v2\e3"))
files = sorted(base.glob("*.json"))[:24]
rows = []
for f in files:
    j = json.loads(f.read_text(encoding="utf-8"))
    if not j.get("per_agent"):
        continue
    rows.append(j)
print(f"复用 {len(rows)} 题的既有 E3 结果，只对 Kimi 发 {len(rows)} 次调用")

cli = kimi.KimiClient()
recs = []
for j in rows:
    q = None
    for line in open(_R(r"data\questions.jsonl"), encoding="utf-8"):
        r = json.loads(line)
        if r["qid"] == j["qid"]:
            q = r; break
    if q is None:
        continue
    try:
        txt, us = cli.chat([{"role": "user", "content": PERSONA + "\n\n题目：" + q["question"] + CONTRACT}], 1500)
    except Exception as e:
        print("  ERR", j["qid"], e); continue
    v, _ = extract.extract_answer(txt, "numeric")
    correct = None
    if v is not None:
        correct, _, _, _ = verdict.judge_from_text("numeric", "答案：" + str(v), q["gold"])
    recs.append({"qid": j["qid"], "kimi_correct": correct, "kimi_val": v,
                 "per_agent": j["per_agent"], "gold": q["gold"]})
    print(f"  {j['qid'][:28]:30s} kimi={str(correct):5s} val={str(v)[:10]:10s} "
          f"p={us.prompt_tokens} c={us.completion_tokens}", flush=True)

print(f"\nKimi: 调用 {cli.calls} 次  重试 {cli.retries}  已用 {cli.used_tokens} tokens")
k_ok = [r for r in recs if r["kimi_correct"] is not None]
print(f"Kimi 可判定 {len(k_ok)}/{len(recs)}  正确率={sum(1 for r in k_ok if r['kimi_correct'])/max(len(k_ok),1):.1%}")

def phi(xs, ys):
    if len(xs) < 8 or len(set(xs)) < 2 or len(set(ys)) < 2:
        return None, len(xs)
    return float(np.corrcoef(xs, ys)[0, 1]), len(xs)

print("\n=== φ(Kimi, 各成员) —— Kimi 是跨厂商，期望显著低于同簇 0.7+ ===")
agents = ["a_math", "a_phys", "a_cs", "a_stat"]
for a in agents:
    xs, ys = [], []
    for r in k_ok:
        d = r["per_agent"].get(a, {})
        if d.get("correct") is not None:
            xs.append(1 if r["kimi_correct"] else 0)
            ys.append(1 if d["correct"] else 0)
    v, n = phi(xs, ys)
    cluster = "deepseek(跨厂商)" if a.startswith("a_m") or a.startswith("a_p") else "local4B(跨厂商+跨硬件)"
    print(f"  Kimi - {a:7s} n={n:2d}  φ={'n/a' if v is None else f'{v:+.3f}'}   [{cluster}]")

pathlib.Path(_R(r"runs\kimi_pilot.json")).write_text(
    json.dumps({"n": len(recs), "kimi_acc": sum(1 for r in k_ok if r["kimi_correct"])/max(len(k_ok),1),
                "used_tokens": cli.used_tokens, "tokens": cli.total.__dict__}, ensure_ascii=False, indent=2),
    encoding="utf-8")
print("\nsaved kimi_pilot.json")
cli.close()
