import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
import os, sys, json, re, asyncio, pathlib
os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")
os.environ.setdefault("HF_HOME", _R(r".hf_cache"))
sys.path.insert(0, _ROOT_S)
from datasets import load_dataset
from collections import Counter
from core import deepseek, verdict, extract

NUM = re.compile(r"^[-+]?\d+(?:\.\d+)?$")
PROMPT = "{q}\n\n第一行只写：答案：<你的答案>\n然后再写推理过程。"
MAXTOK = 1600

items = []
for r in load_dataset("HuggingFaceH4/MATH-500", split="test"):
    if NUM.match(str(r["answer"]).strip()):
        items.append((f"math500:{r['unique_id']}", r["problem"], str(r["answer"]).strip()))
    if len(items) >= 12: break
c = 0
for r in load_dataset("TIGER-Lab/TheoremQA", split="test"):
    if str(r["Answer_type"]).lower() in ("integer", "float"):
        items.append((f"thmqa:{c}", r["Question"], str(r["Answer"]).strip())); c += 1
    if c >= 12: break
print(f"题目 = {len(items)}，风格=答案先行，max_tokens={MAXTOK}")

cli = deepseek.DeepSeekClient()

def call(q):
    txt, us, cost = cli.chat([{"role": "user", "content": PROMPT.format(q=q)}], max_tokens=MAXTOK)
    return txt, us, cost, cli.last_finish_reason

async def run(N):
    sem = asyncio.Semaphore(5)
    async def one(q):
        async with sem:
            return await asyncio.to_thread(call, q)
    res, stat = {}, {"calls":0,"ptok":0,"ctok":0,"cost":0.0,"trunc":0,"noans":0}
    for qid, q, gold in items:
        corr, judged_any, trunc = [], [], 0
        for k in range(N):
            try:
                txt, us, cost, fin = await one(q)
            except Exception as e:
                print("  ERR", qid, e); continue
            stat["calls"]+=1; stat["ptok"]+=us.prompt_tokens; stat["ctok"]+=us.completion_tokens
            stat["cost"]+=cost; stat["trunc"] += (fin=="length")
            trunc += (fin=="length")
            val, strat = extract.extract_answer(txt, "numeric")
            if val is None:
                stat["noans"] += 1; continue
            cc, reason, tier, _ = verdict.judge_from_text("numeric", "答案："+str(val), gold)
            corr.append((val, cc))
        # 投票：只在成功抽取的样本里做
        pick = Counter([v for v,_ in corr]).most_common(1)[0][0] if corr else None
        final_correct = None
        if pick is not None:
            cc, _, _, _ = verdict.judge_from_text("numeric", "答案："+str(pick), gold)
            final_correct = cc
        res[qid] = {"judgeable": pick is not None, "correct": final_correct,
                    "truncated_rounds": trunc, "n_positions": len(corr)}
    return res, stat

async def main():
    out = {}
    for N in (1, 3):
        res, stat = await run(N)
        out[N] = {"per_q": res, "stat": stat}
        nv = sum(1 for v in res.values() if v["judgeable"])
        nok = sum(1 for v in res.values() if v["correct"] is True)
        print(f"\n[N={N}] 可判定 {nv}/{len(res)} ({nv/len(res):.0%})  "
              f"可判定内正确 {nok}/{nv} ({nok/max(nv,1):.1%})")
        print(f"       calls={stat['calls']} trunc={stat['trunc']} "
              f"抽取失败={stat['noans']} cost=${stat['cost']:.6f}")
    # 配对比较：两档都可判定的题
    a, b = out[1]["per_q"], out[3]["per_q"]
    paired = [k for k in a if a[k]["judgeable"] and b[k]["judgeable"]]
    ok1 = sum(1 for k in paired if a[k]["correct"] is True)
    ok3 = sum(1 for k in paired if b[k]["correct"] is True)
    print("\n" + "="*66)
    print(f"配对子集 n={len(paired)}（两档都可判定）")
    print(f"  N=1 正确 {ok1}/{len(paired)} = {ok1/max(len(paired),1):.1%}")
    print(f"  N=3 正确 {ok3}/{len(paired)} = {ok3/max(len(paired),1):.1%}")
    print(f"  Δ = {ok3/max(len(paired),1) - ok1/max(len(paired),1):+.1%}")
    print(f"  成本倍数 = {out[3]['stat']['cost']/max(out[1]['stat']['cost'],1e-12):.2f}x")
    out["paired"] = {"n": len(paired), "ok1": ok1, "ok3": ok3}
    p = pathlib.Path(_R(r"runs\baseline-e1e2-v2.json"))
    p.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print("saved ->", p)
    cli.close()

asyncio.run(main())
