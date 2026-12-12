# -*- coding: utf-8 -*-
"""复算 ToT 官方仓库归档日志的统计量（结构 + 分数），不调用任何模型。

用法：
    git clone --depth 1 https://github.com/princeton-nlp/tree-of-thought-llm /tmp/tot
    python exp/eval/audit_tot_logs.py --repo-path /tmp/tot

输出：
  - text 每步 (ys, new_ys, select_new_ys) 的分布（作者 100 条轨迹）
  - text 的 accs 分布（零值计数，只报告事实，不推断原因）
  - CoT 对照的 infos[0]['r'] 总和/均值
  - game24 对照的前沿宽度分布
"""
import argparse
import collections
import json
import pathlib
import sys

TEXT = "logs/text/gpt-4_1.0_generate_sample_select_greedy_sample5_start0_end100.json"
COT = "logs/text/gpt-4_1.0_naive_cot_sample_10_start0_end100.json"
G24 = "logs/game24/gpt-4_0.7_propose1_value3_greedy5_start900_end1000.json"


def _load(root, rel):
    p = pathlib.Path(root) / rel
    if not p.exists():
        print(f"  [跳过] 缺少 {rel}")
        return None
    return json.loads(p.read_text(encoding="utf-8"))


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo-path", required=True, help="ToT 官方仓库 clone 的根目录")
    a = ap.parse_args(argv)
    root = pathlib.Path(a.repo_path)

    print("== text（n_select_sample=1）==")
    d = _load(root, TEXT)
    if d:
        shapes = collections.Counter(
            tuple((len(s["ys"]), len(s["new_ys"]), len(s["select_new_ys"])) for s in r["steps"])
            for r in d)
        print(f"  轨迹数 {len(d)}；每步形状分布 {dict(shapes)}")
        widths = collections.Counter(tuple(len(s["select_new_ys"]) for s in r["steps"]) for r in d)
        print(f"  保留前沿序列分布 {dict(widths)}")
        accs = [r["accs"][0] if r.get("accs") else None for r in d]
        print(f"  accs 取值分布 {dict(collections.Counter(accs))}（仅报告事实，不推断原因）")

    print("== CoT 对照 ==")
    c = _load(root, COT)
    if c:
        rs = [r["infos"][0]["r"] for r in c if r.get("infos")]
        print(f"  n={len(rs)} sum={sum(rs):.1f} mean={sum(rs)/len(rs):.3f}"
              f"（每题第一个样本，不是 best-of-10 最佳值）")

    print("== game24 对照（n_select_sample=5）==")
    g = _load(root, G24)
    if g:
        widths = collections.Counter(tuple(len(s["select_new_ys"]) for s in r["steps"]) for r in g)
        print(f"  轨迹数 {len(g)}；保留前沿序列分布 {dict(widths)}")
        ex = g[0]
        print(f"  例如 idx={ex['idx']}："
              f"{[(len(s['ys']), len(s['new_ys']), len(s['select_new_ys'])) for s in ex['steps']]}")
    print("\n结论口径：以上是上游归档的事实统计；结构判据（b=1 即唯一路径）由 audit_tot_sim.py 独立复现。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
