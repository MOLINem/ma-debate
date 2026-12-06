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

def _one(prompt, mt=1600):
    t, us, _ = cli.chat([{"role": "user", "content": prompt}], max_tokens=mt, temperature=0.0)
    return t, int(getattr(us, "completion_tokens", 0) or 0)

async def one(prompt):
    async with sem:
        try:
            return await asyncio.to_thread(_one, prompt)
        except Exception:
            return "", 0

def norm(s, has_choice):
    if s is None: return None
    s=str(s).strip()
    if has_choice: return s.upper()[:1]
    try: return f"{float(s.replace(',','')):.6g}"
    except Exception: return re.sub(r"\s+","",s)

def letter(txt, n, has_choice):
    """统一抽取：优先取“答案：X”，其次按类型回退。"""
    t = (txt or "").strip()
    m0 = re.findall(r"答案[:：]\s*(.+)", t)
    if m0:
        cand = m0[-1].strip()
        if has_choice:
            mm = re.search(r"([A-J])\b", cand.upper())
            if mm: return mm.group(1)
        else:
            mm = re.search(r"-?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?", cand)
            if mm: return mm.group(0)
    if has_choice:
        m = re.findall(r"\b([A-J])\b", t.upper())
        for x in m:
            if "ABCDEFGHIJ".index(x) < n: return x
        return None
    m = re.findall(r"-?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?", t)
    return m[-1] if m else (t[:40] if t else None)

async def do_q(qid):
    q = qs[qid]; gold = q["gold"]
    ch = chs(q); hc = bool(ch); n = len(ch) if ch else 4
    # ---- E2：N=11 自洽 ----
    e2 = await asyncio.gather(*[one(ask_prompt(q)) for _ in range(N_E2)])
    v2 = [letter(t, n, hc) for t, _ in e2]
    v2 = [x for x in v2 if x]
    a2 = collections.Counter(v2).most_common(1)[0][0] if v2 else None
    tok2 = sum(c for _, c in e2)
    # ---- E3：M=3 学科 ----
    qv = project.embed([q["question"]])[0]
    pick = P.pick(qv, M=M_E3, K=30, diffused={}, n_dist=0)
    disc = pick["selected"]
    e3 = await asyncio.gather(*[one(ask_prompt(q, d)) for d in disc])
    v3 = [letter(t, n, hc) for t, _ in e3]
    v3 = [x for x in v3 if x]
    a3 = collections.Counter(v3).most_common(1)[0][0] if v3 else None
    tok3 = sum(c for _, c in e3)
    return {"qid": qid, "cross": bool(ann[qid]["cross"]), "has_choice": hc,
            "e2": a2, "e2_ok": norm(a2,hc) == norm(gold,hc), "tok2": tok2, "n2": len(v2),
            "e3": a3, "e3_ok": norm(a3,hc) == norm(gold,hc), "tok3": tok3, "n3": len(v3),
            "disc": disc}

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
