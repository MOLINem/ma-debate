import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
"""在本题库上叠加「实际需要学科」标注层（门类级，多标签），构造 表面≠实际 子集。"""
import asyncio, json, sys, pathlib, collections, random
sys.path.insert(0, _ROOT_S)
from core import deepseek
from data.taxonomy import ancestors
from data.mtl_data import CEVAL_MAP, MMLUPRO_MAP, MATH500_MAP

ROOT = pathlib.Path(_ROOT_S)
DOORS = ["哲学","经济学","法学","教育学","文学","历史学","理学","工学","农学","医学","管理学","艺术学","交叉学科"]
listing = "、".join(DOORS)

rows = [json.loads(l) for l in open(ROOT/"data"/"questions.jsonl", encoding="utf-8")]
def surface(q):
    src = q["source"]; m = q.get("meta") or {}
    t = None
    if src == "ceval": t = CEVAL_MAP.get(m.get("subject_key"))
    elif src == "mmlupro": t = MMLUPRO_MAP.get(m.get("category")) or MMLUPRO_MAP.get(m.get("src"))
    elif src == "math500": t = MATH500_MAP.get(str(m.get("level"))) or "数学"
    elif src == "theoremqa": t = None
    if not t: return None
    a = ancestors(t)
    return a[-1] if a else t

cand = []
for q in rows:
    s = surface(q)
    if s in DOORS:
        cand.append((q, s))
# 跳过已标注的
done = set()
prev = pathlib.Path(_R(r"data\needed_doors.jsonl"))
if prev.exists():
    done = {json.loads(l)["qid"] for l in prev.open(encoding="utf-8")}
    print(f"已标注 {len(done)} 条，本次续标")
cand = [(q, s) for q, s in cand if q["qid"] not in done]
random.seed(20260603); random.shuffle(cand)
TARGET = int(__import__("os").environ.get("MA_N", "400"))
SEL = cand[:TARGET]
print(f"抽样 {len(SEL)} 题（表面门类已知），门类分布 {dict(collections.Counter(s for _, s in SEL))}")

cli = deepseek.DeepSeekClient()
sem = asyncio.Semaphore(8)
STAT = collections.Counter()

def prompt(q, s):
    return (f"一道题被标注为「{s}」。\n\n题目：{q['question'][:500]}\n\n"
            f"请判断：正确解答这道题，实际需要调用下列哪些学科门类的知识？可多选（1–3 个）。\n"
            f"可选门类：{listing}\n\n"
            f"注意：如果确实只需表面门类，就只写它自己。不要为了显得跨学科而多写。\n"
            f"第一行只写：门类：<名>、<名>\n第二行一句话理由。")

def call(t):
    x, us, _ = cli.chat([{"role":"user","content":t}], max_tokens=180)
    return x, us.prompt_tokens, us.completion_tokens

async def one(q, s):
    async with sem:
        try: return await asyncio.to_thread(call, prompt(q, s))
        except Exception as e:
            STAT["err_"+type(e).__name__] += 1; return None

def parse(x):
    for line in (x or "").split("\n")[:4]:
        s = line.strip()
        if s.startswith("门类"):
            body = s.split("：",1)[-1] if "：" in s else s.split(":",1)[-1]
            return [t.strip() for t in body.replace("；","、").replace(",","、").split("、") if t.strip()]
    return []

async def main():
    outs = await asyncio.gather(*[one(q, s) for q, s in SEL])
    out = ROOT/"data"/"needed_doors_new.jsonl"
    with out.open("w", encoding="utf-8") as f:
        for (q, s), o in zip(SEL, outs):
            need = []
            if o:
                need = [x for x in parse(o[0]) if x in DOORS]
                STAT["calls"] += 1; STAT["tok"] += o[1] + o[2]
            f.write(json.dumps({"qid": q["qid"], "source": q["source"],
                                "surface_door": s, "needed_doors": need,
                                "cross": bool(need) and not set(need) <= {s},
                                "labeler": "deepseek-flash(thinking=off)"},
                               ensure_ascii=False) + "\n")
            STAT["ok"] += bool(need)
    cli.close()
    rec = [json.loads(l) for l in out.open(encoding="utf-8")]
    cross = [r for r in rec if r["cross"]]
    print(f"\n标注成功 {STAT['ok']}/{len(rec)}；token {STAT['tok']}")
    print(f"「需要表面门类之外」的题：{len(cross)}/{len(rec)} = {len(cross)/max(len(rec),1):.1%}")
    print(f"  跨门类题的表面分布 {dict(collections.Counter(r['surface_door'] for r in cross))}")
    add = collections.Counter(d for r in cross for d in r["needed_doors"] if d != r["surface_door"])
    print(f"  被额外需要的门类 top8: {dict(add.most_common(8))}")
    json.dump({"n": len(rec), "n_cross": len(cross)},
              open(ROOT/"runs"/"needed_doors_stat.json","w",encoding="utf-8"), ensure_ascii=False)

asyncio.run(main())
