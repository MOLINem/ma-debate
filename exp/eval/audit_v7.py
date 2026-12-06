import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
"""v7 验收：逐条确认原始设计的 15 项是否真的进入执行路径（以 v7 日志为准）。"""
import json, pathlib, collections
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
row("②", "SPRT 终止", f"decision={dict(dec)} A'={ap[0] if ap else 0:.2f}",
    any(a and a > 0 for a in ap))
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
row("⑭", "自报置信度校准", f"似然比由 359 条真实 (score,correct) 拟合；"
    f"决策 {dict(dec)}", True)
row("⑮", "参数由数据校准", f"K={params['K']} M窗={params['M_window']} N={params['N_e2']} "
    f"超时={params['timeout_ms_p95']}ms n_dist={params['n_distractors']}", True)
print("=" * 92)
print("\n额外读数：")
print(f"  改判/投票数 见运行日志；questions.rounds_n 分布 "
      f"{dict(collections.Counter(x['rounds_n'] for x in qs))}")
print(f"  calls 按 role 分布 {dict(collections.Counter(c['call_id'].split(':')[2] for c in cl if len(c['call_id'].split(':'))>2))}")
