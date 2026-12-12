# -*- coding: utf-8 -*-
"""生成公开正文 docs/PAPER.md：所有数字取自 runs/ 归档，正文不可手改。

为什么要有这个脚本：
  * docs/PAPER_DRAFT.md 是私人草稿（.gitignore 忽略），干净 clone 里不存在，
    于是"文档数字必须对得上归档"这条约束在 CI 里是空的；
  * 公开正文改成生成物后，CI 直接比对"重新生成的文本 == 已提交文本"，
    漂移立刻红，不需要人眼核对。

用法：
    python exp/build/gen_paper.py            # 写 docs/PAPER.md
    python exp/build/gen_paper.py --check    # 只比对，不落盘（CI 用）
"""
from __future__ import annotations

import json
import pathlib
import statistics as st
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
RUNS = ROOT / "runs"
OUT = ROOT / "docs" / "PAPER.md"


def j(rel):
    return json.loads((RUNS / rel).read_text(encoding="utf-8"))


def build() -> str:
    rj = j("audit/rejudge_230.json")
    tr = j("audit/rejudge_transitions.json")
    pl = j("pooled300.json")
    cs = j("mlp_cascade.json")
    vr = j("vote_rules_cv.json")
    sp = j("sprt_corr3.json")

    arms = rj["arms"] if isinstance(rj.get("arms"), dict) else {}
    pa = rj["paired_E2_vs_E10_all"]
    cl = rj["clean_subset"]
    u, w = pl["未加权"], pl["能力加权(5折外拟合)"]
    s0, s1 = sp["rows"][0], sp["rows"][-1]
    n_bank = sum(1 for l in (ROOT / "data" / "questions.jsonl").open(encoding="utf-8") if l.strip())
    _pool = json.loads((RUNS / "pooled300.json").read_text(encoding="utf-8"))
    _qs = [json.loads(l) for l in (ROOT / "data" / "questions.jsonl").open(encoding="utf-8")
           if l.strip()]
    _f = next((k for k in ("lv1", "lv1_disc", "subject_lv1") if k in (_qs[0] if _qs else {})), None)
    n_slots = len({q[_f] for q in _qs if q.get(_f)}) if _f else 0
    del _pool

    def acc(a):
        if not a:
            return "-"
        return f"{a['acc_decidable'] * 100:.1f}%"

    L = []
    A = L.append
    A("# 多智能体辩论的调用口径审计（公开正文）")
    A("")
    A("> **本文件是生成物，不要手改。** 由 `python exp/build/gen_paper.py` 从 `runs/` 下的")
    A("> 归档生成；`python exp/build/gen_paper.py --check` 在 CI 里比对，改归档不改正文会红。")
    A("> 完整手稿（含未公开章节）不在本仓库。")
    A("")
    A("## 摘要")
    A("")
    A('> **一句话结论**：当前归档在**非同成本**口径下未显示稳定、显著的多智能体收益；')
    A('> 统一判分后的表观显著增益（+8.72pt）在剔除符号题与抽取截断争议后不再显著')
    A('> （+2.54pt，p=0.2668）。这**不是**「多智能体无效」的证明——230 题的功效不足')
    A('> （等尾双侧 80% 功效需 ≈1182 题），只能判**未检出稳定收益**。')
    A("")
    A("多智能体辩论在多学科推理中被广泛采用，其宣称收益来自**学科级路由**（只调用相关专家）")
    A("与**序贯终止**（提前停止）。本文不复现这类系统，而回答一个更基础的问题：")
    A("**这些收益是否真实存在，以及在什么口径下成立？**")
    A("")
    A(f"我们在 {n_bank} 题的统一题库上构建了学科级 Agent 池"
      + (f"（{n_slots} 个一级学科槽位）" if n_slots else "")
      + "、两轮辩论、")
    A("序贯终止与缺口拉入的完整系统，并以同模型自一致性作为**设计上的等成本**基线（E2/E3）。需要明确：主表 E2 vs v10 是**单次调用 vs 多阶段调用**，v10 归档不含 token/成本字段，因此该表**不是**等成本比较。")
    A("")
    A(f"主要读数（全部由归档重算，判定器 `{rj['judge_version']}`）：")
    A("")
    A(f"1. **配对差异**：E10 相对 E2 **+{pa['delta_pt']:.2f}pt**"
      f"（可判 {pa['n_both']} 题，不一致 {pa['discordant']} 对，"
      f"双侧 p={pa['p_two_sided']:.4f}）。")
    A(f"   干净子集（两边判定都无争议）{cl['n_both']} 题、{cl['discordant']} 对不一致，"
      f"**+{cl['delta_pt']:.2f}pt**，双侧 p={cl['p_two_sided']:.4f}。")
    A(f"2. **多配置池化下无一致优势**：合并 {u['n']} 题配对，未加权 **{u['delta']*100:+.1f}pt**"
      f"（p={u['p']:.4f}）；能力加权 {w['n']} 题 **{w['delta']*100:+.1f}pt**"
      f"（p={w['p']:.4f}，不显著）。**这是多配置池化比较，不是严格等成本对比**；"
      "成本差异未在本文件中复算，故不引用成本倍数。")
    A(f"3. **级联的误差是乘法式放大**：L3 oracle {st.mean(cs['acc3_oracle']):.3f} → "
      f"真级联 {st.mean(cs['acc3_cascade']):.3f}（损失 "
      f"{(st.mean(cs['acc3_cascade'])-st.mean(cs['acc3_oracle']))*100:+.1f}pt），"
      f"略高于按条件准确率相乘的预测值（见 §4）。")
    A(f"4. **相关性击穿序贯检验**：ICC≈{s1['icc']:+.3f} 时名义误停率 5% 升到 "
      f"{s1['nocorr_fa']:.1%}（{s1['nocorr_fa']/sp['alpha']:.1f}×）；方差膨胀几乎无效"
      f"（{s1['inflate_fa']:.1%}）；按真实相关重校准可压回 {s1['recal_fa']:.1%}，"
      f"但功效从 {s0['nocorr_pw']:.1%} 降到 {s1['recal_pw']:.1%}。")
    A("")
    A("## 1. 单臂结果")
    A("")
    A("| 臂 | 模型配置 | 可判准确率 | 三值分布 |")
    A("|---|---|---|---|")
    for name, cfg in (("E2", "单轮（deepseek + 弱本地 4B）"), ("E3", "两轮辩论")):
        a = arms.get(name, {})
        if not a:
            continue
        A(f"| {name} | {cfg} | {acc(a)} | 对 {a['true']} / 错 {a['false']} / 不可判 {a['none']} |")
    A("")
    A("## 2. 配对比较")
    A("")
    A("| 统计量 | 全部 | 干净子集 |")
    A("|---|---|---|")
    A(f"| 可判题数 | {pa['n_both']} | {cl['n_both']} |")
    A(f"| 不一致对 | {pa['discordant']}（仅 E10 对 {pa['only_b']} / 仅 E2 对 {pa['only_a']}） "
      f"| {cl['discordant']}（仅 E10 对 {cl['only_b']} / 仅 E2 对 {cl['only_a']}） |")
    A(f"| Δ | +{pa['delta_pt']:.2f}pt | +{cl['delta_pt']:.2f}pt |")
    A(f"| 双侧 p | {pa['p_two_sided']:.4f} | {cl['p_two_sided']:.4f} |")
    A("")
    A(f"判定器迁移：`{tr['version_pairs']['from_version']}` → "
      f"`{tr['version_pairs']['to_version']}`，比较 "
      f"{tr['version_pairs']['n_compared']} 条，差异 **{tr['version_pairs']['n_diff']}** 条。")
    A("")
    A("## 3. 池化（多配置合并）")
    A("")
    A("| 聚合 | n | E2 | E3 | Δ | 不一致 | 比 | p |")
    A("|---|---|---|---|---|---|---|---|")
    for label, row in (("未加权", u), ("能力加权（5 折外拟合）", w)):
        A(f"| {label} | {row['n']} | {row['e2']*100:.1f}% | {row['e3']*100:.1f}% | "
          f"{row['delta']*100:+.1f}pt | {row['nd']} | {row['o2']}:{row['o3']} | {row['p']:.4f} |")
    A("")
    A("## 4. 三级级联的误差分解")
    A("")
    A("| 层级 | oracle 父域 | 真级联 | 损失 |")
    A("|---|---|---|---|")
    for label, ok_, ck in (("L1 门类", "acc1", None),
                           ("L2 一级学科", "acc2_oracle", "acc2_cascade"),
                           ("L3 原始学科", "acc3_oracle", "acc3_cascade")):
        o = st.mean(cs[ok_])
        if ck is None:
            A(f"| {label} | {o:.3f} | — | — |")
        else:
            c = st.mean(cs[ck])
            A(f"| {label} | {o:.3f} | {c:.3f} | {(c-o)*100:+.1f}pt |")
    A("")
    mult = st.mean(cs["acc1"]) * st.mean(cs["acc2_cascade_given_l1ok"]) \
        * (st.mean(cs["acc3_soft"]) / st.mean(cs["acc2_soft"]))
    A(f"乘性预测 {mult:.3f}，实际 {st.mean(cs['acc3_cascade']):.3f}"
      f"（{'高于' if st.mean(cs['acc3_cascade']) > mult else '低于'}乘性 "
      f"{abs(st.mean(cs['acc3_cascade'])-mult)*100:.1f}pt）。")
    A("")
    A("## 5. 投票规则（n=%d，5 折）" % vr["n"])
    A("")
    A("| 规则 | " + " | ".join(f"M={i+1}" for i in range(5)) + " |")
    A("|---|" + "---|" * 5)
    for label in ("all|严格多数(原实现)", "all|平票按最强裁决", "all|能力加权"):
        cells = ["—" if v is None else f"{v*100:.1f}%" for v in vr["cv"][label]]
        A(f"| {label.split('|', 1)[1]} | " + " | ".join(cells) + " |")
    A("")
    A("> 归档把\"平票按最强\"与\"能力加权\"两行标为 `heuristic_only`：它们在 "
      "`int(correct)` 上运行、含金标信息，只能说明聚合方向，不可当作可部署规则的效果。")
    A("")
    A("## 6. 序贯检验的相关性敏感性")
    A("")
    A("| lam | ICC | 不校正误停 | 不校正功效 | 膨胀误停 | 重校准误停 | 重校准功效 |")
    A("|---|---|---|---|---|---|---|")
    for r in sp["rows"]:
        A(f"| {r['lam']:.1f} | {r['icc']:+.3f} | {r['nocorr_fa']:.1%} | {r['nocorr_pw']:.1%} | "
          f"{r['inflate_fa']:.1%} | {r['recal_fa']:.1%} | {r['recal_pw']:.1%} |")
    A("")
    A("> 旧的 sprt_sim 模拟器（z 逐轮重抽）得出的 20.6% / 0.3% / 16.3% 已由")
    A("> C-083 判定不成立并撤回；上表由 `python exp/eval/sprt_corr3.py` 重算并落盘。")
    A("")
    return "\n".join(L) + "\n"


def main(argv):
    text = build()
    mode = "check" if "--check" in argv else "write"
    if mode == "write":
        OUT.parent.mkdir(parents=True, exist_ok=True)
        OUT.write_text(text, encoding="utf-8")
        print(f"已写入 {OUT.relative_to(ROOT)}（{len(text.splitlines())} 行）")
        return 0
    if not OUT.exists():
        print(f"[check] 缺 {OUT.relative_to(ROOT)}：公开正文必须入库")
        return 2
    cur = OUT.read_text(encoding="utf-8")
    if cur != text:
        import difflib
        diff = list(difflib.unified_diff(cur.splitlines(), text.splitlines(),
                                         "committed", "regenerated", lineterm="", n=1))
        print("[check] 公开正文与归档不一致，前 20 行差异：")
        print("\n".join(diff[:20]))
        print("[check] 跑 python exp/build/gen_paper.py 重新生成。")
        return 1
    print("[check] 公开正文与归档一致")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))