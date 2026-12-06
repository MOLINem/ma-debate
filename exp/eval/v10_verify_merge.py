import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
"""v10：草稿 -> 分域校验 -> 合并修正
   与 v7（整题投票）、v9（分解分答）都不同：先有一份连贯草稿，各域专家只审自己那一段。
"""
import asyncio, json, re, sys, pathlib, collections
sys.path.insert(0, _ROOT_S)
from core import deepseek

Q = pathlib.Path(sys.argv[1]).read_text(encoding="utf-8")
GOLD = sys.argv[2] if len(sys.argv) > 2 else None
OUT = pathlib.Path(_R(r"runs\v10")); OUT.mkdir(parents=True, exist_ok=True)

S1 = """你是解题起草者。给出完整推导，每步一行并标注学科。

格式：
步k [学科] 内容（含算式与数值）
答案：<数值> <单位>

规则：
1. 学科 ∈ {化学, 物理, 数学, 生物, 统计, 经济, 法规, 语义}
2. 每个中间量至少 6 位有效数字
3. 末位按题目精度四舍五入，不截断
4. 每步只做一件事
"""

S2 = """你是{domain}专家。只审标注为{domain}的步骤，不评价其他学科。

三层检查：
L1 算术：数值算错没有
L2 定义：概念、单位、符号用错没有
L3 完备性：有没有遗漏本学科必须考虑的项、力、效应、边界条件

输出：
步k: 正确
步k: 错误 → 步k 修正为：<含缺失项的式子，必须与原式不同>

规则：
1. 措辞不严谨但数值与公式正确 → 判"正确"，不报错
2. 修正必须改变数值，否则视为未修正
3. 只输出上述两行格式，不加解释
"""

S3 = """下面是推导草稿与各领域专家的修正。按修正重算全部下游步骤。

规则：
1. 修正优先于草稿
2. 按内容定位到对应步骤，不依赖步号
3. 中间量保持至少 6 位有效数字
4. 输出完整推导与最终答案

格式：步k 内容
答案：<数值> <单位>
"""

DRAFT_P = S1 + "\n题目：\n---\n" + Q + "\n---"
VERIFY_P = S2
MERGE_P = S3
cli = deepseek.DeepSeekClient()
def call(p, mt=1800):
    t, us, _ = cli.chat([{"role":"user","content":p}], max_tokens=mt)
    return t

def parse_steps(txt):
    out = []
    for line in txt.split("\n"):
        m = re.match(r"\s*步\s*(\d+)\s*[\[【]\s*([^\]】]+?)\s*[\]】]\s*(.*)", line)
        if m:
            out.append({"id": int(m.group(1)), "domain": m.group(2).strip(), "text": m.group(3).strip()})
    return out

async def main():
    print("="*84); print("【1】草稿"); print("="*84)
    draft = await asyncio.to_thread(call, DRAFT_P, 2200)
    steps = parse_steps(draft)
    if not steps:
        print("  草稿未按格式输出，原文："); print(draft[:800]); cli.close(); return
    for s in steps:
        print(f"  步{s['id']} [{s['domain']}] {s['text'][:100]}")
    print(f"  步骤数 {len(steps)}")
    m = re.findall(r"答案[:：]\s*([-\d.]+)", draft)
    draft_ans = m[-1] if m else None
    print(f"  草稿答案 = {draft_ans}")

    print("\n" + "="*84); print("【2】分域校验（各专家只审自己那段）"); print("="*84)
    by_dom = collections.defaultdict(list)
    for s in steps:
        by_dom[s["domain"]].append(s)

    async def verify(dom, ss):
        mine = "\n".join(f"步{s['id']}: {s['text']}" for s in ss)
        others = "\n".join(f"步{s['id']} [{s['domain']}]: {s['text'][:90]}"
                           for s in steps if s["domain"] != dom)
        ids = ", ".join(str(s["id"]) for s in ss)
        p = ("题目：\n---\n" + Q + "\n---\n\n待审步骤：\n" + mine +
             "\n\n其他学科步骤（仅理解衔接，不要评价）：\n" + (others or "（无）") +
             f"\n\n【你只允许使用这些步号】：{ids}。不得出现其他步号。" +
             "\n\n" + VERIFY_P.format(domain=dom))
        return dom, await asyncio.to_thread(call, p, 1500)

    res = await asyncio.gather(*[verify(d, ss) for d, ss in by_dom.items()])
    fixes = {}
    for dom, txt in res:
        print(f"\n  --- {dom} ---")
        print("  " + txt.strip()[:700].replace("\n", "\n  "))
        for m2 in re.finditer(r"步\s*(\d+)\s*修正为[:：]\s*(.+)", txt):
            fixes[int(m2.group(1))] = m2.group(2).strip()
    # ---- 校验：修正必须真的改变数值，否则重问该域 ----
    def nums(s):
        """符号级指纹：只取数学片段里的标识符与数字，忽略自然语言措辞。
        只比数字会误判（pA=kx -> pA=kx+p_atm*A 没有数字变化）。"""
        z = re.sub(r"\s+", "", s or "")
        segs = re.findall(r"[A-Za-z0-9_.^*=/+\-()]{3,}", z)
        segs = [x for x in segs if (re.search(r"[=*/^]", x) or re.search(r"\d", x))]
        toks = []
        for x in segs:
            toks += re.findall(r"[A-Za-z_][A-Za-z0-9_]*|\d+(?:\.\d+)?", x)
        return sorted(toks)

    bad = []
    for sid, fix in list(fixes.items()):
        orig = next((s["text"] for s in steps if s["id"] == sid), "")
        if nums(fix) == nums(orig):
            bad.append(sid)
    if bad:
        print(f"  [修正校验] 步 {bad} 的\"修正\"与原步骤数值相同，等于没改 -> 重问对应域")
        for sid in bad:
            dom = next((s["domain"] for s in steps if s["id"] == sid), None)
            if dom is None: continue
            orig = next((s["text"] for s in steps if s["id"] == sid), "")
            again = await asyncio.to_thread(call,
                VERIFY_P.format(domain=dom) + "\n待审步骤：\n" + f"步{sid}: {orig}" +
                f"\n\n【你上一次的修正没有改变任何数值】你写的\"修正为\"与原步骤是同一个式子。"
                f"这说明你没有真正指出缺了什么。请回答：作为{dom}推导，这一步**漏掉了哪个必须考虑的项**？"
                f"给出**含该缺失项的正确式子**，且必须与原式不同。", 900)
            print(f"    [{dom}] 重问结果: " + again.strip()[-400:].replace("\n"," "))
            m4 = re.findall(r"步\s*" + str(sid) + r"\s*修正为[:：]\s*(.+)", again)
            if m4:
                fixes[sid] = m4[-1].strip()

    print(f"\n  收到修正 {len(fixes)} 条: {list(fixes.keys())}")

    print("\n" + "="*84); print("【3】合并修正并重算"); print("="*84)
    if not fixes:
        print("  无修正 -> 采用草稿")
        final = draft_ans
    else:
        inj = "\n".join(f"步{k} 的正确内容：{v}" for k, v in fixes.items())
        merge_p = (MERGE_P + "\n题目：\n" + Q + "\n\n原草稿：\n" + draft +
                   "\n\n专家修正：\n" + inj +
                   "\n\n【额外要求】在最终答案之前，必须先输出一行：\n"
                   "已应用修正：<你实际改动了的步号，顿号分隔；一个都没用则写 无>\n"
                   "并在对应步骤处标出 [已修正]。")
        merged = await asyncio.to_thread(call, merge_p, 2200)
        applied = set()
        mm = re.search(r"已应用修正[:：]\s*(.+)", merged)
        if mm:
            applied = set(int(x) for x in re.findall(r"\d+", mm.group(1)))
        need = set(fixes.keys())
        if need - applied:
            print(f"  [合并校验] 修正 {sorted(need-applied)} 未被应用 -> 重问一次")
            merged2 = await asyncio.to_thread(call,
                merge_p + f"\n\n【你上一次声称应用的修正为 {sorted(applied) or '无'}，"
                f"但必须应用的是 {sorted(need)}。请务必应用 {sorted(need-applied)} 并在"
                f"对应步骤标记 [已修正]。】", 2200)
            mm2 = re.search(r"已应用修正[:：]\s*(.+)", merged2)
            a2 = set(int(x) for x in re.findall(r"\d+", mm2.group(1))) if mm2 else set()
            if len(need - a2) < len(need - applied):
                merged, applied = merged2, a2
            print(f"  [合并校验] 重问后应用 {sorted(applied)}")
        print("  " + merged.strip()[-700:].replace("\n", "\n  "))
        m3 = re.findall(r"答案[:：]\s*([-\d.]+)", merged)
        final = m3[-1] if m3 else None

    print("\n" + "="*84)
    print(f"  草稿={draft_ans}  修正后={final}" + (f"   gold={GOLD}   {'✓' if str(final)==str(GOLD) else '✗'}" if GOLD else ""))
    print("="*84)
    (OUT/"result.json").write_text(json.dumps(
        {"steps": steps, "draft_answer": draft_ans, "fixes": fixes, "final": final, "gold": GOLD},
        ensure_ascii=False, indent=1), encoding="utf-8")
    cli.close()

asyncio.run(main())
