import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
"""用 deepseek 给 MMMU 纯文本题标注「实际需要的学科」（多标签）。
   与被测的 BGE+MLP 路由（embedding 信号）来源不同，减少自证。
"""
import asyncio, json, os, sys, pathlib, collections
sys.path.insert(0, _ROOT_S)
from core import deepseek

SRC = pathlib.Path(_R(r"data\mmmu_text.jsonl"))
OUT = pathlib.Path(_R(r"data\mmmu_needed.jsonl"))
rows = [json.loads(l) for l in SRC.open(encoding="utf-8")][:240]
SUBJECTS = sorted({r["surface_subject"] for r in rows}) if len({r["surface_subject"] for r in rows}) > 1 else []
ALL30 = ["Accounting","Agriculture","Architecture_and_Engineering","Art","Art_Theory",
 "Basic_Medical_Science","Biology","Chemistry","Clinical_Medicine","Computer_Science",
 "Design","Diagnostics_and_Laboratory_Medicine","Economics","Electronics","Energy_and_Power",
 "Engineering","Finance","Geography","History","Literature","Manage","Marketing","Materials",
 "Math","Mechanical_Engineering","Music","Pharmacy","Physics","Psychology","Public_Health","Sociology"]
listing = "\n".join(f"- {s}" for s in ALL30)
print(f"待标注 {len(rows)} 题")

cli = deepseek.DeepSeekClient()
sem = asyncio.Semaphore(8)
STAT = collections.Counter()

def prompt(r):
    return (f"下面是一道被标注为「{r['surface_subject']}」的题目。\n\n"
            f"题目：{r['question'][:600]}\n\n"
            f"请判断：要正确解答这道题，实际需要调用下列哪些学科的知识？（可多选，1–3 个）\n"
            f"候选学科：\n{listing}\n\n"
            f"注意：若确实只需要表面对应的学科，就只写它本身。\n"
            f"第一行只写：学科：<学科名>、<学科名>\n第二行用一句话说明理由。")

def call(text):
    t, us, _ = cli.chat([{"role": "user", "content": text}], max_tokens=200)
    return t, us.prompt_tokens, us.completion_tokens

async def one(r):
    async with sem:
        try:
            return await asyncio.to_thread(call, prompt(r))
        except Exception as e:
            STAT[f"err_{type(e).__name__}"] += 1
            return None

def parse_needed(txt):
    for line in (txt or "").split("\n")[:4]:
        s = line.strip().lstrip("-• ")
        if s.startswith("学科"):
            body = s.split("：", 1)[-1] if "：" in s else s.split(":", 1)[-1]
            return [x.strip() for x in body.replace("、", ",").split(",") if x.strip()]
    return []

async def main():
    outs = await asyncio.gather(*[one(r) for r in rows])
    with OUT.open("w", encoding="utf-8") as f:
        for r, o in zip(rows, outs):
            need, reason = [], ""
            if o:
                need = [x for x in parse_needed(o[0]) if x in ALL30]
                reason = (o[0] or "").split("\n", 1)[-1][:120]
                STAT["calls"] += 1
                STAT["tok_in"] += o[1]; STAT["tok_out"] += o[2]
            rec = dict(r)
            rec["needed_subjects"] = need
            rec["needed_same_as_surface"] = bool(need) and set(need) <= {r["surface_subject"]}
            rec["label_reason"] = reason
            rec["labeler"] = "deepseek-flash(thinking=off)"
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            STAT["ok"] += bool(need)
    cli.close()
    print(f"标注完成 {STAT['ok']}/{len(rows)}  calls={STAT['calls']} "
          f"tok_in={STAT['tok_in']} tok_out={STAT['tok_out']}")
    if STAT["err_ValueError"]: print("  err ValueError", STAT["err_ValueError"])
    out = [json.loads(l) for l in OUT.open(encoding="utf-8")]
    cross = [r for r in out if r["needed_subjects"] and not r["needed_same_as_surface"]]
    print(f"  「需要表面学科之外」的题：{len(cross)}/{len(out)} = {len(cross)/max(len(out),1):.1%}")
    c = collections.Counter(x for r in out for x in r["needed_subjects"])
    print("  被需要的学科 top10:", dict(c.most_common(10)))

asyncio.run(main())
