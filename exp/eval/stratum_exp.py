import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
"""分层效应实验：E2(单模型N=11) vs E3(多学科M=3) 按 cross 分层比较
   预测：cross=True 时 p>0.5；cross=False 时 p<0.5
"""
import asyncio, json, re, sys, pathlib, collections, random
sys.path.insert(0, _ROOT_S)
from core import deepseek, pool, project, extract

ROOT = pathlib.Path(_ROOT_S)
OUT = ROOT/"runs"/"stratum"; OUT.mkdir(parents=True, exist_ok=True)
CKPT = OUT/"per_q.jsonl"
DONE = set()
if CKPT.exists():
    for l in CKPT.open(encoding="utf-8"):
        try: DONE.add(json.loads(l)["qid"])
        except Exception: pass
print(f"已有 {len(DONE)} 条")

qs = {json.loads(l)["qid"]: json.loads(l) for l in (ROOT/"data"/"questions.jsonl").open(encoding="utf-8")}
ann = {}
for fn in ("needed_doors.jsonl", "needed_doors_new.jsonl"):
    for l in (ROOT/"data"/fn).open(encoding="utf-8"):
        r = json.loads(l); ann[r["qid"]] = r
tgt = [q for q in ann if q in qs]
print(f"目标 {len(tgt)} 条（cross={sum(1 for q in tgt if ann[q]['cross'])}），待跑 {len(tgt)-len(DONE)}")

P = pool.DisciplinePool()
N_E2, M_E3 = 1, 3   # E2=单次完整推���（与 v10 草稿同预算）

def chs(q):
    ch=q.get("choices")
    if isinstance(ch,str):
        try: ch=json.loads(ch)
        except Exception: ch=None
    return ch or []

def fmt(q):
    ch=chs(q); L="ABCDEFGHIJ"
    if not ch:
        return q["question"]+"\n\n（本题为填空/计算题，只给数值或最简表达式）"
    return q["question"]+"\n\n"+"\n".join(f"{L[i]}. {c}" for i,c in enumerate(ch))

def ask_prompt(q, persona=None):
    head = (f"你是{persona}领域的专家。\n\n" if persona else "")
    tail = ("\n\n先简短推理，最后一行只写：答案：<字母>" if chs(q)
            else "\n\n先简短推理，最后一行只写：答案：<数值>")
    return head + "下面是题目：\n" + fmt(q) + tail

cli = deepseek.DeepSeekClient()
sem = asyncio.Semaphore(8)

def _one(prompt, mt=1600, attempts=2):
    """C-089：调用失败要留下**结构化**证据，不能只是返回空串。

    旧实现 `except Exception: return "", 0` 把"网络失败"和"模型答了但抽不出答案"
    压成同一个空串，下游只能判 None —— 看起来像"模型不会"，实际是"没调到"。
    现在返回 (text, tokens, ok, error_type, attempts)。
    """
    last = ""
    for k in range(1, attempts + 1):
        try:
            t, us, _ = cli.chat([{"role": "user", "content": prompt}],
                                max_tokens=mt, temperature=0.0)
            tok = int(getattr(us, "completion_tokens", 0) or 0)
            if t is None:
                last = "empty_text"
                continue
            return t, tok, True, "", k
        except Exception as e:
            last = type(e).__name__
    return "", 0, False, last, attempts

async def one(prompt):
    async with sem:
        try:
            return await asyncio.to_thread(_one, prompt)
        except Exception as e:              # to_thread 自身失败（线程池/取消）
            return "", 0, False, type(e).__name__, 0

from core import judge as _J


def letter(txt, n, has_choice):
    """答案抽取的唯一口径在 core/extract.py，此处只做题型分派。

    C-082：旧实现自带一套正则（答案行 -> re.search 首个数字 -> 全文最后一个数字），
    与 E10 那边是两套不同的抽取器，两臂的差异里混进了抽取器差异。
    """
    if has_choice:
        v, _ = extract.extract_choice(txt, n)
        return v
    seg, _ = extract.extract_answer(txt, "symbolic")
    return (seg or "").strip()[:40] or None


async def do_q(qid):
    q = qs[qid]; gold = q["gold"]
    ch = chs(q); hc = bool(ch); n = len(ch) if ch else 4
    # ---- E2：N=11 自洽 ----
    e2 = await asyncio.gather(*[one(ask_prompt(q)) for _ in range(N_E2)])
    v2 = [letter(t, n, hc) for t, *_ in e2]
    v2 = [x for x in v2 if x]
    a2 = collections.Counter(v2).most_common(1)[0][0] if v2 else None
    tok2 = sum(r[1] for r in e2)
    ok2 = sum(1 for r in e2 if r[2])
    err2 = [r[3] for r in e2 if not r[2]]
    # ---- E3：M=3 学科 ----
    qv = project.embed([q["question"]])[0]
    pick = P.pick(qv, M=M_E3, K=30, diffused={}, n_dist=0)
    disc = pick["selected"]
    e3 = await asyncio.gather(*[one(ask_prompt(q, d)) for d in disc])
    v3 = [letter(t, n, hc) for t, *_ in e3]
    v3 = [x for x in v3 if x]
    a3 = collections.Counter(v3).most_common(1)[0][0] if v3 else None
    tok3 = sum(r[1] for r in e3)
    ok3 = sum(1 for r in e3 if r[2])
    err3 = [r[3] for r in e3 if not r[2]]
    # C-089：正确性只在"至少一次调用成功且抽出了答案"时才有意义；
    # 全部调用失败 -> None（不可判），绝不当成答错记进分母。
    ok2v = _J.judge(a2, gold, n_choices=(n if hc else None),
                    answer_type=q.get("answer_type"))[0] if (ok2 and a2) else None
    ok3v = _J.judge(a3, gold, n_choices=(n if hc else None),
                    answer_type=q.get("answer_type"))[0] if (ok3 and a3) else None
    return {"qid": qid, "cross": bool(ann[qid]["cross"]), "has_choice": hc,
            "e2": a2, "e2_ok": ok2v, "tok2": tok2, "n2": len(v2),
            "e3": a3, "e3_ok": ok3v, "tok3": tok3, "n3": len(v3),
            "disc": disc,
            "api": {"e2_ok_calls": ok2, "e2_calls": len(e2), "e2_errors": err2,
                    "e3_ok_calls": ok3, "e3_calls": len(e3), "e3_errors": err3,
                    "attempts": [r[4] for r in (list(e2) + list(e3))]}}

async def main():
    todo = [q for q in tgt if q not in DONE]
    random.seed(7); random.shuffle(todo)
    f = CKPT.open("a", encoding="utf-8")
    done = 0
    for chunk in range(0, len(todo), 40):
        batch = todo[chunk:chunk+40]
        res = await asyncio.gather(*[do_q(q) for q in batch])
        for r in res:
            f.write(json.dumps(r, ensure_ascii=False) + "\n"); f.flush()
        done += len(batch)
        print(f"  进度 {done}/{len(todo)}", flush=True)
    f.close(); cli.close()
    print("DONE")

asyncio.run(main())
