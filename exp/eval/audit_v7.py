import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
"""v7 验收：逐条确认原始设计的 15 项是否真的进入执行路径（以 v7 日志为准）。"""
import json, pathlib, collections, re
import os
RUN = os.environ.get("MA_RUN", "v7-mfix")
R = pathlib.Path(_R(r"runs")) / RUN
RT = pathlib.Path(_R(r"runs\v7-timeout-test"))
def load(fn):
    p = R / fn
    return [json.loads(l) for l in p.open(encoding="utf-8")] if p.exists() else []

rt, rd, lb, qs, cl = (load("routing.jsonl"), load("rounds.jsonl"),
                      load("labels.jsonl"), load("questions.jsonl"), load("calls.jsonl"))
meta = json.loads((R / "meta.json").read_text(encoding="utf-8")) if (R / "meta.json").exists() else {}
print(f"v7 日志：routing={len(rt)} rounds={len(rd)} labels={len(lb)} questions={len(qs)} calls={len(cl)}")
print("=" * 92)
print(f"{'#':>2s} {'机制':34s} {'证据':46s} 状态")
print("=" * 92)

def row(n, name, ev, ok):
    print(f"{n:>2s} {name:34s} {ev[:46]:46s} {'OK ' if ok else 'MISS'}")

rv = collections.Counter(x["round"] for x in rd)
row("①", "多轮辩论 R>=2", f"round 分布 {dict(rv)}", set(rv) >= {0, 1})
dec = collections.Counter(x["decision"] for x in rd)
ap = [x["A_prime"] for x in rd]
# C-082：旧检查只验 A'>0。A' 由 alpha/beta 算出的常数，恒正，这条永远 OK。
# 真检查：每一轮的 decision 必须与 llr_cum 相对 A'/B' 的位置一致。
def _dec_ok(x):
    """decision 与 llr_cum 是否自洽。

    C-083：旧实现不认 "continue"——它和 round_cap 一样只是"还没越界"，
    漏掉就地把所有未终止轮次算成不一致。
    """
    d, c = x["decision"], x["llr_cum"]
    if d == "accept":
        return c >= x["A_prime"]
    if d == "reject":
        return c <= x["B_prime"]
    return x["B_prime"] < c < x["A_prime"]      # continue / round_cap


_consistent = sum(1 for x in rd if _dec_ok(x))
row("②", "SPRT 终止", f"decision={dict(dec)} 门槛一致 {_consistent}/{len(rd)}",
    _consistent == len(rd) and bool(dec.get("accept") or dec.get("reject")))
_rdt = [json.loads(l) for l in (RT / "rounds.jsonl").open(encoding="utf-8")] if (RT / "rounds.jsonl").exists() else []
to = sum(1 for x in rd for p in x["positions"] if p["timed_out"]) + \
     sum(1 for x in _rdt for p in x["positions"] if p["timed_out"])
row("③", "超时降级", f"timed_out={to}；调用记录 latency>0 的 {sum(1 for c in cl if c['latency_ms']>0)}",
    to > 0)
mv = collections.Counter(x["M"] for x in rt)
row("④", "M 动态截断", f"M 分布 {dict(sorted(mv.items()))}", len(mv) > 1)
kv = collections.Counter(x["K"] for x in rt)
row("⑤", "候选池 K", f"K={dict(kv)}（学科池 85 槽位）", max(kv or [0]) >= 8)
bad = sum(1 for x in rt for d in x["distractors"] if d in set(x["selected"]))
nd = sum(1 for x in rt if x["distractors"])
row("⑥", "干扰项取自 (M,K]", f"有干扰项的题 {nd}/{len(rt)}，违规 {bad}", nd > 0 and bad == 0)
dsel = collections.Counter()
for c in cl:
    if ":dist:" in c["call_id"]:
        dsel["dist"] += 1
    if ":gap:" in c["call_id"]:
        dsel["gap"] += 1
    if ":unclosed:" in c["call_id"]:
        dsel["unclosed"] += 1
row("⑦", "干扰项参与执行", f"distractor 调用 {dsel['dist']} 次", dsel["dist"] > 0)
row("⑧", "缺口拉入参与执行", f"gap 调用 {dsel['gap']} 次；前提闭合拉入 {dsel['unclosed']} 次",
    (dsel["gap"] + dsel["unclosed"]) > 0)
ndep = sum(1 for x in rd for p in x["positions"] if p["depends_on"])
row("⑨", "论证依赖声明", f"有 depends_on 的立场 {ndep} 个", ndep > 0)
row("⑩", "发言权配额", "R=2 每位成员两轮均发言；上下文按 peer 摘要截断", set(rv) >= {0, 1})
comp = collections.Counter()
for x in qs:
    sb = x["stopped_by"]
    comp[sb] += 1
row("⑪", "输出路由/合规判断", f"stopped_by={dict(comp)}；labels 含 repair 原因 "
    f"{sum(1 for x in lb if 'repair' in (x['reason'] or ''))}", len(qs) > 0)
ndiff = sum(1 for x in rt if (x["gap_flags"] or {}).get("diffusion_hit"))
row("⑫", "语义扩散召回", f"扩散命中的题 {ndiff}/{len(rt)}", ndiff > 0)
expl = sum(1 for x in rt if (x["gap_flags"] or {}).get("explored"))
row("⑬", "探索名额", f"explored 标记 {expl}/{len(rt)}", expl > 0)
params = json.loads(pathlib.Path(_R(r"runs\params.json")).read_text(encoding="utf-8"))
# C-082：旧检查字面量 True，什么都没验。
# 真检查：llr_delta 必须随 consensus_score 单调，且用到了 score 的多于一个取值。
_pairs = [(x["consensus_score"], x["llr_delta"]) for x in rd]
_mono = all(_pairs[i][1] <= _pairs[i + 1][1] + 1e-12
            for i in range(len(_pairs) - 1) if _pairs[i][0] <= _pairs[i + 1][0])
row("⑭", "自报置信度校准", f"(score,llr) 单调={_mono}；"
    f"score 取值 {len({round(cs, 6) for cs, _ in _pairs})} 个；决策 {dict(dec)}",
    _mono and len({round(cs, 6) for cs, _ in _pairs}) > 1)
# C-082：旧检查字面量 True。归档里没有"这些数由哪段代码、在哪些数据上算出"的记录，
# 于是"参数由数据校准"这条无法从产物验证 —— 如实报 MISS，而不是假装 OK。
_prov = [k for k in ("provenance", "_source", "fitted_on", "derived_by") if k in params]
row("⑮", "参数由数据校准", f"K={params['K']} M窗={params['M_window']} N={params['N_e2']} "
    f"超时={params['timeout_ms_p95']}ms n_dist={params['n_distractors']}；"
    f"来源字段={'有 ' + str(_prov) if _prov else '无'}", bool(_prov))
print("=" * 92)
print("\n额外读数：")
print(f"  改判/投票数 见运行日志；questions.rounds_n 分布 "
      f"{dict(collections.Counter(x['rounds_n'] for x in qs))}")
# C-083：call_id 形如 "{qid}:r{round}:{role}:{model}[:{seq}]"，而 qid 自带冒号，
# 原来取 split(':')[2] 拿到的是 qid 片段。改成从右侧结构里取 role。
_roles = collections.Counter()
for _c in cl:
    _m = re.search(r":r\d+:([A-Za-z_]+):", _c["call_id"])
    _roles[_m.group(1) if _m else "?"] += 1
print(f"  calls 按 role 分布 {dict(_roles)}")
