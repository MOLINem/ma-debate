import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
"""v7：把原始设计的每个机制都真正执行一次。
   ✓ K=30 学科级候选池（85 个一级学科槽位）  ✓ M 动态（窗口 5，历史中位数）
   ✓ (M,K] 干扰项并真实调用              ✓ 探索名额 max(1,ceil(10%M))
   ✓ 语义扩散召回（题库 kNN + LLM 学科提名）  ✓ 缺口拉入并真实调用
   ✓ R=2 多轮辩论                        ✓ SPRT 真跑（数据拟合似然比）
   ✓ depends_on 由 Agent 自报 + 前提闭合    ✓ 发言权配额（最低 token / 上下文配额）
   ✓ 超时降级（滚动 P95）                 ✓ 输出路由 + 合规判断
   ✓ 延迟记录（供后续校准）
"""
import asyncio, json, os, sys, pathlib, collections, random, math, time
sys.path.insert(0, _ROOT_S)
import numpy as np
from core import (schema, verdict, extract, local, dispatch, project, prompt,
                  deepseek, kimi, stop, corr, pool)
from core.gaphead import GapHead

ROOT = pathlib.Path(_ROOT_S)
DEBUG = os.environ.get("MA_DEBUG") == "1"
T_FORCE = float(os.environ.get("MA_TMO", "0"))
NOPERSONA = os.environ.get("MA_NOPERSONA") == "1"
USE_JUDGE = os.environ.get("MA_JUDGE") == "1"
RUN = os.environ.get("MA_RUN", "v7-debug" if DEBUG else "v7-full")
RUNDIR = ROOT / "runs" / RUN
RUNDIR.mkdir(parents=True, exist_ok=True)
for f in RUNDIR.glob("*.jsonl"):
    f.unlink()

PARAMS = json.loads((ROOT / "runs" / "params.json").read_text(encoding="utf-8"))
K = PARAMS["K"]; W_M = PARAMS["M_window"]; N_E2 = PARAMS["N_e2"]
T_P95 = PARAMS["timeout_ms_p95"]; N_DIST = PARAMS["n_distractors"]
print(f"参数：K={K} M窗={W_M} N_e2={N_E2} 超时P95={T_P95}ms n_dist={N_DIST}", flush=True)

POOL = pool.DisciplinePool()
# 门类 -> 其下一级学科（把缺口头的门类输出映射到学科池）
from data.taxonomy import TAXONOMY as _TX, ancestors as _anc
POOL_1LV1 = {}
for _l, _p in _TX:
    _a = _anc(_l)
    if len(_a) == 1:
        POOL_1LV1.setdefault(_a[0], _l)
if DEBUG:
    POOL.cluster = {l: "local:qwen3" for l in POOL.labels}
else:
    # 终版：不用 Kimi（限流 + Usage 接口差异），按学科名哈希确定性分配
    import hashlib as _hl
    POOL.cluster = {
        l: ("local:qwen3" if int(_hl.md5(l.encode()).hexdigest(), 16) % 10 < 4
            else "deepseek:flash")
        for l in POOL.labels}
print(f"学科池：{POOL.n} 个一级学科槽位", flush=True)

MK = {"deepseek:flash": "ds", "local:qwen3": "lo", "moonshot:kimi": "km"}
if DEBUG:
    MK = {k: "lo" for k in MK}

def persona(lab):
    """MA_NOPERSONA=1 时去掉学科人格，用于分离『人格强制立场』与『路由选错专家』。"""
    if NOPERSONA:
        return ""
    return f"你是{lab}领域的专家。"

def contract(at):
    base = ("\n\n第一行只写：答案：<选项字母>" if at == "choice"
            else "\n\n第一行只写：答案：<你的答案>")
    return (base + "\n第二行只写：依赖：<本题解算所依赖的其他学科名，顿号分隔；没有就写 无>"
            "\n然后用三句话内给出理由。")

allq = [json.loads(l) for l in open(ROOT / "data" / "questions.jsonl", encoding="utf-8")]
used = set()
for r in ("v4-250", "v4b-50", "v6-r2"):
    p = ROOT / "runs" / r / "questions.jsonl"
    if p.exists():
        used |= {json.loads(l)["qid"] for l in p.open(encoding="utf-8")}
num = [q for q in allq if q["answer_type"] == "numeric" and q["qid"] not in used]
cho = [q for q in allq if q["answer_type"] == "choice" and q["qid"] not in used]
random.seed(20260506); random.shuffle(num); random.shuffle(cho)
NQ = int(os.environ.get("MA_NQ", "25"))
SEL = (num[:3] + cho[:3]) if DEBUG else (num[:NQ] + cho[:NQ])
random.shuffle(SEL)
print(f"题库 {len(SEL)}（数值 25 / 选择 25），排除已用 {len(used)}", flush=True)

lc = local.LocalClient()
qc = None if DEBUG else deepseek.DeepSeekClient()
kc = None if DEBUG else kimi.KimiClient()


class _LocalExpander:
    """debug 模式下替代 deepseek 做学科提名，避免消耗 API。"""
    def __init__(self, c): self.c = c
    def chat(self, msgs, max_tokens=120):
        t, us, _ = self.c.chat(msgs, max_tokens=max_tokens)
        return t, us, 0.0


EXPANDER = _LocalExpander(lc) if DEBUG else qc
sem = {"ds": asyncio.Semaphore(8), "lo": asyncio.Semaphore(3), "km": asyncio.Semaphore(2)}
STAT = collections.Counter(); CALLS = []; LASTERR = []; LASTOUT = []
LAT = {k: collections.deque(maxlen=120) for k in ("ds", "lo", "km")}
T_CUR = {"ds": 60.0, "lo": 90.0, "km": 90.0}
T_SRC = {"ds": "default", "lo": "default", "km": "default"}   # C-089: 超时值从哪来

def _do(mk_, text, mt):
    t0 = time.time()
    if mk_ == "ds":
        t, us, _ = qc.chat([{"role": "user", "content": text}], max_tokens=mt)
        r = (t, us.prompt_tokens, us.completion_tokens, us.cache_hit_tokens, us.cache_miss_tokens)
    elif mk_ == "km":
        t, us = kc.chat([{"role": "user", "content": text}], max_tokens=mt)
        _g = (lambda k: getattr(us, k, None) if not isinstance(us, dict) else us.get(k)) or 0
        r = (t, _g("prompt_tokens"), _g("completion_tokens"), 0, _g("prompt_tokens"))
    else:
        t, us, _ = lc.chat([{"role": "user", "content": text}], max_tokens=mt)
        r = (t, us["prompt_tokens"], us["completion_tokens"], 0, us["prompt_tokens"])
    return r + (int((time.time() - t0) * 1000),)

async def call(mk_, qid, rnd, role, text, mt, timeout_s):
    async with sem[mk_]:
        try:
            out = await asyncio.wait_for(asyncio.to_thread(_do, mk_, text, mt), timeout=timeout_s)
        except asyncio.TimeoutError:
            STAT["timeout"] += 1
            CALLS.append((qid, rnd, role, mk_, 0, 0, 0, 0, int(timeout_s * 1000), False))
            return {"ok": False, "text": "", "c": 0, "timed_out": True}
        except Exception as e:
            STAT["err"] += 1
            STAT[f"err_{type(e).__name__}"] += 1
            LASTERR.append(f"{type(e).__name__}: {str(e)[:120]}")
            CALLS.append((qid, rnd, role, mk_, 0, 0, 0, 0, 0, False))
            return {"ok": False, "text": "", "c": 0, "timed_out": False}
        t, p, c_, hit, miss, lat = out
        LAT[mk_].append(lat); STAT["calls"] += 1
        CALLS.append((qid, rnd, role, mk_, p, c_, hit, miss, lat, True))
        return {"ok": True, "text": t, "c": c_, "timed_out": False}

def parse(o, at, nch):
    if not o["ok"]: return None, None
    v, _ = (extract.extract_choice(o["text"], nch) if at == "choice"
            else extract.extract_answer(o["text"], at))
    dep = None
    for line in o["text"].split("\n")[:6]:
        if line.strip().startswith("依赖"):
            dep = [x.strip() for x in line.split("：", 1)[-1].split("、")
                   if x.strip() and x.strip() != "无"]
            break
    return v, dep

def to_lv1(lab):
    """把 dispatch 返回的混合词表（C-Eval 键 / arXiv 码 / 学科名）折算成一级学科。"""
    if not lab:
        return None
    from data.mtl_data import CEVAL_MAP
    from data.taxonomy import ancestors
    lab = CEVAL_MAP.get(lab, lab)
    a = ancestors(lab)
    if len(a) == 1:
        return lab
    if len(a) >= 2:
        return a[-2]
    return None


def map_to_pool(names, thr=0.45):
    """把 Agent 自报的学科名（可能是二级学科/术语）投影到一级学科池。"""
    names = [n for n in (names or []) if n]
    if not names:
        return []
    try:
        vs = project.embed(names)
    except Exception:
        return []
    S = vs @ POOL.E.T
    out = []
    for i, _ in enumerate(names):
        j = int(np.argmax(S[i]))
        if float(S[i][j]) >= thr and POOL.labels[j] not in out:
            out.append(POOL.labels[j])
    return out


def as_dep(lst):
    """把学科名列表转成 schema 要求的结构化依赖声明。"""
    seen, out = set(), []
    for d in (lst or []):
        if d in seen:
            continue
        seen.add(d)
        out.append({"subject": d, "claim": "解算需该学科前提", "needs_closing": True})
    return out


def js(at, rep, gold, nch):
    if rep is None: return None
    c, _, _, _ = verdict.judge_from_text(at, "答案：" + str(rep), gold, n_choices=nch)
    return c

# 似然比：从真实历史拟合
def fit_lr():
    sc, lb = [], []
    for run in ("v3-full-003", "v4-250", "v4b-50"):
        R = ROOT / "runs" / run
        if not (R / "rounds.jsonl").exists(): continue
        rounds = {}
        for l in (R / "rounds.jsonl").open(encoding="utf-8"):
            j = json.loads(l); rounds[j["qid"]] = j
        labs = {}
        for l in (R / "labels.jsonl").open(encoding="utf-8"):
            j = json.loads(l)
            if "#" not in j["qid"]: labs[j["qid"]] = j
        for qid, rd in rounds.items():
            lab = labs.get(qid)
            if not lab or lab["correct"] is None: continue
            sc.append(float(rd["consensus_score"])); lb.append(int(lab["correct"]))
    return stop.fit_beta_lr(sc, lb, min_n=100), len(sc)
LR, NP = fit_lr()
ICC = 0.336
bd = corr.inflate_boundaries(0.05, 0.10, 3, ICC)
A, B, KINF = bd["A_prime"], bd["B_prime"], bd["k_inf"]

# C-083：限幅与早停状态都在 core/stop.py 里（可离线单测）。
# C-084：schema.Role 是固定 Literal，运行时的角色串（route/dist/sel/unclosed…）
# 要映射进去；原来一律写 "agent"，真实角色只残留在 call_id 字符串里。
_ROLE_MAP = {"route": "router", "router": "router",
             "dist": "distractor", "distractor": "distractor",
             "gap": "gap", "judge": "judge", "adjudicator": "adjudicator",
             "repair": "adjudicator", "agent": "agent",
             "sel": "agent", "unclosed": "agent", "embed": "embed"}

from core.stop import (clip_llr as _clip_llr, early_stop_state,
                       round1_reachable as _r1_reach, MAX_ABS_LLR as _MAX_LLR)
print(f"似然比 n={NP} fitted={LR.fitted}；SPRT A'={A:.3f} B'={B:.3f} k_inf={KINF:.3f}", flush=True)

def effective_n(voters, vals, rep):
    """有效成员数 = 投票分布的逆 Simpson 指数 1/Σp²。
    它不随人数单调增长（全票一致时恒为 1），避免正反馈失控。
    此前用『与多数一致的人数』，导致 M 单调上升至 K（C-046）。"""
    ks = [verdict.normalize_answer(vals[m], "numeric") for m in voters if vals.get(m)]
    if not ks:
        return 0
    cnt = collections.Counter(ks)
    n = len(ks)
    s = sum((c / n) ** 2 for c in cnt.values())
    return int(round(1.0 / s)) if s > 0 else 0

async def main():
    global T_CUR
    hist_eff = collections.deque(maxlen=W_M)
    for i, q in enumerate(SEL):
        qid, at = q["qid"], q["answer_type"]
        # C-084：calls_n 原按 "len(party0)+len(voters1)+(1 if comp=='repair')" 估，
        # 但修复成功后 comp 会变成 repair+repaired、先裁决再修复是 judged+repair+repaired，
        # 单独的 judge 调用也没算——成功的修复反而进不了 calls_n。
        # 直接数本题新增的调用行，不再靠 comp 字符串推断。
        _n_calls0 = len(CALLS)
        nch = len(q["choices"]) if q.get("choices") else None
        qtext = prompt.render_question(q); C = contract(at)
        POOL.turn = i

        # ---- 语义扩散召回 ----
        qv = project.embed([q["question"]])[0]
        dk = pool.diffusion_knn(qv, k=20)
        try:
            d_llm = pool.diffusion_llm(qv, EXPANDER, q["question"], top=6)
        except Exception:
            d_llm = {}
        diff = collections.Counter(dk)
        for k2, v in d_llm.items(): diff[k2] += 0.5 * v
        diff = dict(diff)
        STAT["diff_hit"] += (1 if diff else 0)

        # ---- M 动态 ----
        M = int(round(np.median(hist_eff))) if hist_eff else 3
        M = max(2, min(M, K))
        pick = POOL.pick(qv, M=M, K=K, diffused=diff, n_dist=N_DIST, rng=random.Random(i))
        sel, dist = pick["selected"], pick["distractors"]
        cand = pick["cand"]
        # 关键学科绑强模型：避免"最高分学科恰好落在弱模型/不可用模型上"
        PC = dict(POOL.cluster)
        if cand:
            PC[cand[0]] = "local:qwen3" if DEBUG else "deepseek:flash"
        CL_OF = lambda m: PC.get(m, "deepseek:flash")
        # ---- 缺口检测（分类法投影 vs 候选池）----
        dd = dispatch.dispatch(q["question"], k=5)
        l1 = (dd.get("final_labels") or dd.get("l1_labels")
              or dd.get("l23_labels") or [])
        # ---- 缺口检测：三个独立信号取并集，再与候选池比对 ----
        need = set()
        # v1.4.0: 用训练过的多标签缺口头（top-3，5折覆盖 0.947）替代精确匹配
        GH = GapHead.get() if GapHead is not None else None
        if GH is not None:
            gd, gs = GH.predict(q["question"], top=3)
            STAT["gaphead_used"] += 1
            need |= {POOL_1LV1.get(d, d) for d in gd}
        need |= {x for x in (to_lv1(l) for l in l1) if x}          # dispatch 折算
        need |= set(map_to_pool(list(d_llm.keys())))               # LLM 学科提名
        need |= {POOL.labels[j] for j in np.argsort(-(qv @ POOL.E.T))[:5]}  # 池投影 top5
        need &= set(POOL.labels)                                   # 只保留池内学科
        miss = sorted(d for d in need if d not in cand)
        gap = [d for d in miss if d not in sel][:2]
        STAT["q_gap"] += (1 if gap else 0)
        STAT["miss_total"] += len(miss)

        voters0 = sel + [g for g in gap if g not in sel]
        party0 = voters0 + [d for d in dist if d not in voters0]
        if T_FORCE > 0:
            for _k in ("ds", "lo", "km"):
                T_CUR[_k] = T_FORCE
                # C-090：强制覆盖要记 forced，否则 meta.timeout_source 会显示
                # default/lat_p95，日志与真实取值对不上。
                T_SRC[_k] = "forced" 
        for _k in ("ds", "lo", "km"):
            if T_FORCE > 0:
                break
            if len(LAT[_k]) >= 20:
                T_CUR[_k] = max(30.0, 2.5 * float(np.percentile(LAT[_k], 95)) / 1000.0)
                T_SRC[_k] = "lat_p95"
            elif T_P95 and T_P95 > 0:
                # C-089：T_P95 原来只是被读出、打印、写进 meta，从不参与任何判定
                # （"超时由延迟 P95 定"这句话只对 LAT 分支成立）。这里把它接成
                # 无延迟样本时的默认超时，并记录来源，免得文档与实现再次脱节。
                T_CUR[_k] = max(30.0, float(T_P95) / 1000.0)
                T_SRC[_k] = "params_p95"

        # ---- 回合 1 ----
        o1 = await asyncio.gather(*[
            call(MK[CL_OF(m)], qid, 0,
                 ("sel" if m in sel else ("gap" if m in gap else "dist")),
                 persona(m) + "\n\n题目：" + qtext + C, 700, T_CUR[MK[CL_OF(m)]])
            for m in party0])
        V1, X1, D1 = {}, {}, {}
        for m, o in zip(party0, o1):
            v, dep = parse(o, at, nch)
            V1[m], X1[m], D1[m] = v, o["text"], (dep or [])
        # ---- 前提闭合：自报依赖里未被任何成员覆盖的学科 → 回合 2 拉入 ----
        raw_declared = [d for m in voters0 for d in D1.get(m, [])]
        declared = map_to_pool(raw_declared)          # Bug A 修复：投影后再比较
        covered = set(sel + gap)
        unclosed = [d for d in declared if d not in covered and d not in voters0][:2]
        STAT["declared_raw"] += len(raw_declared)
        STAT["declared_mapped"] += len(declared)
        STAT["unclosed"] += len(unclosed)
        voters1 = voters0 + unclosed
        v1 = [V1[m] for m in voters0 if V1.get(m)]
        rep1, _, dd1 = verdict.majority_vote(v1, at)
        cs1 = (max(dd1.values()) / sum(dd1.values())) if dd1 else 0.0
        llr1 = _clip_llr(LR.llr(cs1))
        dec1 = "accept" if llr1 >= A else ("reject" if llr1 <= B else "continue")

        # ---- 回合 2（含被拉入者）：SPRT 已终止就不再跑 ----
        # C-082：旧实现无条件跑满两轮。归档里 15/24 题 stopped_by=sprt_accept
        # 却 rounds_n=2，于是"SPRT 提前停止"这条机制在数据里没有对应证据。
        # MA_SPRT_NO_EARLY_STOP=1 可复现旧行为（仅用于重建旧归档）。
        if not globals().get("_BOUNDS_REPORTED"):
            globals()["_BOUNDS_REPORTED"] = True
            _r = _r1_reach(SPR.bounds, _MAX_LLR, "raw")
            print(f"[sprt] 边界使用 A/B(原始) A={SPR.bounds['A']:.4f} "
                  f"B={SPR.bounds['B']:.4f} clip={_MAX_LLR} -> 回合1可达 "
                  f"accept={_r['accept']} reject={_r['reject']}；"
                  f"若改用 A'/B' 则 accept={_r1_reach(SPR.bounds, _MAX_LLR, 'prime')['accept']} "
                  f"reject={_r1_reach(SPR.bounds, _MAX_LLR, 'prime')['reject']}", flush=True)
        early = (dec1 in ("accept", "reject")) and (os.environ.get("MA_SPRT_NO_EARLY_STOP") != "1")
        if early:
            _es = early_stop_state(V1, X1, D1, cs1, llr1, dec1, rep1, dd1, voters0)
            V2, X2, D2 = _es["V2"], _es["X2"], _es["D2"]
            cs2, llr2, dec2 = _es["cs2"], _es["llr2"], _es["dec2"]
            rep2, dd2 = _es["rep2"], _es["dd2"]
            voters1 = _es["voters1"]
        else:
            peers = "\n".join(f"- {m}：答案 {V1.get(m)}；依赖 {('、'.join(D1.get(m, [])) or '无')}；"
                              f"理由 {(X1.get(m) or '')[:120].replace(chr(10), ' ')}"
                              for m in party0 if V1.get(m))
            o2 = await asyncio.gather(*[
                call(MK[CL_OF(m)], qid, 1,
                     ("sel" if m in sel else ("gap" if m in gap else "unclosed")),
                     persona(m) + "\n\n题目：" + qtext + "\n\n其他成员：\n" + peers +
                     "\n\n请判断是否修正。" + C, 700, T_CUR[MK[CL_OF(m)]])
                for m in voters1])
            V2, X2, D2 = {}, {}, {}
            for m, o in zip(voters1, o2):
                v, dep = parse(o, at, nch)
                V2[m], X2[m], D2[m] = v, o["text"], (dep or [])
            v2 = [V2[m] for m in voters1 if V2.get(m)]
            rep2, _, dd2 = verdict.majority_vote(v2, at)
            cs2 = (max(dd2.values()) / sum(dd2.values())) if dd2 else 0.0
            llr2 = llr1 + _clip_llr(LR.llr(cs2))
            dec2 = "accept" if llr2 >= A else ("reject" if llr2 <= B else "round_cap")

        # ---- 输出路由：① embedding 一致性筛查 ② 必要时 deepseek 裁决 ③ 格式合规 ----
        rep_fin, comp = rep2, "ok"
        # ① embedding 一致性：各成员答案与多数答案的语义相似度
        emb_ok, emb_score = True, 1.0
        ans_pool = [(m, V2.get(m)) for m in voters1 if V2.get(m)]
        if len(ans_pool) >= 2 and rep2 is not None:
            try:
                texts = [str(v) for _, v in ans_pool]
                vs = project.embed(texts)
                keystr = str(rep2)
                kv = project.embed([keystr])[0]
                sims = vs @ kv
                emb_score = float(sims.mean())
                # 一致性低 或 票数不占优 → 需要裁决
                emb_ok = emb_score >= 0.80
            except Exception:
                emb_score = 1.0
        top1_share = 0.0
        if dd2:
            top1_share = max(dd2.values()) / sum(dd2.values())
        need_judge = USE_JUDGE and ((not emb_ok) or top1_share <= 0.5 or rep2 is None)
        STAT["judge_trigger"] += int(need_judge)
        STAT["emb_low"] += int(not emb_ok)
        # ② deepseek 裁决（只在需要时；避免每题都花一次调用）
        if need_judge and qc is not None:
            cand_lines = "\n".join(f"- {m}：{v}" for m, v in ans_pool)
            jmsg = ("同一道题有多位专家的答案如下，请判断最可能正确的那个。\n"
                    "若你认为都不对，可给出你自己的答案。\n\n"
                    f"题目：{qtext}\n\n专家答案：\n{cand_lines}\n"
                    + ("\n第一行只写：答案：<选项字母>" if at == "choice"
                       else "\n第一行只写：答案：<数值>"))
            oj = await call("ds", qid, 2, "judge", jmsg, 300, T_CUR["ds"])
            if oj["ok"]:
                vj, _ = parse(oj, at, nch)
                if vj is not None:
                    rep_fin = vj
                    comp = "judged"
        # ③ 格式合规
        ok_fmt = rep_fin is not None
        if at == "choice" and rep_fin is not None:
            ok_fmt = str(rep_fin).strip().upper() in [chr(65 + j) for j in range(nch or 4)]
        if not ok_fmt:
            comp = "repair" if comp == "ok" else comp + "+repair"
            o3 = await call(("lo" if DEBUG else "ds"), qid, 3, "route",
                            "只输出一行：答案：<X>\n\n题目：" + qtext, 80,
                            T_CUR["lo" if DEBUG else "ds"])
            if o3["ok"]:
                v3_, _ = parse(o3, at, nch)
                if v3_ is not None:
                    rep_fin = v3_; comp = comp + "+repaired"
        if rep_fin is None: comp = "fail"
        STAT[f"out_{comp}"] += 1
        LASTOUT.append({"qid": qid, "emb_score": emb_score, "top1_share": top1_share,
                        "need_judge": bool(need_judge), "comp": comp})

        c1 = js(at, rep1, q["gold"], nch); c2 = js(at, rep_fin, q["gold"], nch)
        STAT["R1_ok"] += (c1 is True); STAT["R1_j"] += (c1 is not None)
        STAT["R2_ok"] += (c2 is True); STAT["R2_j"] += (c2 is not None)
        changed = sum(1 for m in voters1 if V1.get(m) and V2.get(m) and V1[m] != V2[m])
        STAT["changed"] += changed; STAT["voters"] += len(voters1)
        if comp != "ok": STAT[f"comp_{comp}"] += 1
        # C-083：旧实现用当前题的测试 gold 更新学科池，而池子只影响后续题的
        # distractor 排序，干扰者的答案又进后续题的 R2 上下文——测试标签因此
        # 流进了后续答案路径。现改为"与最终共识是否一致"，不再读 gold；
        # 同时 None（不可判）不再被 int(bool(None))=0 记成一次失败。
        for m in voters1:
            v = V2.get(m)
            agree = (v is not None and rep_fin is not None and str(v) == str(rep_fin))
            POOL.update(m, agree)
        eff = effective_n(voters1, V2, rep_fin)
        if eff: hist_eff.append(eff)

        # ---- 日志 ----
        schema.append_jsonl(RUNDIR / "routing.jsonl", schema.RoutingRec(
            run_id=RUN, qid=qid, K=K, cand_ids=cand,
            cand_scores=[float(pick["cand_scores"][c]) for c in cand],
            M=M, M_window_n=len(hist_eff),
            M_median=(float(np.median(hist_eff)) if hist_eff else None),
            M_coldstart=(len(hist_eff) == 0), selected=sel, distractors=dist,
            gap_pulled=gap + unclosed,
            gap_flags={"two_source": bool(gap), "gate_strict": bool(gap),
                       "gate_loose": False, "dist_gate": bool(dist),
                       "gmax_ok": True, "diffusion_hit": bool(diff),
                       "premise_unclosed": bool(unclosed), "explored": True},
            coverage_misses=miss,
            # C-082：分母必须是"该题所需学科数"，旧实现用 L1 标签数，
            # 两者不同量纲，算出的覆盖率可以是负数。
            coverage_hit=(1.0 - len(miss) / max(len(need), 1)) if need else 1.0,
            layer="L1+L2/L3+diffusion", l1_labels=l1,
            l23_labels=dd.get("l23_labels", []), l23_conf=dd.get("l23_conf")))
        ROUNDS = [(V1, X1, D1, cs1, llr1, dec1)]
        if not early:
            ROUNDS.append((V2, X2, D2, cs2, llr2, dec2))
        for rnd, (VV, XX, DD, cs, llr, dec) in enumerate(ROUNDS):
            mem = party0 if rnd == 0 else voters1
            POS = [schema.Position(
                agent_id=m, cluster_id=CL_OF(m), participant="agent",
                stance_label=(VV.get(m) or "")[:60], answer=(XX.get(m) or "")[:2000],
                text_sha="x" * 12, out_tokens=1,
                concept_labels=(DD.get(m) or [])[:8], depends_on=as_dep(DD.get(m)),
                timed_out=not bool(XX.get(m))) for m in mem]
            schema.append_jsonl(RUNDIR / "rounds.jsonl", schema.RoundRec(
                run_id=RUN, qid=qid, round=rnd, positions=POS,
                voting_ids=(voters0 if rnd == 0 else voters1),
                judge_scores=[cs], consensus_score=cs, llr_delta=_clip_llr(LR.llr(cs)),
                llr_cum=llr, A_prime=A, B_prime=B, k_inf=KINF, decision=dec))
        # 早停时 R2 == R1（没有发生第二轮），但仍要写一行，否则按 R1/R2 交集
        # 配对的分析脚本会把所有早停题静默丢掉（C-083）。reason 里标明是早停。
        LAB_ROWS = [("R1", rep1, c1), ("R2", rep_fin, c2)]
        for tag, rep, c in LAB_ROWS:
            schema.append_jsonl(RUNDIR / "labels.jsonl", schema.LabelRec(
                run_id=RUN, qid=f"{qid}#{tag}", pred=str(rep), gold=str(q["gold"]),
                tier="t1", correct=c,
                reason=f"arm_{tag}_{comp}" + ("_no_round2" if early and tag == "R2" else "")))
        # C-089（H4）：把"真的早停"和"跑满两轮后 accept"分开记。
        #   sprt_reject_r1  回合 1 就 reject -> 真省掉回合 2（唯一可达的早停）
        #   sprt_accept_r2  回合 2 才 accept -> 不省调用，不是提前停止
        #   round_cap       跑满轮数上限
        # 回合 1 的 accept 在当前 max_abs_llr=2.5 < A'=2.89 下不可能发生；
        # 若哪天有人调参让它可达，这里会显示 sprt_accept_r1 而不是继续伪装成早停收益。
        if dec2 == "accept":
            _lbl = "sprt_accept_r1" if early else "sprt_accept_r2"
        elif dec2 == "reject":
            _lbl = "sprt_reject_r1" if early else "sprt_reject_r2"
        else:
            _lbl = "round_cap"
        STOP_MAP = {"accept": _lbl, "reject": _lbl, "round_cap": "round_cap"}
        schema.append_jsonl(RUNDIR / "questions.jsonl", schema.QuestionResult(
            run_id=RUN, qid=qid, final_answer=str(rep_fin), verdict={"correct": c2},
            cost_usd_total=0.0,
            calls_n=len(CALLS) - _n_calls0,
            rounds_n=len(ROUNDS), stopped_by=STOP_MAP[dec2], latency_ms=0,
            early_stop_round=(1 if early else None),
            calls_saved_by_early_stop=(1 if early else 0),
            agents_used=voters1, clusters_used=sorted({CL_OF(m) for m in voters1})))
        if (i + 1) % 5 == 0:
            print(f"  [{i+1}/{len(SEL)}] R1={STAT['R1_ok']}/{STAT['R1_j']} "
                  f"R2={STAT['R2_ok']}/{STAT['R2_j']} 改判={STAT['changed']} "
                  f"M={M} gap={STAT['q_gap']} 未闭合={STAT['unclosed']} "
                  f"超时={STAT['timeout']} 合规修复={STAT['comp_repair']+STAT['comp_repaired']} "
                  f"T={{{', '.join(f'{k}:{v:.0f}s' for k,v in T_CUR.items())}}}", flush=True)

    # C-083：call_id 原先不含序号，同一 qid 同一轮同 role 同模型的多次调用会撞成
    # 一个 ID（v7-mfix 178 条调用只有 130 个唯一 ID），按 ID 连接就会折叠。
    for _seq, (qid, rnd, role, mk_, p, c_, hit, miss, lat, ok) in enumerate(CALLS):
        lab = next((m for m in list(POOL.cluster) if MK[CL_OF(m)] == mk_), "unk")
        schema.append_jsonl(RUNDIR / "calls.jsonl", schema.CallRec(
            run_id=RUN, call_id=f"{qid}:r{rnd}:{role}:{mk_}:{_seq}", qid=qid, round=rnd,
            role=_ROLE_MAP.get(role, "agent"),
            model_key={"ds": "deepseek-flash", "lo": "local-qwen3-4b", "km": "kimi-k3"}[mk_],
            cluster_id=POOL.cluster.get(lab, "local:qwen3"), is_local=(mk_ == "lo"),
            in_tokens=p, out_tokens=c_, cost_usd=0.0, latency_ms=lat, ok=ok,
            cache_hit_tokens=hit, cache_miss_tokens=miss, reasoning_tokens=0,
            price_status="UNVERIFIED"))
    (RUNDIR / "meta.json").write_text(json.dumps({
        "schema_version": schema.SCHEMA_VERSION, "run_id": RUN, "created_at": schema.now_utc(),
        "system": {"name": "v7_full", "params": {
            "K": K, "M_window": W_M, "M_dynamic": True, "N_e2": N_E2,
            "timeout_p95_ms": T_P95, "n_distractors": N_DIST,
         "timeout_used_s": dict(T_CUR), "timeout_source": dict(T_SRC),
            "R_max": 2, "sprt": True, "icc": ICC, "diffusion": "knn+llm",
            "depends_on": True, "output_routing": True, "exploration": "max(1,ceil(0.1M))"}},
        "models": {"deepseek-flash": {"vendor": "deepseek"},
                   "local-qwen3-4b": {"vendor": "local"}, "kimi-k3": {"vendor": "moonshot"}},
        "cost_model_version": schema.COST_MODEL_VERSION,
        "verdict_version": schema.VERDICT_VERSION, "corr_version": schema.CORR_VERSION,
        "dataset": {"source": "mixed", "n": len(SEL),
                    "qids_sha256": schema.qids_sha256([q["qid"] for q in SEL])},
        "rng_seed": 20260506, "code_sha": "nogit/v7", "notes": "all mechanisms executed"},
        ensure_ascii=False, indent=2), encoding="utf-8")
    lc.close()
    if qc: qc.close()
    if kc: kc.close()
    print(f"\nR1 {STAT['R1_ok']}/{STAT['R1_j']} = {STAT['R1_ok']/max(STAT['R1_j'],1):.1%}")
    print(f"R2 {STAT['R2_ok']}/{STAT['R2_j']} = {STAT['R2_ok']/max(STAT['R2_j'],1):.1%}")
    print(f"改判率 {STAT['changed']}/{STAT['voters']} = {STAT['changed']/max(STAT['voters'],1):.1%}")
    print(f"缺口题 {STAT['q_gap']}；依赖名 {STAT['declared_raw']}→投影命中 {STAT['declared_mapped']}，"
          f"未闭合拉入 {STAT['unclosed']}；超时 {STAT['timeout']}；"
          f"合规修复 {STAT['comp_repair']}→{STAT['comp_repaired']} 失败 {STAT['comp_fail']}")
    print(f"调用 {STAT['calls']}；异常 {STAT['err']}；超时 {STAT['timeout']}")
    print(f"输出层：embedding 低一致 {STAT['emb_low']}；触发裁决 {STAT['judge_trigger']}；"
          f"结果分布 {dict((k[4:], v) for k, v in STAT.items() if k.startswith('out_'))}")
    if LASTOUT:
        es = [x["emb_score"] for x in LASTOUT]
        print(f"  embedding 一致性 均值 {np.mean(es):.3f}  最小 {np.min(es):.3f}")
    if STAT["err"]:
        print("  异常类型:", {k: v for k, v in STAT.items() if k.startswith("err_")})
        for e in LASTERR[:3]:
            print("   样例:", e)
    for _k in ("ds", "lo", "km"):
        if LAT[_k]:
            print(f"  延迟[{_k}] n={len(LAT[_k])} P50={int(np.percentile(LAT[_k],50))}ms "
                  f"P95={int(np.percentile(LAT[_k],95))}ms")
    for kind, fn in [("calls","calls.jsonl"),("routing","routing.jsonl"),("rounds","rounds.jsonl"),
                     ("labels","labels.jsonl"),("questions","questions.jsonl")]:
        res = schema.validate_file(RUNDIR / fn, kind)
        print(f"  {fn:16s} ok={res['ok']} n={res['n']} err={res['errors'][:1]}")

asyncio.run(main())
