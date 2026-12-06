import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
"""E3 = v10（草稿 -> 分域校验 -> 合并），在选择题上跑，与已存的 E2 结果配对"""
import asyncio, json, re, sys, pathlib, collections
sys.path.insert(0, _ROOT_S)
from core import deepseek

ROOT = pathlib.Path(_ROOT_S)
OUT = ROOT/"runs"/"stratum"; OUT.mkdir(parents=True, exist_ok=True)
CK = OUT/"v10_arm.jsonl"
DONE = set()
if CK.exists():
    for l in CK.open(encoding="utf-8"):
        try: DONE.add(json.loads(l)["qid"])
        except Exception: pass

qs = {json.loads(l)["qid"]: json.loads(l) for l in (ROOT/"data"/"questions.jsonl").open(encoding="utf-8")}
ann = {}
for fn in ("needed_doors.jsonl","needed_doors_new.jsonl"):
    for l in (ROOT/"data"/fn).open(encoding="utf-8"):
        r=json.loads(l); ann[r["qid"]]=r
tgt=[q for q in ann if q in qs]
LIMIT = int(sys.argv[1]) if len(sys.argv)>1 else 20
todo=[q for q in tgt if q not in DONE][:LIMIT]
print(f"目标 {len(tgt)}，本轮 {len(todo)}")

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

S1 = """你是解题起草者。给出完整推导，每步一行并标注学科。

格式：
步k [学科] 内容
答案：<字母>

规则：学科 ∈ {化学,物理,数学,生物,统计,经济,法规,语义}；每步只做一件事。"""
S2 = """你是{domain}专家。只审标注为{domain}的步骤，不评价其他学科。
三层检查：L1 算术 / L2 定义 / L3 完备性（是否遗漏本学科必须考虑的项）
输出：步k: 正确  或  步k: 错误 → 步k 修正为：<必须与原式不同>
只输出上述格式。"""
S3 = """下面是草稿与各域修正。按修正重算，给出最终答案。
先输出一行：已应用修正：<步号或 无>
最后一行只写：答案：<字母>"""

cli=deepseek.DeepSeekClient(); sem=asyncio.Semaphore(6)
def _c(p,mt): 
    t,us,_=cli.chat([{"role":"user","content":p}],max_tokens=mt); return t
async def call(p,mt):
    async with sem:
        try: return await asyncio.to_thread(_c,p,mt)
        except Exception: return ""

def steps_of(txt):
    out=[]
    for line in txt.split("\n"):
        m=re.match(r"\s*步\s*(\d+)\s*[\[【]\s*([^\]】]+?)\s*[\]】]\s*(.*)",line)
        if m: out.append({"id":int(m.group(1)),"domain":m.group(2).strip(),"text":m.group(3).strip()})
    return out
def ans_of(txt):
    if not txt: return None
    m=re.findall(r"答案[:：]\s*([A-J])\b", txt.upper())
    if m: return m[-1]
    m2=re.findall(r"答案[:：]\s*(.+)", txt)
    return m2[-1].strip()[:40] if m2 else None

def norm(s, has_choice):
    if s is None: return None
    s=str(s).strip()
    if has_choice: return s.upper()[:1]
    try: return f"{float(s.replace(',','')):.6g}"
    except Exception: return re.sub(r"\s+","",s)
def mtok(s):
    z=re.sub(r"\s+","",s or "")
    segs=[x for x in re.findall(r"[A-Za-z0-9_.^*=/+\-()]{3,}",z) if (re.search(r"[=*/^]",x) or re.search(r"\d",x))]
    tk=[]
    for x in segs: tk+=re.findall(r"[A-Za-z_][A-Za-z0-9_]*|\d+(?:\.\d+)?",x)
    return sorted(tk)

async def do(qid):
    q=qs[qid]; gold=q["gold"]; body=fmt(q)
    draft=await call("题目：\n"+body+"\n\n"+S1, 1600)
    st=steps_of(draft); a0=ans_of(draft)
    if st:
        g=collections.defaultdict(list)
        for s in st: g[s["domain"]].append(s)
        async def ver(dom,ss):
            mine="\n".join(f"步{s['id']}: {s['text']}" for s in ss)
            ids=", ".join(str(s["id"]) for s in ss)
            return dom, await call("题目：\n"+body+"\n\n待审步骤：\n"+mine+
                f"\n\n【只允许用这些步号】：{ids}\n\n"+S2.format(domain=dom), 900)
        rs=await asyncio.gather(*[ver(d,ss) for d,ss in g.items()])
        fixes={}
        for dom,txt in rs:
            for m in re.finditer(r"步\s*(\d+)\s*修正为[:：]\s*(.+)", txt or ""):
                sid=int(m.group(1)); fix=m.group(2).strip()
                orig=next((s["text"] for s in st if s["id"]==sid),"")
                if sid in [s["id"] for s in st] and mtok(fix)!=mtok(orig):
                    fixes[sid]=fix
        if fixes:
            inj="\n".join(f"步{k} 修正为：{v}" for k,v in fixes.items())
            merged=await call(S3+"\n\n题目：\n"+body+"\n\n原草稿：\n"+draft+"\n\n修正：\n"+inj, 1600)
            a1=ans_of(merged) or a0
        else:
            a1=a0
    else:
        a1=a0
    hc = bool(chs(q))
    return {"qid":qid,"cross":bool(ann[qid]["cross"]),"gold":gold,"e10":a1,
            "e10_ok":norm(a1,hc)==norm(gold,hc),"draft_ans":a0,
            "nfix":len(fixes) if st else 0,"nsteps":len(st)}

async def main():
    f=CK.open("a",encoding="utf-8")
    for i in range(0,len(todo),10):
        b=todo[i:i+10]
        for r in await asyncio.gather(*[do(q) for q in b]):
            f.write(json.dumps(r,ensure_ascii=False)+"\n"); f.flush()
        print(f"  {min(i+10,len(todo))}/{len(todo)}",flush=True)
    f.close(); cli.close(); print("DONE")
asyncio.run(main())
