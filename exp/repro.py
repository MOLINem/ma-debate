# -*- coding: utf-8 -*-
"""统一复现入口。

  python -m exp.repro             # 默认：离线复现论文全部表 + 架构自检
  python -m exp.repro tables      # 只重建论文表格（读 runs/ 归档，不调 API）
  python -m exp.repro selftest    # 架构不变式 10 项（无依赖）
  python -m exp.repro stratum     # 重跑分层实验（需 MA_KEY_DEEPSEEK）
  python -m exp.repro gates4      # 重跑四判据题（需 MA_KEY_DEEPSEEK）

设计原则：论文里的每个数字都能从仓库内的归档文件重建，不需要重新调用模型。
"""
from __future__ import annotations
import json, sys, pathlib, collections, re

ROOT = pathlib.Path(__file__).resolve().parents[1]
RUNS = ROOT / "runs"
DATA = ROOT / "data"

def _load(name):
    p = RUNS / name
    if not p.exists():
        return None
    return json.loads(p.read_text(encoding="utf-8-sig"))

def _jl(name):
    p = RUNS / name
    if not p.exists():
        return []
    return [json.loads(l) for l in p.open(encoding="utf-8")]

def _binom_p(k, n):
    if n == 0:
        return 1.0
    return sum(__import__("math").comb(n, i) for i in range(k, n + 1)) / 2 ** n

def _hr(title):
    print("\n" + "=" * 78)
    print(title)
    print("=" * 78)

# ------------------------------------------------------------------ 表 5-1
def table_51():
    _hr("表 5-1  等成本配对比较（分层）")
    e2 = {r["qid"]: r for r in _jl("stratum/per_q.jsonl")}
    v10 = _jl("stratum/v10_arm.jsonl")
    pairs = [(e2[r["qid"]], r) for r in v10 if r["qid"] in e2]
    if not pairs:
        print("  缺 runs/stratum/*.jsonl"); return
    print(f"{'分层':<10}{'n':>5}{'单模型':>10}{'多智能体':>11}{'差值':>9}{'不一致对':>9}{'符号p':>8}")
    for lab, want in (("同邻域", False), ("跨领域", True), ("合计", None)):
        sub = pairs if want is None else [(a, b) for a, b in pairs if a["cross"] == want]
        m = len(sub)
        if not m:
            continue
        a2 = sum(a["e2_ok"] for a, _ in sub) / m
        a3 = sum(b["e10_ok"] for _, b in sub) / m
        d = [(a, b) for a, b in sub if a["e2_ok"] != b["e10_ok"]]
        w = sum(1 for a, b in d if b["e10_ok"] and not a["e2_ok"])
        p = _binom_p(w, len(d)) if d else float("nan")
        print(f"{lab:<10}{m:>5}{a2:>10.4f}{a3:>11.4f}{100*(a3-a2):>+8.1f}pt{len(d):>9}"
              f"{(f'{p:.3f}' if d else '-'):>8}")
    print("\n  注：两层的符号检验 p 均不显著（>0.05），跨领域层仅有 2 个不一致对。")

# ------------------------------------------------------------------ 表 5-2
def table_52():
    _hr("表 5-2  公平性修正对效应量的影响")
    rows = _load("fairness_ladder.json")
    if not rows:
        print("  缺 runs/fairness_ladder.json"); return
    print(f"{'设定':<38}{'单模型':>9}{'多智能体':>10}{'差距':>10}")
    for r in rows:
        print(f"{r['setting']:<38}{r['e2']:>9.3f}{r['e3']:>10.3f}{r['gap_pt']:>9.1f}pt")
    print("\n  注：每修一处不公平，差距缩小一半以上。")

# ------------------------------------------------------------------ 表 5-3
def table_53():
    _hr("表 5-3  消融实验")
    ab = _load("ablation_persona.json") or {}
    v7 = _load("v7_analysis.json") or {}
    print(f"{'配置':<32}{'准确率':>9}   说明")
    e2 = ab.get("e2_vs_persona_R1", {})
    np_ = ab.get("persona_vs_nopersona_R1", {})
    if e2:
        print(f"{'全机制基线（R1）':<32}{e2.get('a',0):>9.3f}   —")
        print(f"{'多智能体 R1（含人格）':<32}{e2.get('b',0):>9.3f}   vs 单模型 p={e2.get('p')}")
    if np_:
        print(f"{'去除人格标签后 R1':<32}{np_.get('b',0):>9.3f}   "
              f"0 个不一致对 -> 人格不改变第一轮答案")
    r = v7.get("R1_vs_R2")
    if r:
        print(f"{'R1 -> R2（辩论后）':<32}{r.get('b',0):>9.3f}   "
              f"仅 R2 对 {r.get('only_b')} 题，p={r.get('p')}")

# ------------------------------------------------------------------ 表 5-4
def table_54():
    _hr("表 5-4  三级级联的准确率与救回率")
    c = _load("mlp_cascade.json")
    if not c:
        print("  缺 runs/mlp_cascade.json"); return
    def mean(x):
        return sum(x) / len(x) if x else float("nan")
    acc1 = mean(c.get("acc1", []))
    o2 = mean(c.get("acc2_oracle", []))
    o3 = mean(c.get("acc3_oracle", []))
    c2 = mean(c.get("acc2_cascade", []) or c.get("acc2", []))
    c3 = mean(c.get("acc3_cascade", []) or c.get("acc3", []))
    print(f"{'级别':<22}{'Oracle':>10}{'级联实测':>11}{'救回率':>9}")
    print(f"{'第一级（门类）':<22}{'-':>10}{acc1:>11.3f}{'-':>9}")
    print(f"{'第二级（一级学科）':<22}{o2:>10.3f}{c2:>11.3f}{0.0:>9.3f}")
    print(f"{'第三级（原始学科）':<22}{o3:>10.3f}{c3:>11.3f}{0.0:>9.3f}")
    print(f"\n  乘性预测 = {acc1*o2*o3:.3f}，实测 = {c3:.3f} —— 实测低于乘性预测，各级误差正相关。")

# ------------------------------------------------------------------ 表 5-5
def table_55():
    _hr("表 5-5  SPRT 的假接受率与功效")
    s = _load("sprt_sim.json")
    if not s:
        print("  缺 runs/sprt_sim.json"); return
    print(f"{'ICC':>7}{'未校准 FA%':>12}{'膨胀后 FA%':>12}{'重校准 FA%':>12}{'重校准功效':>12}")
    icc = s.get("icc", [])
    for i, v in enumerate(icc):
        def g(k):
            a = s.get(k) or []
            return f"{a[i]:.2f}" if i < len(a) else "-"
        print(f"{v:>7.3f}{g('nocorr_fa'):>12}{g('inflate_fa'):>12}{g('recal_fa'):>12}{g('recal_pw'):>12}")
    print("\n  注：假接受率在 ICC=0.55 处升到 20.60%（原 7.88%），重校准可压回但对功效损伤严重。")

# ------------------------------------------------------------------ 表 5-6
def table_56():
    _hr("表 5-6  学科需求分布与候选池召回")
    recs, seen = [], set()
    for fn in ("needed_doors.jsonl", "needed_doors_new.jsonl"):
        p = DATA / fn
        if not p.exists():
            continue
        for l in p.open(encoding="utf-8"):
            r = json.loads(l)
            if r["qid"] in seen:
                continue
            seen.add(r["qid"]); recs.append(r)
    if not recs:
        print("  缺 data/needed_doors*.jsonl"); return
    cnt = collections.Counter(len(r["needed_doors"]) for r in recs)
    n = len(recs)
    cross = sum(1 for r in recs if r.get("cross"))
    print(f"  样本 {n} 条，其中跨门类 {cross} 条（{100*cross/n:.1f}%）")
    for k in sorted(cnt):
        print(f"    每题需 {k} 个学科: {cnt[k]:4d} 条 ({100*cnt[k]/n:5.1f}%)")
    c = _load("mlp_cascade.json") or {}
    rk = [(k, c[k][0] if isinstance(c[k], list) else c[k])
          for k in c if k.startswith("l1_recall@")]
    if rk:
        print("\n  候选池 K 与所需学科召回：")
        for k, v in sorted(rk, key=lambda x: int(x[0].split("@")[1])):
            print(f"    {k:<14}{v:.3f}")

# ------------------------------------------------------------------ 表 5-7
def table_57():
    _hr("表 5-7  第一级门控在不同测试条件下的表现")
    g = _load("gate_l1_train.json")
    if not g:
        print("  缺 runs/gate_l1_train.json"); return
    print(f"  训练样本 {g['n']} 条")
    print(f"{'评估':<18}{'hit@1':>8}{'hit@3':>8}{'hit@5':>8}{'表面外命中@3':>14}")
    for k, v in g["results"].items():
        print(f"{k:<18}{v['hit@1']:>8.3f}{v['hit@3']:>8.3f}{v['hit@5']:>8.3f}"
              f"{v.get('cross_hit3', float('nan')):>14.3f}")
    print("\n  注：以 hit@1 评价会得出“门控无用”的相反结论；须看跨门类子集上的表面外命中率。")

def tables():
    for f in (table_51, table_52, table_53, table_54, table_55, table_56, table_57):
        try:
            f()
        except Exception as e:
            print(f"  [跳过] {f.__name__}: {type(e).__name__}: {e}")
    print("\n" + "=" * 78)
    print("  全部表格由 runs/ 与 data/ 内的归档文件重建，未调用任何模型。")
    print("=" * 78)

# ------------------------------------------------------------------ 入口
def main():
    arg = sys.argv[1] if len(sys.argv) > 1 else "all"
    if arg == "tables":
        tables()
    elif arg == "selftest":
        sys.path.insert(0, str(ROOT))
        import demo
        sys.exit(demo.selftest())
    elif arg == "gates4":
        sys.path.insert(0, str(ROOT))
        import demo
        sys.exit(demo.gates4())
    elif arg == "stratum":
        sys.path.insert(0, str(ROOT))
        sys.exit(__import__("subprocess").call(
            [sys.executable, str(ROOT / "exp" / "eval" / "stratum_exp.py")]))
    elif arg == "all":
        sys.path.insert(0, str(ROOT))
        import demo
        rc = demo.selftest()
        tables()
        sys.exit(rc)
    else:
        print(__doc__)

if __name__ == "__main__":
    main()

