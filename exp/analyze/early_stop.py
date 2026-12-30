"""早停曲线（探索性）：用 C1 的 8 次采样模拟「一致度够了就停」。

回答教师第 3 问「什么时候应该停止推理」。不改预注册、不调模型、纯离线。

用法：
  python exp/analyze/early_stop.py                      # 默认 runs/arm600-c1-k8
  python exp/analyze/early_stop.py --out runs/analysis/early_stop.json
输出：固定 k 的 frontier（k=1..8）+ 阈值停表（thr）× 平均采样数/acc/wtok + 重复票统计。
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from core.judge import judge   # noqa: E402


def jl(p):
    return [json.loads(l) for l in Path(p).read_text(encoding="utf-8").splitlines() if l.strip()]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--c1", default="runs/arm600-c1-k8")
    ap.add_argument("--out", default="runs/analysis/early_stop.json")
    ap.add_argument("--seed", type=int, default=20261228)
    a = ap.parse_args()

    bank = {d["qid"]: d for d in jl(ROOT / "data" / "questions.jsonl")}
    byq = defaultdict(list)
    for s in jl(ROOT / a.c1 / "samples.jsonl"):
        byq[s["qid"]].append(s)

    def top(ans_seq):
        """返回 (众数答案, 是否平票)。只看非 None 票。"""
        v = [x for x in ans_seq if x is not None]
        if not v:
            return None, False
        c = Counter(v)
        m = c.most_common()
        tie = len(m) > 1 and m[0][1] == m[1][1]
        return m[0][0], tie

    def judge_ans(ans, qid):
        g = bank[qid]
        if ans is None:
            return False
        at = g.get("answer_type") or "numeric"
        nc = len(g.get("choices") or []) or None
        ok, _ = judge(ans, g.get("gold"), answer_type=at, n_choices=nc)
        return ok is True

    # 固定 k 的前沿
    frontier = []
    for k in range(1, 9):
        ok = 0; n = 0; wt = 0.0
        for q, ss in byq.items():
            ss = sorted(ss, key=lambda x: x.get("slot", 0))[:k]
            ans, tie = top([s.get("extracted") for s in ss])
            ok += 1 if judge_ans(ans, q) else 0
            n += 1
            wt += sum(float(s.get("wtok") or 0) for s in ss)
        frontier.append({"k": k, "acc": round(ok / n, 4), "mean_wtok": round(wt / n, 1),
                         "total_wtok": int(wt)})

    # 阈值停
    stops = []
    for thr in (0.5, 0.6, 0.75, 0.8, 1.0):
        ok = 0; n = 0; used = 0; wt = 0.0
        for q, ss in byq.items():
            seq = []
            for s in sorted(ss, key=lambda x: x.get("slot", 0)):
                seq.append(s)
                v = [x.get("extracted") for x in seq if x.get("extracted") is not None]
                if v and len(seq) >= 2:
                    ans, tie = top(v)
                    share = max(Counter(v).values()) / len(v)
                    if (not tie) and share >= thr:
                        break
            used += len(seq)
            wt += sum(float(s.get("wtok") or 0) for s in seq)
            ans, _ = top([s.get("extracted") for s in seq])
            ok += 1 if judge_ans(ans, q) else 0
            n += 1
        stops.append({"thr": thr, "mean_samples": round(used / n, 2), "acc": round(ok / n, 4),
                      "total_wtok": int(wt),
                      "token_save_pct": round((1 - wt / max(1, frontier[-1]["total_wtok"])) * 100, 1)})

    # 重复票统计
    nom = 0; tot = 0; first_hit = 0; nq = 0
    for q, ss in byq.items():
        ss = sorted(ss, key=lambda x: x.get("slot", 0))
        ans_list = [s.get("extracted") for s in ss]
        ans, _ = top(ans_list)
        if ans is None:
            continue
        nom += sum(1 for x in ans_list if x == ans); tot += len(ans_list); nq += 1
        if ans_list and ans_list[0] == ans:
            first_hit += 1
    dup = {"mode_vote_share": round(nom / tot, 3) if tot else None,
           "first_sample_is_majority": round(first_hit / nq, 3) if nq else None,
           "n": nq}

    out = {"frontier": frontier, "stop_by_threshold": stops, "duplicate_votes": dup,
           "note": "探索性；C1 同源 self-consistency；阈值停的 acc 用 core/judge 对 gold 判，None 记错"}
    print(json.dumps(out, ensure_ascii=False, indent=1))
    p = ROOT / a.out
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print("saved ->", p)


if __name__ == "__main__":
    main()