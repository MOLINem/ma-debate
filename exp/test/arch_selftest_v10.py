# -*- coding: utf-8 -*-
"""v10 架构自检：用合成输入验证六条不变式，不调用任何模型。"""
import re, collections, sys

def parse_steps(txt):
    out=[]
    for line in txt.split("\n"):
        m=re.match(r"\s*步\s*(\d+)\s*[\[【]\s*([^\]】]+?)\s*[\]】]\s*(.*)", line)
        if m: out.append({"id":int(m.group(1)),"domain":m.group(2).strip(),"text":m.group(3).strip()})
    return out

def group(steps):
    d=collections.defaultdict(list)
    for s in steps: d[s["domain"]].append(s)
    return d

def math_tokens(s):
    """只取数学片段（含 = * / ^ 或数字）里的标识符与数字，忽略自然语言措辞。"""
    z = re.sub(r"\s+", "", s or "")          # 去空格，否则 "pA = kx" 会被切碎
    segs = re.findall(r"[A-Za-z0-9_.^*=/+\-()]{3,}", z)
    segs = [x for x in segs if (re.search(r"[=*/^]", x) or re.search(r"\d", x))]
    toks = []
    for x in segs:
        toks += re.findall(r"[A-Za-z_][A-Za-z0-9_]*|\d+(?:\.\d+)?", x)
    return sorted(toks)

def parse_fixes(txt):
    return {int(m.group(1)): m.group(2).strip()
            for m in re.finditer(r"步\s*(\d+)\s*修正为[:：]\s*(.+)", txt)}

def valid_fix(sid, fix, steps):
    orig=next((s["text"] for s in steps if s["id"]==sid), "")
    return math_tokens(fix)!=math_tokens(orig)

DRAFT = """步1 [化学] n(CaCO3)=2.00/100=0.0200 mol
步2 [化学] n(HCl)=0.0300 mol，HCl 限量
步3 [化学] n(CO2)=0.0150 mol
步4 [物理] n0=1.013e5*2.00e-3/(8.314*298.15)=0.0817325 mol
步5 [物理] 力平衡 pA=kx
步6 [数学] 二次方程 500x^2+702.6x-37.18=0
答案：35.42 cm"""

V_PHYS_OK   = "步4: 正确\n步5: 正确\n本域结论：无修正"
V_PHYS_BAD  = "步5: 错误 → 步5 修正为：pA=kx+p_atm*A\n本域结论：有修正"
V_NOOP      = "步5: 错误 → 步5 修正为：力平衡 pA=kx\n本域结论：有修正"   # 数值未变
V_WRONGID   = "步9: 错误 → 步9 修正为：pA=kx+p_atm*A"                   # 越界步号
V_CHEM      = "步1: 正确\n步2: 正确\n步3: 正确\n本域结论：无修正"

fails=[]
def chk(name, cond, detail=""):
    print(("  PASS  " if cond else "  FAIL  ")+name+(("   "+detail) if detail and not cond else ""))
    if not cond: fails.append(name)

print("="*78); print("v10 架构自检（合成输入，不调模型）"); print("="*78)

steps = parse_steps(DRAFT)
chk("① 步骤解析", len(steps)==6, f"解析到 {len(steps)} 步（应为 6）")
chk("①b 学科标注完整", all(s["domain"] for s in steps))

g = group(steps)
chk("② 分域分组", set(g.keys())=={"化学","物理","数学"}, f"分组={dict((k,len(v)) for k,v in g.items())}")
chk("②b 组内步号", [s["id"] for s in g["物理"]]==[4,5], f"{[s['id'] for s in g['物理']]}")

# 分域隔离：物理域拿到的是否只有物理步骤 + 他域摘要
mine = g["物理"]; others=[s for s in steps if s["domain"]!="物理"]
chk("③ 分域隔离", all(s["domain"]=="物理" for s in mine) and len(others)==4)

# 修正解析
fx = parse_fixes(V_PHYS_BAD)
chk("④ 修正解析", fx=={5:"pA=kx+p_atm*A"}, str(fx))

# 修正有效性：no-op 应被判无效
chk("⑤ 修正有效性（no-op 被拒）", not valid_fix(5, parse_fixes(V_NOOP)[5], steps))
chk("⑤b 修正有效性（真修正通过）", valid_fix(5, fx[5], steps),
    f"tokens: {math_tokens(fx[5])} vs {math_tokens('力平衡 pA=kx')}")
# ⑤c 只改措辞、公式相同的"修正"必须被判无效
NOOP2 = "弹簧力方向取决于 x 符号；平衡时 pA = kx，即 p = kx/A"
ORIG2 = "弹簧对活塞的力向左，大小为 kx；气体压力向右，平衡时 pA=kx，故 p=kx/A"
chk("⑤c 只改措辞被判无效", not valid_fix(5, NOOP2, [{"id":5,"text":ORIG2}]),
    f"tokens: {math_tokens(NOOP2)} vs {math_tokens(ORIG2)}")

# 越界步号应被过滤
bad_ids = [i for i in parse_fixes(V_WRONGID) if i not in {s["id"] for s in steps}]
chk("⑥ 越界步号被识别", bad_ids==[9], f"{bad_ids}")

# 无修正时不应产生合并
chk("⑦ 无修正→不合并", parse_fixes(V_PHYS_OK)=={} and parse_fixes(V_CHEM)=={})

print("\n" + "="*78)
print(f"  结果: {7+3-len(fails)}/{7+3} 通过" if not fails else f"  失败项: {fails}")
print("="*78)
sys.exit(1 if fails else 0)
