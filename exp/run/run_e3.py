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
from core import deepseek, verdict, extract, route, debate

NUM = re.compile(r"^[-+]?\d+(?:\.\d+)?$")
CONTRACT = "\n\n第一行只写：答案：<你的答案>\n然后再写推理过程。"
PROFILES = [
    ("math",      ["数学", "证明", "定理", "equation", "integral", "sum", "probability"]),
    ("physics",   ["物理", "力学", "能量", "熵", "thermodynamics", "quantum"]),
    ("cs",        ["算法", "复杂度", "graph", "dynamic programming", "compute", "code"]),
    ("statistics",["统计", "期望", "variance", "distribution", "sampling", "估计"]),
    ("econ",      ["经济", "博弈", "utility", "equilibrium", "cost", "market"]),
    ("logic",     ["逻辑", "集合", "set", "combinatorics", "counting", "permutation"]),
]
PERSONA = {
 "math": "你是严格数学家，先给出结论再补推导，避免口算错误。",
 "physics": "你是物理学家，习惯用量纲与守恒律校验结果。",
 "cs": "你是算法工程师，习惯把问题化成可计算形式并检查边界。",
 "statistics": "你是统计学家，注意抽样、方差与估计偏差。",
 "econ": "你是经济学家，注意约束条件与均衡条件。",
 "logic": "你是逻辑学家，注意计数是否重复或遗漏。",
}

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

cli = deepseek.DeepSeekClient()
profiles = [route.AgentProfile(a, "deepseek:flash", d) for a, d in PROFILES]
st = route.RoutingState()
router = route.Router(profiles, st)

def mk_call():
    def _c(model_key, prompt):
        txt, us, cost = cli.chat([{"role": "user", "content": prompt}], max_tokens=1600)
        _c.stat["calls"] += 1
        _c.stat["ptok"] += us.prompt_tokens; _c.stat["ctok"] += us.completion_tokens
        _c.stat["cost"] += cost
        _c.stat["trunc"] += (cli.last_finish_reason == "length")
        return (txt,)
    _c.stat = {"calls":0,"ptok":0,"ctok":0,"cost":0.0,"trunc":0}
    return _c

async def main():
    caller = mk_call()
    rows = []
    for qid, q, gold in items:
        r = router.route(q, K=6, question_tags=[q.lower()], allow_gap=True)
        ids = r["selected"]
        members = [debate.Member(a, "deepseek:flash", "deepseek-flash", "agent") for a in ids]
        pf = {a: PERSONA[a] for a, _ in PROFILES}
        def prompt_fn(m, _q=q):
            return pf[m.agent_id] + "\n\n题目：" + _q + CONTRACT
        raw = await debate.independent_positions(members, qid, 0, prompt_fn,
                                                 caller, timeout_s=120, concurrency=4)
        pos = debate.to_positions(raw, lambda t: extract.extract_answer(t, "numeric"))
        vote = debate.voting_ids(pos)
        vals = [p["stance_label"] for p in pos if p["agent_id"] in vote and p["stance_label"]]
        pick = Counter(vals).most_common(1)[0][0] if vals else None
        cc = None
        if pick:
            cc, _, _, _ = verdict.judge_from_text("numeric", "答案："+str(pick), gold)
        neff, deg = debate.effective_n(pos, [])
        rows.append({"qid": qid, "gold": gold, "M": r["M"], "cold": r["M_coldstart"],
                     "selected": ids, "pick": pick, "correct": cc,
                     "timed_out": sum(1 for p in pos if p["timed_out"]),
                     "n_eff": neff, "n_eff_degraded": deg,
                     "coverage_hit": r["coverage_hit"]})
    st.push_effective(sum(rw["n_eff"] for rw in rows) // max(1, len(rows)))
    nv = sum(1 for rw in rows if rw["pick"] is not None)
    nok = sum(1 for rw in rows if rw["correct"] is True)
    s = caller.stat
    print(f"\n[E3] 可判定 {nv}/{len(rows)} ({nv/len(rows):.0%})  正确 {nok}/{len(rows)} ({nok/len(rows):.1%})")
    print(f"     M={rows[0]['M']} cold={rows[0]['cold']}  calls={s['calls']} "
          f"trunc={s['trunc']} cost=${s['cost']:.6f}")
    print(f"     超时成员总数={sum(rw['timed_out'] for rw in rows)}  "
          f"平均 n_eff={sum(rw['n_eff'] for rw in rows)/len(rows):.2f}")
    p = pathlib.Path(_R(r"runs\e3-run1.json"))
    p.write_text(json.dumps({"rows": rows, "stat": s}, ensure_ascii=False, indent=2), encoding="utf-8")
    print("saved ->", p)
    cli.close()

asyncio.run(main())
