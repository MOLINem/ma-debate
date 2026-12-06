import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
"""审计：原始设计中的每个机制，在真实 run 里是否真的发生过。"""
import json, pathlib, collections
R = pathlib.Path(_R(r"runs"))
RUNS = ["v2-e2","v2-e3","v3-full-003","v4-250","v4b-50","kimi120","real-l4b-001","icc-probe"]

def load(run, fn):
    p = R / run / fn
    if not p.exists(): return []
    return [json.loads(l) for l in p.open(encoding="utf-8")]

print("=" * 96)
print(f"{'机制':38s}{'证据':>10s}  状态")
print("=" * 96)

# 1. 多轮辩论（R>=2）
rounds_all = []
for r in RUNS:
    rounds_all += [(r, x) for x in load(r, "rounds.jsonl")]
rvals = collections.Counter(x["round"] for _, x in rounds_all)
print(f"{'① 多轮辩论 R>=2':38s}{str(dict(rvals)):>10s}  "
      f"{'已实现' if any(k>=1 for k in rvals) else '★ 从未发生（全部 R=1）'}")

# 2. SPRT 终止
ap = [x["A_prime"] for _, x in rounds_all]
dec = collections.Counter(x["decision"] for _, x in rounds_all)
sprt_on = any(a and a > 0 for a in ap)
print(f"{'② SPRT 终止':38s}{str(dict(dec))[:10]:>10s}  "
      f"{'已执行' if sprt_on else '★ 从未执行（A_prime 恒为 0，decision 恒 round_cap）'}")

# 3. 超时降级
to = sum(1 for _, x in rounds_all for p in x["positions"] if p["timed_out"])
npos = sum(len(x["positions"]) for _, x in rounds_all)
print(f"{'③ 超时降级（timed_out）':38s}{f'{to}/{npos}':>10s}  "
      f"{'有记录' if to else '★ 从未触发（schema 有字段，执行路径未接入）'}")

# 4. M 动态
ms = collections.Counter()
kvals = collections.Counter()
for r in RUNS:
    for x in load(r, "routing.jsonl"):
        ms[x["M"]] += 1; kvals[x["K"]] += 1
print(f"{'④ M 动态截断':38s}{str(dict(sorted(ms.items()))):>10s}  "
      f"{'有变化' if len(ms) > 1 else '★ M 恒为单一值，等价静态'}")

# 5. K
print(f"{'⑤ 候选池 K':38s}{str(dict(sorted(kvals.items()))):>10s}  "
      f"{'★ 仅 4/5，原始设计举例 K=50' if max(kvals or [0]) <= 5 else 'OK'}")

# 6. 干扰项取自 (M,K]
ok_range = bad_range = 0
for r in RUNS:
    for x in load(r, "routing.jsonl"):
        sel = set(x["selected"])
        for d in x["distractors"]:
            if d not in sel: ok_range += 1
            else: bad_range += 1
print(f"{'⑥ 干扰项取自 (M,K]':38s}{f'合规{ok_range}/违规{bad_range}':>10s}  "
      f"{'合规' if bad_range == 0 else '有违规'}")

# 7. 干扰项是否被真正调用
print(f"{'⑦ 干扰项真正参与执行':38s}{'见 C-042':>10s}  ★ 从未（只写日志）")

# 8. 缺口拉入是否被执行
gap_logged = sum(len(x["gap_pulled"]) for r in RUNS for x in load(r, "routing.jsonl"))
print(f"{'⑧ 缺口拉入真正执行':38s}{f'记录{gap_logged}次':>10s}  ★ 从未（同 C-042）")

# 9. depends_on（跨学科前提闭合）
dep_rounds = [x for _, x in rounds_all if any(p.get("depends_on") for p in x["positions"])]
deps = []
for r in RUNS: deps += load(r, "deps.jsonl")
print(f"{'⑨ 论证依赖声明 depends_on':38s}{f'{len(dep_rounds)}轮/{len(deps)}条':>10s}  "
      f"{'有数据' if dep_rounds else '★ Agent 从未真的报过前提（deps 由标签合成）'}")

# 10. 上下文配额 / 发言权
print(f"{'⑩ 发言权配额（上下文/轮次）':38s}{'R=1':>10s}  ★ 单轮下无法体现（CTX_QUOTA 定义未执行）")

# 11. 输出路由 + 合规判断
print(f"{'⑪ 输出路由/合规判断':38s}{'-':>10s}  ★ 未实现")

# 12. 语义扩散召回
print(f"{'⑫ 语义扩散初始召回':38s}{'-':>10s}  ★ 未实现（只用分类法投影）")

# 13. 探索名额 max(1, M*10%)
print(f"{'⑬ 探索名额 max(1,10%M)':38s}{'-':>10s}  ★ 未实现")

# 14. 校准曲线
cal = [x for r in RUNS for x in load(r, "labels.jsonl")]
print(f"{'⑭ 自报置信度校准曲线':38s}{f'{len(cal)}判定':>10s}  部分（vote_share 校准做过，ECE≈0.078）")

# 15. 参数是否由数据定
print(f"{'⑮ 关键参数由数据校准':38s}{'-':>10s}  ★ K/M窗/N/超时/干扰数 均未校准")
print("=" * 96)
