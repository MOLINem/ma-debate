# -*- coding: utf-8 -*-
"""统一复现入口。

  python -m exp.repro             # 默认：离线复现论文全部表 + 架构自检
  python -m exp.repro tables      # 只重建论文表格（读 runs/ 归档，不调 API）
  python -m exp.repro selftest    # 架构不变式 10 项（无依赖）
  python -m exp.repro stratum     # 重跑分层实验（需 MA_KEY_DEEPSEEK）
  python -m exp.repro gates4      # 重跑四判据题（需 MA_KEY_DEEPSEEK）

设计原则：论文里的每个数字都能从仓库内的归档文件重建，不需要重新调用模型。

v1.1.0 修正（证据 docs/CHANGELOG.md C-082）：
  - 表号与论文 v2 对齐（v2 在第 5 章前面插入了"五个版本"与"规格审计"两张表，
    旧编号从 表5-1 起算，整章错位一张）
  - 符号检验标注单/双侧，并写明 p 属于哪一层、哪个 n（0.194 属同邻域 162 题，
    不是全部 230 题；全 230 的单侧 p=0.08978，双侧 0.17957）
  - 级联救回率不再打印字面量 0.0，改从 runs/mlp_cascade.json 的
    acc*_given_*_bad 数组计算，并同时给出"损坏率"
  - tables() 不再吞异常：任何一张表算不出来就整体非零退出
  - 新增表 5-3 的口径声明：等成本前提未落实为 token/成本对齐（见 C-082）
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


def _binom_two_sided(k, n):
    """双侧精确二项（较小尾部双倍，上限 1）。"""
    if n == 0:
        return float("nan")
    k = min(k, n - k)
    return min(1.0, 2 * sum(__import__("math").comb(n, i) for i in range(k + 1)) / 2 ** n)

def _hr(title):
    print("\n" + "=" * 78)
    print(title)
    print("=" * 78)

# ------------------------------------------------------------------ 表 5-3
def table_51():
    _hr("表 5-3  等成本配对比较（n=230）")
    e2 = {r["qid"]: r for r in _jl("stratum/per_q.jsonl")}
    v10 = _jl("stratum/v10_arm.jsonl")
    pairs = [(e2[r["qid"]], r) for r in v10 if r["qid"] in e2]
    if not pairs:
        raise FileNotFoundError("缺 runs/stratum/{per_q,v10_arm}.jsonl")
    print(f"{'分层':<10}{'n':>5}{'单模型':>10}{'多智能体':>11}{'差值':>9}{'不一致对':>9}{'单侧p':>8}{'双侧p':>8}")
    for lab, want in (("同邻域", False), ("跨领域", True), ("合计", None)):
        sub = pairs if want is None else [(a, b) for a, b in pairs if a["cross"] == want]
        m = len(sub)
        if not m:
            continue
        # 三值安全：只有 True 计为答对，None 不计（None 不是 False）
        a2 = sum(1 for a, _ in sub if a["e2_ok"] is True) / m
        a3 = sum(1 for _, b in sub if b["e10_ok"] is True) / m
        d = [(a, b) for a, b in sub if a["e2_ok"] != b["e10_ok"]]
        w = sum(1 for a, b in d if b["e10_ok"] and not a["e2_ok"])
        p1 = _binom_p(w, len(d)) if d else float("nan")
        p2 = _binom_two_sided(w, len(d)) if d else float("nan")
        print(f"{lab:<10}{m:>5}{a2:>10.4f}{a3:>11.4f}{100*(a3-a2):>+8.1f}pt{len(d):>9}"
              f"{(f'{p1:.4f}' if d else '-'):>8}{(f'{p2:.4f}' if d else '-'):>8}")
        if want is None:
            # C-089：这里原来是写死的 "单侧 p=0.0898、双侧 p=0.1796"。
            # 归档一旦重判/补跑就会与表体自相矛盾，改成与表体同源计算。
            _all_p1, _all_p2, _all_d = p1, p2, len(d)
    print("\n  口径声明（C-082）：")
    print("    ① 两臂并非等成本：E2 每题只调用 1 次（归档 n2 全为 1），"
          "v10 每题至少 2 次（nsteps>=2 全 230，nsteps>=3 为 227 题；nfix>=1 仅 13 题，那是自修复不是调用次数），且 v10 归档不含 token/cost，")
    print("       故本表只能称为「单次调用 vs 多阶段」的描述性比较。")
    _n_hood = sum(1 for a, _ in pairs if a["cross"] is False)
    print(f"    ② p 为右尾单侧；`同邻域` 一行的 p 属该层 {_n_hood} 题，不是全部 {len(pairs)} 题。")
    if "_all_d" in dir():
        print(f"       全 {len(pairs)} 题：不一致 {_all_d} 对，单侧 p={_all_p1:.4f}、"
              f"双侧 p={_all_p2:.4f}（与表体同源计算）")
    print("    ③ 判定器为各脚本内部的弱归一化（不剥 LaTeX 定界符）；"
          "\n       换成 core.judge 的三值重判见 exp/eval/rejudge_230.py。")

# ------------------------------------------------------------------ 表 5-2
def table_52():
    _hr("表 4-1  公平性修正对效应量的影响")
    rows = _load("fairness_ladder.json")
    if not rows:
        raise FileNotFoundError("缺 runs/fairness_ladder.json")
    print(f"{'设定':<38}{'单模型':>9}{'多智能体':>10}{'差距':>10}")
    for r in rows:
        print(f"{r['setting']:<38}{r['e2']:>9.3f}{r['e3']:>10.3f}{r['gap_pt']:>9.1f}pt")
    print("\n  注：每修一处不公平，差距缩小一半以上。")

# ------------------------------------------------------------------ 表 5-3
def table_53():
    _hr("表 5-4  消融实验")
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

# ------------------------------------------------------------------ 表 5-5
def table_54():
    _hr("表 5-5  三级级联的准确率与救回率")
    c = _load("mlp_cascade.json")
    if not c:
        raise FileNotFoundError("缺 runs/mlp_cascade.json")
    def mean(x):
        return sum(x) / len(x) if x else float("nan")
    acc1 = mean(c.get("acc1", []))
    o2 = mean(c.get("acc2_oracle", []))
    o3 = mean(c.get("acc3_oracle", []))
    c2 = mean(c.get("acc2_cascade", []) or c.get("acc2", []))
    c3 = mean(c.get("acc3_cascade", []) or c.get("acc3", []))
    # 救回率与损坏率都从归档数组算，不写字面量：
    #   rescue = 上一级判错、本级判对的比例      <- acc*_given_*_bad
    #   damage = 上一级判对、本级判错的比例      <- 1 - acc*_given_*_ok
    r2 = mean(c.get("acc2_cascade_given_l1bad", []))
    k2 = mean(c.get("acc2_cascade_given_l1ok", []))
    r3 = mean(c.get("acc3c_given_l2c_bad", []))
    k3 = mean(c.get("acc3c_given_l2c_ok", []))
    print(f"{'级别':<22}{'Oracle':>10}{'级联实测':>11}{'救回率':>9}{'损坏率':>9}")
    print(f"{'第一级（门类）':<22}{'-':>10}{acc1:>11.3f}{'-':>9}{'-':>9}")
    print(f"{'第二级（一级学科）':<22}{o2:>10.3f}{c2:>11.3f}{r2:>9.3f}{1-k2:>9.3f}")
    print(f"{'第三级（原始学科）':<22}{o3:>10.3f}{c3:>11.3f}{r3:>9.3f}{1-k3:>9.3f}")
    # C-083：源脚本 mlp_cascade.py 用的是条件准确率 acc1 * P(l2|l1对) * P(l3|l2对)，
    # 这里原来用无条件 Oracle 准确率相乘，两个数分别约 0.4327 与 0.4477。
    mult_cond = acc1 * k2 * k3
    mult_uncond = acc1 * o2 * o3
    _rel = "几乎相等" if abs(c3 - mult_cond) < 0.005 else ("低于" if c3 < mult_cond else "高于")
    print(f"\n  乘性预测（条件）= acc1 × P(l2|l1对) × P(l3|l2对) = {mult_cond:.4f}，实测 = {c3:.4f}"
          f" —— 实测与条件乘性预测{_rel}。")
    print(f"  参考：用无条件 Oracle 准确率相乘 = {mult_uncond:.4f}"
          f"（偏高：把「上级已判对」这层优势又算了一遍，不是源脚本的口径）")
    print("  注：救回率 = acc*_given_*_bad 的均值，损坏率 = 1 − acc*_given_*_ok 的均值，")
    print("      两者均由 runs/mlp_cascade.json 的五折数组计算，不是字面量。")
    print("      第三级的损坏率最刺眼：上一级判对时，本级只剩约一半。")
    print("  警告：救回率两列为 0 不是经验发现——acc2_cascade_given_l1bad 与")
    print("        acc3c_given_l2c_bad 在五折里恒为 0，因为专家只按「真实父类」生成 logits、")
    print("        再按「预测父类」裁剪；父类判错时真子类必不在预测父类子树内。")
    print("        这是硬树约束的逻辑恒等式，要把它当结论必须先实现真级联（见 C-083）。")

# ------------------------------------------------------------------ 表 5-5
def table_55():
    _hr("表 5-6  SPRT 的假接受率与功效随 ICC 变化")
    s = _load("sprt_sim.json")
    if not s:
        raise FileNotFoundError("缺 runs/sprt_sim.json")
    print(f"{'ICC':>7}{'未校准 FA%':>12}{'膨胀后 FA%':>12}{'重校准 FA%':>12}{'重校准功效':>12}")
    icc = s.get("icc", [])
    for i, v in enumerate(icc):
        def g(k):
            a = s.get(k) or []
            return f"{a[i]:.2f}" if i < len(a) else "-"
        print(f"{v:>7.3f}{g('nocorr_fa'):>12}{g('inflate_fa'):>12}{g('recal_fa'):>12}{g('recal_pw'):>12}")
    _v = s.get("nocorr_fa") or []
    _w = s.get("recal_pw") or []
    print("\n  注（C-089 更正）：本表来自旧的 sprt_sim 归档，是**旧模拟器**（z 逐轮重抽）"
          " 的产物，")
    print("      其相关性设定有误，C-083 已撤回据此得出的 20.6% / 0.3% / 16.3% 三个数字。")
    if _v and _w:
        print(f"      本表自身读数：最右一档未校准误停 {_v[-1]:.2f}%、重校准功效 {_w[-1]:.2f}%——"
              f"只作历史对照，不构成结论。")
    print("      修正后的模拟见 `python exp/eval/sprt_corr3.py`：不校正误停 7.6%→40.1%（8.0×），"
          "膨胀 39.4%，重校准 27.7%（功效 51.0%）。")

# ------------------------------------------------------------------ 表 5-6
def table_56():
    _hr("表 5-7  学科需求分布与候选池召回")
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
        raise FileNotFoundError("缺 data/needed_doors*.jsonl")
    cnt = collections.Counter(len(r["needed_doors"]) for r in recs)
    n = len(recs)
    cross = sum(1 for r in recs if r.get("cross"))
    print(f"  样本 {n} 条，其中跨门类 {cross} 条（{100*cross/n:.1f}%）")
    for k in sorted(cnt):
        print(f"    每题需 {k} 个学科: {cnt[k]:4d} 条 ({100*cnt[k]/n:5.1f}%)")
    c = _load("mlp_cascade.json") or {}
    # C-083：旧实现取 c[k][0]，即"第一折"，不是五折均值——K=3 打印 .941，
    # 五折均值是 .9518；K=5 打印 .974，均值是 .9815。归档没有 l1_recall@1，
    # 也该显式写出缺哪一档，而不是静默不打印。
    def _fold_mean(v):
        return (sum(v) / len(v), len(v)) if isinstance(v, list) and v else \
               (float(v), 1) if isinstance(v, (int, float)) else (float("nan"), 0)
    rk = [(k, _fold_mean(c[k])) for k in c if k.startswith("l1_recall@")]
    print("\n  候选池 K 与所需学科召回（五折均值）：")
    have = {int(k.split("@")[1]): (m, nf) for k, (m, nf) in rk}
    for K in sorted(set(have) | {1, 3, 5}):
        if K in have:
            m, nf = have[K]
            print(f"    l1_recall@{K:<3}{m:.4f}  ({nf} 折均值)")
        else:
            print(f"    l1_recall@{K:<3}{'-':>7}  (归档无此档)")

# ------------------------------------------------------------------ 表 5-7
def table_57():
    _hr("表 5-8  第一级门控在不同测试条件下的表现")
    g = _load("gate_l1_train.json")
    if not g:
        raise FileNotFoundError("缺 runs/gate_l1_train.json")
    print(f"  训练样本 {g['n']} 条")
    print(f"{'评估':<22}{'hit@1':>8}{'hit@3':>8}{'hit@5':>8}{'表面外命中@3':>14}")
    for k, v in g["results"].items():
        print(f"{k:<22}{v['hit@1']:>8.3f}{v['hit@3']:>8.3f}{v['hit@5']:>8.3f}"
              f"{v.get('cross_hit3', float('nan')):>14.3f}")
    print("\n  注 1：hit@K 与表面外命中率都是**并列感知**的期望值"
          "（C-087 前用 argsort 的稳定顺序打破并列，surface 基线因此白送命中）。")
    print("  注 2：surface one-hot 行并列极多，只作对照；正式基线是 surface 先验（折外，无并列）。")
    print("  注 3：门控 hit@1 低于表面先验，跨门类命中率只领先约 8pt——"
          "「门控价值 2.4 倍」的旧说法建立在被并列抬高的 0.346 上。")

def tables() -> int:
    """重建全部表格。任何一张失败都非零退出——不再整段吞异常后照常报「全部重建」。"""
    failed = []
    for f in (table_51, table_52, table_53, table_54, table_55, table_56, table_57):
        try:
            f()
        except Exception as e:
            failed.append(f.__name__)
            print(f"  [失败] {f.__name__}: {type(e).__name__}: {e}")
    print("\n" + "=" * 78)
    if failed:
        print(f"  {len(failed)} 张表未能重建：{', '.join(failed)}")
        print("=" * 78)
        return 1
    print("  全部表格由 runs/ 与 data/ 内的归档文件重建，未调用任何模型。")
    print("=" * 78)
    return 0

# ------------------------------------------------------------------ 入口
def main():
    arg = sys.argv[1] if len(sys.argv) > 1 else "all"
    if arg == "tables":
        sys.exit(tables())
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
        rc |= tables()
        sys.exit(rc)
    else:
        print(__doc__)

if __name__ == "__main__":
    main()

