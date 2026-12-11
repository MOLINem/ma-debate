import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
"""v9：LLM Conductor 自主分解 + 依赖声明闭合检测 + 盲合成
   关键设计：合成器只看到 {gate: value}，看不到原题，无法重新推导。
   用法：python v9_conductor.py <题目文件> <gold>
"""
import asyncio, json, re, sys, pathlib, math
sys.path.insert(0, _ROOT_S)
from core import deepseek, pool, project

PROB_PATH = sys.argv[1] if len(sys.argv) > 1 else _R(r"data\design_final_q.md")
GOLD = sys.argv[2] if len(sys.argv) > 2 else None
RUN = pathlib.Path(_R(r"runs\v9_conductor")); RUN.mkdir(parents=True, exist_ok=True)
Q = pathlib.Path(PROB_PATH).read_text(encoding="utf-8")

cli = deepseek.DeepSeekClient()
def chat(p, mt=1500, temp=0.0):
    t, us, _ = cli.chat([{"role":"user","content":p}], max_tokens=mt, temperature=temp)
    return t

# ---------- 1. Conductor 自主分解 ----------
POOL_LABELS = __import__("json").loads(
    (pathlib.Path(_R(r"models\gate-mtl\_poollabels.json")).read_text(encoding="utf-8"))) \
    if (pathlib.Path(_R(r"models\gate-mtl\_poollabels.json")).exists()) else []

PLAN_PROMPT = """你是多学科任务的主控（Conductor）。请把下面这道题拆成 2–4 个**可分别独立作答**的子问题。

【硬性规则，违反即失败】
R1. 每个子问题**只能使用题面已给的常数**，**不得依赖任何其他子问题的输出**。
    凡需要"先用甲的结果再算乙"的，不要拆成两门；把它写进 combine 规则。
R2. 计数、求和、取整、阈值比较这类**纯算术聚合**，不要拆成子问题，写进 combine 规则。
R3. 每个子问题的 discipline **必须从下面的清单里原样选一个**（不得自造，如"传热学"请选"物理学"）：
DISCIPLINES
R4. 每个子问题只要求一个产出：true/false、或一个数值（写明单位与保留位数）。
R7. 若某个子问题是"是否存在/能否达到"型判断，请把它改写成**构造式**：
    「请构造一个具体方案并验证它满足全部条件；若不存在，请给出不可能的理由」。
R5. combine 规则必须写成**逐行的机械步骤**，只用 G1,G2,... 表示中间值，并写明取整方向。

R6. 若 combine 需要用到题面里的**数据表或数据列表**（如一组数值），
    请把该数据**原样完整抄进 data_for_combine 字段**（合成器看不到原题，只能靠这个字段）。

严格输出 JSON，不要多余文字：
{"gates":[{"id":"G1","discipline":"<清单中的名字>","question":"<完整子问题，含全部常数与公式>","answer_type":"bool|number","unit":"<单位或空>"}],
 "data_for_combine":"<合成所需的原始数据表/列表，原样抄写；没有则写 无>",
 "combine":"<逐行步骤>"}

题目如下：
---
""" + Q + "\n---"

def parse_json(txt):
    m = re.search(r"\{.*\}", txt, re.S)
    if not m: return None
    try: return json.loads(m.group(0))
    except Exception: return None

# ---------- 2. 依赖闭合 ----------
GATE_PROMPT = """你是{discipline}专家。只回答下面这一个子问题，不要解其他部分。

子问题：
{question}

【强制要求】
S1. 必须**分步列出每一个中间量的数值**（保留 4 位小数），每步一行，格式为 "步k: 名称 = 数值 单位"。
    禁止跳过中间量直接给结论。
S2. 若子问题是"是否存在/能否达到"这类判断，**必须给出一个具体构造或反例**（逐条列出），
    再由构造得出结论；不得只凭直觉回答是/否。
S3. 最后三行必须依次是：
答案：<{atype} 对应格式>
依赖：<本结论依赖的其他学科名，顿号分隔；无则写 无>
依据：<不超过 40 字>
"""

CLOSURE_PROMPT = """主控任务：判断下列各学科的"依赖声明"是否已被现有顾问团覆盖。

顾问团成员学科：{members}
各成员声明的依赖：
{deps}

请找出：哪些被依赖的学科**不在**顾问团成员里（即未被闭合）。
严格输出 JSON：{{"unclosed":["<学科名>", ...]}}  若全部闭合则输出 {{"unclosed":[]}}"""

# ---------- 3. 盲合成 ----------
COMBINE_PROMPT = """你是合成器。你**看不到原题**，只能使用下面已算出的中间值**和给定的数据表**。
请严格按给定的合成规则算出最终答案。

各子问题产出：
{values}

数据表（原样提供，可直接使用）：
{data}

合成规则：
{rule}

要求：只做套用与算术，不得重新推导任何中间值。

【强制格式】必须包含两行：
代入：<把每个中间量都用具体数字替换后的纯数值算式，只含数字与 + - * / ( ) 与取整符号>= <该式结果>
最终答案：<数值或整数>

代入行示例：代入：25.000 + 0.568 + 0.012 * 1 + 6 = 31.580
注意：**每一个**中间量的数值都必须出现在代入行里；漏掉任何一个都算失败。"""


NEG_PAT = r"(不存在|不能|不可行|不可|不可能|不满足|不成立|无法|否|false|no)"
POS_PAT = r"(存在|是|能|可以|可行|可能|满足|成立|true|yes)"

def to_bool(a):
    """把各种措辞归一到 True/False；先判否定再判肯定。"""
    if a is None:
        return None
    s = str(a).strip().lower()
    if re.search(NEG_PAT, s):
        return False
    if re.search(POS_PAT, s):
        return True
    return None


COMPILE_PROMPT = """把下面的合成规则编译成**一行 Python 表达式**。

各门变量名：{varnames}（对应关系见下）
{varmap}

合成规则：
{rule}

限制（违反即无效）：
K1 只能使用：变量名、数字、+ - * / ** ( )、以及 floor(...) 和 ceil(...)。
K2 不得使用任何其他函数、不得赋值、不得写 import。
K3 表达式的值就是最终答案。
K4 只输出这一行表达式，不要任何其它字符、不要代码块标记。

表达式：
"""

def compile_and_eval(expr, env):
    e = expr.strip().strip("`").strip()
    e = re.sub(r"^python\s*", "", e, flags=re.I)
    e = e.split("\n")[0].strip()
    if not re.fullmatch(r"[0-9a-zA-Z_.+\-*/()\s,]*", e):
        return None, "含非法字符"
    try:
        v = eval(e, {"__builtins__": {}, "floor": math.floor, "ceil": math.ceil}, dict(env))
        return v, e
    except Exception as ex:
        return None, f"{type(ex).__name__}: {ex}"

def call(p, mt=1500, temp=0.0):
    return chat(p, mt, temp)

async def main():
    P0 = pool.DisciplinePool()
    (pathlib.Path(_R(r"models\gate-mtl\_poollabels.json"))).write_text(
        json.dumps(P0.labels, ensure_ascii=False), encoding="utf-8")
    global PLAN_PROMPT
    PLAN_PROMPT = PLAN_PROMPT.replace("DISCIPLINES", "、".join(P0.labels))
    print("="*92); print("【1】Conductor 分解"); print("="*92)
    plan = None
    cache = RUN / "plan.json"
    if cache.exists() and "--replan" not in sys.argv:
        plan = json.loads(cache.read_text(encoding="utf-8"))
        print("  [复用已冻结的 plan]")
    for attempt in range(3 if plan is None else 0):
        raw = await asyncio.to_thread(call, PLAN_PROMPT, 2000)
        plan = parse_json(raw)
        if plan and plan.get("gates"): break
        print(f"  第{attempt+1}次解析失败，重试…")
    if not plan:
        print("  分解失败，退出"); return
    # ---- 引用完整性校验：combine 必须引用全部 gate，且不得引用不存在的 gate ----
    def check_combine(pl):
        ids = [g["id"] for g in pl.get("gates", [])]
        comb = pl.get("combine", "") or ""
        missing = [i for i in ids if not re.search(r"\b" + re.escape(i) + r"\b", comb)]
        # 中间步标签（G5.. 大于最大 gate 号）是合法的，不算幽灵
        maxg = max([int(i[1:]) for i in ids] or [0])
        phantom = [x for x in set(re.findall(r"\bG(\d+)\b", comb))
                   if int(x) <= maxg and ("G" + x) not in ids]
        return missing, phantom

    for fix in range(3):
        missing, phantom = check_combine(plan)
        if not missing and not phantom:
            print("  [引用完整性] combine 覆盖全部 gate ✓")
            break
        print(f"  [引用完整性] 缺失={missing} 幽灵={phantom} -> 要求重写 combine（第{fix+1}次）")
        fixp = (PLAN_PROMPT + "\n\n【上一次的 combine 违反了引用完整性】\n" + plan.get("combine", "") +
                f"\n缺失的 gate：{missing}；不存在的 gate：{phantom}\n"
                "请重写 combine，确保**每一个 gate 都恰好被引用至少一次**，且不得引用不存在的 gate。"
                "只输出完整 JSON。")
        raw2 = await asyncio.to_thread(call, fixp, 2000)
        pl2 = parse_json(raw2)
        if pl2 and pl2.get("gates"):
            plan = pl2
    else:
        missing, phantom = check_combine(plan)
        print(f"  [警告] 3 次重写后仍不完整：缺失={missing} 幽灵={phantom}")

    cache.write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8")
    for g in plan["gates"]:
        print(f"  {g['id']} [{g['discipline']}] {g['answer_type']:8s} {g['question'][:70]}…")
    print(f"  数据表: {str(plan.get('data_for_combine','无'))[:120]}")
    print(f"  合成规则: {plan['combine'][:200]}")

    print("\n" + "="*92); print("【2】学科路由（池内匹配）"); print("="*92)
    P = pool.DisciplinePool()
    assign = {}
    for g in plan["gates"]:
        v = project.embed([g["discipline"]])[0]
        s = v @ P.E.T
        j = int(s.argmax())
        assign[g["id"]] = P.labels[j]
        print(f"  {g['id']}: 声明[{g['discipline']}] -> 池内[{P.labels[j]}]  sim={s[j]:.3f}")

    print("\n" + "="*92); print("【3】分工执行"); print("="*92)
    async def one_ask(g, disc):
        pr = GATE_PROMPT.format(discipline=disc, question=g["question"], atype=g["answer_type"])
        return await asyncio.to_thread(call, pr, 1400)

    def parse_ans(g, txt):
        m = re.search(r"答案[:：]\s*(.+?)(?:\n|$)", txt)
        return m.group(1).strip() if m else None

    async def run_gate(g):
        outs = await asyncio.gather(*[one_ask(g, assign[g["id"]]) for _ in range(5)])
        ans = [parse_ans(g, o) for o in outs]
        if g["answer_type"] == "bool":
            norm = [x for x in (to_bool(a) for a in ans) if x is not None]
            if not norm:
                return g["id"], outs[-1], None
            maj = sum(norm) * 2 > len(norm)
            pick = None
            for o in outs:
                if to_bool(parse_ans(g, o)) is maj:
                    pick = o; break
            return g["id"], (pick or outs[-1]), maj
        else:
            nums = []
            for a in ans:
                if a is None: continue
                mm = re.search(r"-?\d+(?:\.\d+)?", a)
                if mm: nums.append(float(mm.group(0)))
            if not nums:
                return g["id"], outs[-1], None
            nums.sort()
            med = nums[len(nums)//2]
            pick = None
            for o in outs:
                a = parse_ans(g, o); mm = re.search(r"-?\d+(?:\.\d+)?", a or "")
                if mm and abs(float(mm.group(0)) - med) < 1e-9:
                    pick = o; break
            return g["id"], (pick or outs[-1]), med

    outs = await asyncio.gather(*[run_gate(g) for g in plan["gates"]])
    raw_g = {i: txt for i, txt, _ in outs}
    parsed = {i: pv for i, _, pv in outs}
    vals, deps = {}, {}
    for g in plan["gates"]:
        t = raw_g[g["id"]]
        m = re.search(r"答案[:：]\s*(.+?)(?:\n|$)", t)
        if isinstance(parsed.get(g["id"]), bool):
            vals[g["id"]] = "true" if parsed[g["id"]] else "false"
        elif isinstance(parsed.get(g["id"]), float):
            vals[g["id"]] = f"{parsed[g['id']]:g}"
        else:
            vals[g["id"]] = m.group(1).strip() if m else None
        m2 = re.search(r"依赖[:：]\s*(.+?)(?:\n|$)", t)
        d = m2.group(1).strip() if m2 else "无"
        deps[g["id"]] = [] if d in ("无", "") else [x.strip() for x in d.replace("，","、").split("、") if x.strip()]
        print(f"  {g['id']} [{assign[g['id']]}]: 答案={vals[g['id']]}  依赖={deps[g['id']]}")

    print("\n" + "="*92); print("【4】依赖闭合检测"); print("="*92)
    members = sorted(set(assign.values()))
    dd = "\n".join(f"- {assign[k]}: {v}" for k, v in deps.items())
    clos_raw = await asyncio.to_thread(call, CLOSURE_PROMPT.format(members=members, deps=dd), 600)
    cj = parse_json(clos_raw) or {"unclosed": []}
    unclosed = [x for x in cj.get("unclosed", []) if x]
    print(f"  顾问团: {members}")
    print(f"  未闭合: {unclosed}")

    if unclosed:
        print("\n  -> 定向拉入：用被依赖学科重问对应门")
        for g in plan["gates"]:
            hit = [u for u in deps[g["id"]] if u in unclosed]
            if not hit: continue
            u = hit[0]
            v = project.embed([u])[0]; s = v @ P.E.T; lab = P.labels[int(s.argmax())]
            outs2 = await asyncio.gather(*[one_ask(g, lab) for _ in range(5)])
            ans2 = [parse_ans(g, o) for o in outs2]
            if g["answer_type"] == "bool":
                norm = [x for x in (to_bool(a) for a in ans2) if x is not None]
                newv = (sum(norm) * 2 > len(norm)) if norm else None
            else:
                nums = []
                for a in ans2:
                    mm = re.search(r"-?\d+(?:\.\d+)?", a or "")
                    if mm: nums.append(float(mm.group(0)))
                nums.sort(); newv = nums[len(nums)//2] if nums else None
            old = vals[g["id"]]
            print(f"    {g['id']}: [{assign[g['id']]}]={old} -> [{lab}]={newv}   (依赖 {u})")
            vals[g["id"]] = str(newv)

    print("\n" + "="*92); print("【5】盲合成（看不到原题）"); print("="*92)
    vtxt = "\n".join(f"- {k}: {v}" for k, v in vals.items())
    # ---- 优先路径：LLM 只编译规则，代码执行算术 ----
    varmap = "\n".join(f"  g{i+1} = {k} = {v}" for i, (k, v) in enumerate(vals.items()))
    varnames = ", ".join(f"g{i+1}" for i in range(len(vals)))
    def to_num(v):
        """bool -> 1/0；支持科学计数法；其余取第一个完整浮点数。"""
        s = str(v).strip()
        low = s.lower()
        if low in ("true", "是", "yes"): return 1.0
        if low in ("false", "否", "no"): return 0.0
        m = re.search(r"-?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?", s)
        return float(m.group(0)) if m else 0.0

    env = {}
    for i, (k, v) in enumerate(vals.items()):
        env[f"g{i+1}"] = to_num(v)
    expr_raw = await asyncio.to_thread(call,
        COMPILE_PROMPT.format(varnames=varnames, varmap=varmap, rule=plan["combine"]), 500)
    val, info = compile_and_eval(expr_raw, env)
    # 变量覆盖检查：每个 gate 必须真的进入算式
    for _fix in range(3):
        if val is None:
            break
        used = set(re.findall(r"\bg(\d+)\b", str(info)))
        unused = [f"g{i+1}" for i in range(len(vals)) if str(i+1) not in used]
        if not unused:
            break
        print(f"  [变量覆盖] 漏用 {unused}（值 {[env[u] for u in unused]}）-> 要求重编译")
        expr_raw = await asyncio.to_thread(call,
            COMPILE_PROMPT.format(varnames=varnames, varmap=varmap, rule=plan["combine"]) +
            f"\n\n【上一次的表达式漏用了变量】{unused}。规则要求每一个 gate 的值都必须进入算式，"
            f"包括 {unused}（数值 {[env[u] for u in unused]}）。请重写，务必使用全部变量。", 500)
        val, info = compile_and_eval(expr_raw, env)
    print(f"  编译: {info if val is not None else expr_raw.strip()[:120]}")
    if val is not None:
        final_c = str(int(val)) if abs(val - round(val)) < 1e-9 else f"{val:g}"
        print(f"  代码执行结果 = {final_c}")
    else:
        final_c = None

    # 合成也做 5 次多数表决（设计里"多次确认"的要求）
    cprompt = COMBINE_PROMPT.format(values=vtxt, data=plan.get("data_for_combine", "无"),
                                    rule=plan["combine"])
    gate_vals = []
    for k, v in vals.items():
        try:
            gate_vals.append(float(re.sub(r"[^0-9.\-]", "", str(v))))
        except Exception:
            pass

    def subst_line(txt):
        m = re.search(r"代入[:：]\s*(.+)", txt)
        return m.group(1) if m else ""

    def subst_ok(txt):
        line = subst_line(txt)
        if not line:
            return False, "无代入行"
        nums = [float(x) for x in re.findall(r"-?\d+(?:\.\d+)?", line)]
        miss = []
        for gv in gate_vals:
            if not any(abs(n - gv) < 1e-6 for n in nums):
                miss.append(gv)
        return (not miss), f"缺数值{miss}"

    couts = []
    for attempt in range(3):
        batch = await asyncio.gather(*[asyncio.to_thread(call, cprompt, 1600) for _ in range(5)])
        couts = list(batch)
        bad = []
        for co in couts:
            ok, why = subst_ok(co)
            if not ok:
                bad.append(why)
        if not bad:
            break
        cprompt = cprompt + f"\n\n【上一次输出未通过校验】{bad[0]}。请务必在代入行里写出每一个中间量的数值。"
        print(f"  [代入校验] 未通过({bad[0]})，重问第{attempt+1}次")

    picks = []
    for co in couts:
        mm = re.findall(r"最终答案[:：]\s*([-\d.]+)", co)
        picks.append(mm[-1] if mm else None)
    from collections import Counter
    cnt = Counter([p for p in picks if p is not None])
    final = cnt.most_common(1)[0][0] if cnt else None
    print(f"  合并 5 次的答案: {picks}  -> 多数 = {final}")
    # 打印票数最多的那次的过程
    best = None
    for co in couts:
        mm = re.findall(r"最终答案[:：]\s*([-\d.]+)", co)
        if mm and mm[-1] == final:
            best = co; break
    if best:
        print("  " + best.strip()[-420:].replace("\n", "\n  "))
    fin_raw = best or couts[0]

    # C-083：下面会用代码结果覆盖 final，若此时不留底，"final_llm" 存的就是
    # 代码算出来的值，不是原始 LLM 合成值。
    final_llm_raw = final

    # ---- 代码执行优先于 LLM 算术 ----
    if final_c is not None:
        if str(final) != str(final_c):
            print(f"  [分歧] LLM 合成={final}  代码执行={final_c}  -> 采用代码结果")
        else:
            print(f"  [一致] LLM 与代码均为 {final_c}")
        final = final_c
    else:
        print("  [降级] 编译失败，采用 LLM 合成结果")

    print("\n" + "="*92)
    print(f"  框架输出 = {final}" + (f"   gold = {GOLD}   {'✓' if str(final)==str(GOLD) else '✗'}" if GOLD else ""))
    print("="*92)
    json.dump({"plan": plan, "assign": assign, "vals": vals, "deps": deps,
               "unclosed": unclosed, "final": final, "final_llm": final_llm_raw, "final_code": final_c, "gold": GOLD,
               "raw": raw_g, "combine_raw": fin_raw},
              open(RUN/"result.json","w",encoding="utf-8"), ensure_ascii=False, indent=1)
    cli.close()

asyncio.run(main())
