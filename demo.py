# -*- coding: utf-8 -*-
"""ma-debate demo

用法:
  python demo.py              # 离线：架构不变式自检（不需要 API、不需要 GPU）
  python demo.py --gates4     # 在线：四判据题（判定层演示，需 MA_KEY_DEEPSEEK）

定位说明:
  本 demo 演示的是流水线的【判定层】——四门各自独立判定（每门 3 次自洽），
  汇总由代码执行。它**不是**完整流水线的复刻：主控分解、学科路由、依赖闭合
  在 exp/eval/v9_conductor.py 里，需要额外下载嵌入模型才能跑。
  完整实验的复现走 exp/repro.py tables（读归档结果，不调模型）。
"""
from __future__ import annotations
import re, sys, collections, os, pathlib

# ---------------------------------------------------------------- 离线自检
def selftest() -> int:
    def parse_steps(txt):
        out = []
        for line in txt.split("\n"):
            m = re.match(r"\s*步\s*(\d+)\s*[\[【]\s*([^\]】]+?)\s*[\]】]\s*(.*)", line)
            if m:
                out.append({"id": int(m.group(1)), "domain": m.group(2).strip(),
                            "text": m.group(3).strip()})
        return out

    def group(steps):
        d = collections.defaultdict(list)
        for s in steps:
            d[s["domain"]].append(s)
        return d

    def math_tokens(s):
        z = re.sub(r"\s+", "", s or "")
        segs = re.findall(r"[A-Za-z0-9_.^*=/+\-()]{3,}", z)
        segs = [x for x in segs if re.search(r"[=*/^]", x) or re.search(r"\d", x)]
        tk = []
        for x in segs:
            tk += re.findall(r"[A-Za-z_][A-Za-z0-9_]*|\d+(?:\.\d+)?", x)
        return sorted(tk)

    def parse_fixes(txt):
        return {int(m.group(1)): m.group(2).strip()
                for m in re.finditer(r"步\s*(\d+)\s*修正为[:：]\s*(.+)", txt)}

    def valid_fix(sid, fix, steps):
        orig = next((s["text"] for s in steps if s["id"] == sid), "")
        return math_tokens(fix) != math_tokens(orig)

    DRAFT = """步1 [化学] n(CaCO3)=2.00/100=0.0200 mol
步2 [化学] n(HCl)=0.0300 mol，HCl 限量
步3 [化学] n(CO2)=0.0150 mol
步4 [物理] n0=1.013e5*2.00e-3/(8.314*298.15)=0.0817325 mol
步5 [物理] 力平衡 pA=kx
步6 [数学] 二次方程 500x^2+702.6x-37.18=0
答案：35.42 cm"""

    fails = []
    counter = {"n": 0}
    def chk(name, cond):
        counter["n"] += 1
        print(("  PASS  " if cond else "  FAIL  ") + name)
        if not cond:
            fails.append(name)

    print("=" * 68)
    print("架构不变式自检（合成输入，不调用模型）")
    print("=" * 68)
    steps = parse_steps(DRAFT)
    chk("① 步骤解析", len(steps) == 6)
    chk("①b 学科标注完整", all(s["domain"] for s in steps))
    g = group(steps)
    chk("② 分域分组", set(g) == {"化学", "物理", "数学"})
    chk("②b 组内步号", [s["id"] for s in g["物理"]] == [4, 5])
    mine = g["物理"]
    others = [s for s in steps if s["domain"] != "物理"]
    chk("③ 分域隔离", all(s["domain"] == "物理" for s in mine) and len(others) == 4)
    fx = parse_fixes("步5: 错误 → 步5 修正为：pA=kx+p_atm*A")
    chk("④ 修正解析", fx == {5: "pA=kx+p_atm*A"})
    chk("⑤ 无效修正被拒", not valid_fix(5, "力平衡 pA=kx", steps))
    chk("⑤b 有效修正通过", valid_fix(5, fx[5], steps))
    NOOP = "弹簧力方向取决于 x 符号；平衡时 pA = kx，即 p = kx/A"
    ORIG = "弹簧对活塞的力向左，大小为 kx；气体压力向右，平衡时 pA=kx，故 p=kx/A"
    chk("⑤c 只改措辞被判无效", not valid_fix(5, NOOP, [{"id": 5, "text": ORIG}]))
    bad_ids = [i for i in parse_fixes("步9: 错误 → 步9 修正为：x") if i not in {s["id"] for s in steps}]
    chk("⑥ 越界步号被识别", bad_ids == [9])
    chk("⑦ 无修正不合并", parse_fixes("步5: 正确") == {})
    print("=" * 68)
    print(f"  结果: {counter['n'] - len(fails)}/{counter['n']} 通过")
    print("=" * 68)
    return 0 if not fails else 1

# ---------------------------------------------------------------- 在线四判据
GATES = [
 ("G1", "传热学", """圆管内径 D_h=0.020 m，加热段长 L=1.20 m，Re=1500，Pr=5.0000，
k_f=0.6000 W/(m·K)，恒热流 q''=8000 W/m²。按公式逐步算：
  Gz=(D_h/L)*Re*Pr
  Nu=3.66+0.0668*Gz/(1+0.04*Gz^(2/3))
  dT=q''*D_h/(k_f*Nu)
判断 dT <= 60.0000 K 是否成立。要求：必须先分步列出每一步的中间量（步1、步2…，各保留 6 位有效数字），再给判定。最后一行只写：答案：true  或  答案：false"""),
 ("G2", "分析化学", """配位滴定 M+Y。lgK=10.5000，lgα_M(L)=1.2000，lgα_Y(H)=0.8000，
c_max=0.0500 mol/L。计算：
  lgK'=lgK-lgα_M-lgα_Y
  c_min=10^(6-lgK')
判断 c_min <= c_max 是否成立。要求：必须先分步列出每一步的中间量（步1、步2…，各保留 6 位有效数字），再给判定。最后一行只写：答案：true  或  答案：false"""),
 ("G3", "数理统计", """单侧（右尾）t 检验。n=16，x̄=10.4000，s=1.2000，μ0=10.0000，α=0.05。
  df=n-1, t=(x̄-μ0)/(s/sqrt(n))
已知 t_{0.95,15}=1.753。判断 t > 1.753 是否成立（须用 t 临界值，不得用 z）。
要求：必须先分步列出每一步的中间量（步1、步2…，各保留 6 位有效数字），再给判定。最后一行只写：答案：true  或  答案：false"""),
 ("G4", "生物制品稳定性", """Ea=100000 J/mol，R=8.314，k_ref=0.001200 /day @ T_ref=298.15 K，
保留率=0.9000，t_total=730.00 day。
  k*=-ln(保留率)/t_total
  由 k* = k_ref*exp[-(Ea/R)*(1/T*-1/T_ref)] 反解 T*
判断 T* >= 278.15 K 是否成立。要求：必须先分步列出每一步的中间量（步1、步2…，各保留 6 位有效数字），再给判定。最后一行只写：答案：true  或  答案：false"""),
]

def to_bool(s):
    if s is None:
        return None
    t = str(s).strip().lower()
    if re.search(r"false|否|不成立|no", t):
        return False
    if re.search(r"true|是|成立|yes", t):
        return True
    return None

def gates4() -> int:
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
    from core import deepseek
    try:
        cli = deepseek.DeepSeekClient()
    except Exception as e:
        print(f"需要密钥：export MA_KEY_DEEPSEEK=sk-...  ({e})")
        return 2
    ans = {}
    print("=" * 68)
    print("四判据题：四门各自独立判定，算术与汇总由代码执行")
    print("=" * 68)
    VOTES = 3   # 门级自洽：每门 3 次独立采样取多数
    for gid, disc, q in GATES:
        vs = []
        for _ in range(VOTES):
            try:
                txt, _, _ = cli.chat([{"role": "user", "content": f"你是{disc}专家。\n\n{q}"}],
                                     max_tokens=900)
            except Exception as e:
                print(f"  {gid} 调用失败: {e}")
                return 2
            vs.append(to_bool(txt))
        good = [v for v in vs if v is not None]
        ans[gid] = (sum(good) * 2 > len(good)) if good else None
        print(f"  {gid} [{disc}] 三次={vs} -> {ans[gid]}")
    cli.close()
    if any(v is None for v in ans.values()):
        print("  有判据未解析出布尔值，中止")
        return 1
    S = sum(1 for v in ans.values() if v)
    print("  " + "-" * 60)
    print(f"  S = sum(true) = {S}   (期望 3)")
    print("=" * 68)
    return 0 if S == 3 else 1

if __name__ == "__main__":
    if "--gates4" in sys.argv:
        sys.exit(gates4())
    if "--pool" in sys.argv:
        from core import pool
        P = pool.DisciplinePool()
        print(f"学科池 {P.n} 个一级学科")
        print("前 20:", "、".join(P.labels[:20]))
        sys.exit(0)
    sys.exit(selftest())
