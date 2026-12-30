"""云模型级联门控评估（100 题子集）：
  stage1: 4b 能「无歧义答对」→ 不走自选择，直接单模型回答（不做讨论，也不问 need_debate）
  stage2: 其余 → 让云自选择（need_debate=true → C2 辩论；false → C1 单模型）

用法：python exp\analyze\cascade_cloud_gate_eval.py
输出：runs\analysis\cascade_cloud_gate_eval.json
"""
from __future__ import annotations

import collections
import json
import math
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def jl(p):
    p = ROOT / p
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()] if p.exists() else []


def mcnemar(b, c):
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    return min(1.0, 2 * sum(math.comb(n, i) * 0.5 ** n for i in range(k + 1)))


def main():
    sub = json.loads((ROOT / "runs/probe_cloud_signals/subset100.json").read_text(encoding="utf-8"))["qids"]
    c1 = {d["qid"]: d for d in jl("runs/arm600-c1-k8/questions.jsonl")}
    c2 = {d["qid"]: d for d in jl("runs/arm600-c2-k8/questions.jsonl")}
    b4 = {d["qid"]: d for d in jl("runs/probe4b_baseline/results.jsonl")}
    nd_rows = {d["qid"]: d for d in jl("runs/probe_cloud_need/results.jsonl")}
    cons = collections.defaultdict(list)
    for d in jl("runs/probe4b_signals/consensus.jsonl"):
        cons[d["qid"]].append(d)
    conf = {d["qid"]: d for d in jl("runs/probe4b_signals/confnum.jsonl")}
    smp = collections.defaultdict(list)
    for d in jl("runs/arm600-c1-k8/samples.jsonl"):
        smp[d["qid"]].append(d)

    ks = [q for q in sub if q in c1 and q in c2 and q in nd_rows and nd_rows[q].get("need_debate") is not None]
    n = len(ks)
    ok1 = np.array([1.0 if c1[q].get("correct") is True else 0.0 for q in ks])
    ok2 = np.array([1.0 if c2[q].get("correct") is True else 0.0 for q in ks])
    nd = np.array([1.0 if nd_rows[q]["need_debate"] else 0.0 for q in ks])
    # cloud 单次（一个 slot）的期望正确率：8 个 slot 的平均
    single = np.array([sum(1 for s in smp[q] if s.get("ok") is True) / max(1, len(smp[q])) for q in ks])
    b4ok = np.array([1.0 if b4[q].get("correct") is True else 0.0 for q in ks])

    def bms(q):
        rs = cons.get(q, []); v = [r.get("norm_answer") for r in rs if r.get("norm_answer")]
        if not rs or not v:
            return 0.0
        return collections.Counter(v).most_common(1)[0][1] / len(rs)

    bmsv = np.array([bms(q) for q in ks])
    confv = np.array([float(conf.get(q, {}).get("confidence_100") or 0) for q in ks])

    gates = {
        "oracle_4b_correct": b4ok == 1,
        "b_ms>=1": bmsv >= 1,
        "b_ms>=1&conf>=90": (bmsv >= 1) & (confv >= 90),
        "conf>=90": confv >= 90,
        "b_ms>=0.8": bmsv >= 0.8,
    }

    out = {"n": n, "acc_C1_8vote": round(float(ok1.mean()), 3), "acc_C2": round(float(ok2.mean()), 3),
           "acc_cloud_single(slot mean)": round(float(single.mean()), 3),
           "need_debate_rate": round(float(nd.mean()), 3), "policies": {}}

    def rec(name, used):
        acc = used.mean()
        b = int(((ok1 == 1) & (used == 0)).sum()); c = int(((ok1 == 0) & (used == 1)).sum())
        out["policies"][name] = {"acc": round(float(acc), 3), "delta_pt_vs_C1": round(float(acc - ok1.mean()) * 100, 2),
                                 "b": b, "c": c, "mcnemar_p": round(float(mcnemar(b, c)), 4)}

    rec("all_C1", ok1)
    rec("all_C2", ok2)
    rec("self_select_only(need->C2 else C1)", np.where(nd == 1, ok2, ok1))
    rec("self_select_else_single", np.where(nd == 1, ok2, single))
    for nm, g in gates.items():
        # stage1: g -> 直接单模型（用 C1 8 票 当“单模型回答”）；else -> 自选择
        used = np.where(g, ok1, np.where(nd == 1, ok2, ok1))
        rec(f"cascade[{nm}|single=C1_8vote]", used)
        used2 = np.where(g, single, np.where(nd == 1, ok2, single))
        rec(f"cascade[{nm}|single=slot]", used2)
        for k in (f"cascade[{nm}|single=C1_8vote]", f"cascade[{nm}|single=slot]"):
            out["policies"][k]["stage1_rate"] = round(float(g.mean()), 3)
    print(json.dumps(out, ensure_ascii=False, indent=1))
    (ROOT / "runs/analysis/cascade_cloud_gate_eval.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()