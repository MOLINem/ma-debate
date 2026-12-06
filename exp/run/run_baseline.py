import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
import os, sys, json, re, asyncio, pathlib, statistics
os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")
os.environ.setdefault("HF_HOME", _R(r".hf_cache"))
sys.path.insert(0, _ROOT_S)
from datasets import load_dataset
from core import deepseek, verdict

NUM = re.compile(r"^[-+]?\d+(?:\.\d+)?$")
CONTRACT = "\n\n末行单独写一行：答案：<你的答案>"

items = []
m5 = load_dataset("HuggingFaceH4/MATH-500", split="test")
for r in m5:
    if NUM.match(str(r["answer"]).strip()):
        items.append((f"math500:{r['unique_id']}", r["problem"], str(r["answer"]).strip()))
    if len(items) >= 12:
        break
th = load_dataset("TIGER-Lab/TheoremQA", split="test")
c = 0
for r in th:
    if str(r["Answer_type"]).lower() in ("integer", "float"):
        items.append((f"thmqa:{c}", r["Question"], str(r["Answer"]).strip()))
        c += 1
    if c >= 12:
        break
print(f"题目数 = {len(items)}（数值可判定）")

cli = deepseek.DeepSeekClient()
sem = asyncio.Semaphore(6)
LOCK = asyncio.Lock()
STAT = {"calls": 0, "ptok": 0, "ctok": 0, "cost": 0.0, "trunc": 0}


def call(q):
    txt, us, cost = cli.chat([{"role": "user", "content": q + CONTRACT}], max_tokens=700)
    return txt, us, cost, cli.last_finish_reason


async def one(q):
    async with sem:
        return await asyncio.to_thread(call, q)


async def run_n(qids, N):
    """E1(N=1)/E2(N>1)：N 次独立采样，多数投票。"""
    out = []
    for qid, q, gold in items:
        answers = []
        for k in range(N):
            try:
                txt, us, cost, fin = await one(q)
            except Exception as e:
                print("  ERR", qid, e); continue
            async with LOCK:
                STAT["calls"] += 1; STAT["ptok"] += us.prompt_tokens
                STAT["ctok"] += us.completion_tokens; STAT["cost"] += cost
                STAT["trunc"] += (fin == "length")
            val, strat = None, "no_answer_line"
            if True:
                from core import extract
                val, strat = extract.extract_answer(txt, "numeric")
            answers.append((val, strat, txt))
        out.append({"qid": qid, "gold": gold, "answers": answers})
    return out


async def main():
    res = {}
    for N in (1, 3):
        STAT.update({"calls": 0, "ptok": 0, "ctok": 0, "cost": 0.0, "trunc": 0})
        rows = await run_n([i[0] for i in items], N)
        judged, ok, bad, none = 0, 0, 0, 0
        for r in rows:
            vals = [a[0] for a in r["answers"] if a[0] is not None]
            if not vals:
                none += 1; continue
            if N == 1:
                pick = vals[0]
            else:
                from collections import Counter
                pick = Counter(vals).most_common(1)[0][0]
            c, reason, tier, strat = verdict.judge_from_text("numeric", "答案：" + str(pick), r["gold"])
            judged += 1
            ok += (c is True); bad += (c is False)
        res[N] = {"n": len(rows), "judged": judged, "ok": ok, "bad": bad, "none": none,
                  "acc": ok / judged if judged else float("nan"),
                  "cost": STAT["cost"], "calls": STAT["calls"],
                  "ptok": STAT["ptok"], "ctok": STAT["ctok"], "trunc": STAT["trunc"]}
        x = res[N]
        print(f"\n[N={N}] 有效判定 {x['judged']}/{x['n']}  对={x['ok']} 错={x['bad']} "
              f"未判定={x['none']}  准确率={x['acc']:.1%}")
        print(f"      calls={x['calls']} ptok={x['ptok']} ctok={x['ctok']} "
              f"成本=${x['cost']:.6f} 截断={x['trunc']}")
    e1, e3 = res[1], res[3]
    print("\n" + "=" * 60)
    print(f"等成本视角：N=3 成本是 N=1 的 {e3['cost']/max(e1['cost'],1e-12):.2f} 倍，"
          f"准确率 {e1['acc']:.1%} -> {e3['acc']:.1%} (Δ={e3['acc']-e1['acc']:+.1%})")
    out = pathlib.Path(_R(r"runs\baseline-e1e2.json"))
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    print("saved ->", out)
    cli.close()

asyncio.run(main())
