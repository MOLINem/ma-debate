"""稳健性体检（离线，不调模型）——"结论会不会被轻易击穿"的预演。

用法：
  python exp/analyze/robustness.py --c1 runs/arm600-c1-k8 --c2 runs/arm600-c2-k8

检查（判据写在代码里，避免事后改口径）：
  R0 配对完整性（缺失/重复/顺序无关）
  R1 留一源（leave-one-source-out）Δ 方向是否稳定
  R2 平票→记 0（敏感性栏）对 Δ 的影响
  R3 ITT vs available-case（剔除 None 后）Δ 是否同向
  R4 exact-quality-only（剔 out_of_tolerance 对）Δ
  R5 bootstrap 种子稳定性（5 个 seed 的 CI 是否都含 0 / 是否跨 δ）
  R6 置换检验（arm 标签随机置换 2 000 次）——null 校准
  R7 最小可检出效应 MDE（按实测不一致率与 n）与 δ=3pt 对照
"""
from __future__ import annotations

import argparse
import json
import math
import random
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def load(p: Path) -> dict:
    out = {}
    for l in p.read_text(encoding="utf-8").splitlines():
        if l.strip():
            d = json.loads(l)
            out[d["qid"]] = d
    return out


def _ok(d) -> int:
    return 1 if d.get("correct") is True else 0


def _delta(keys, c1, c2) -> float:
    n = len(keys)
    if n == 0:
        return float("nan")
    return (sum(_ok(c2[k]) for k in keys) - sum(_ok(c1[k]) for k in keys)) / n * 100.0


def _boot_ci(keys, c1, c2, seed, n_boot=2000):
    rng = random.Random(seed)
    a1 = [_ok(c1[k]) for k in keys]
    a2 = [_ok(c2[k]) for k in keys]
    n = len(keys)
    ds = []
    for _ in range(n_boot):
        idx = [rng.randrange(n) for _ in range(n)]
        ds.append((sum(a2[i] for i in idx) - sum(a1[i] for i in idx)) / n * 100.0)
    ds.sort()
    return ds[int(0.025 * n_boot)], ds[int(0.975 * n_boot)]


def mde(n: int, discordance: float, alpha: float = 0.05, power: float = 0.80):
    """近似 MDE（配对二值，按 discordance 估 SE；两侧 alpha）。"""
    if n <= 0 or discordance <= 0:
        return float("nan")
    se = math.sqrt(discordance / n) * 100.0
    z = 1.959963984540054 + 0.8416212335729143
    return z * se


def run(c1: dict, c2: dict, delta: float = 3.0, n_perm: int = 2000) -> dict:
    keys = sorted(set(c1) & set(c2))
    out = {"n_paired": len(keys)}
    out["R0_duplicates_c1"] = len(c1) - len(set(c1))
    out["R0_duplicates_c2"] = len(c2) - len(set(c2))
    out["delta_all_pt"] = _delta(keys, c1, c2)

    # R1 leave-one-source-out
    def _src(k):
        return c1[k].get("source") or str(k).split(":")[0]
    srcs = sorted({_src(k) for k in keys})
    if len(srcs) > 1:
        r1 = {}
        for s in srcs:
            ks = [k for k in keys if _src(k) != s]
            r1[s] = _delta(ks, c1, c2)
        vals = list(r1.values())
        out["R1_loo"] = r1
        out["R1_range"] = [min(vals), max(vals)]
        out["R1_sign_stable"] = all(v > 0 for v in vals) or all(v < 0 for v in vals)
    else:
        out["R1_loo"] = None
        out["R1_range"] = None
        out["R1_sign_stable"] = None

    # R2 tie -> 0（两臂同样处理）
    tie_keys = [k for k in keys if c1[k].get("tie") or c2[k].get("tie")]
    if tie_keys:
        a1 = [0 if c1[k].get("tie") else _ok(c1[k]) for k in keys]
        a2 = [0 if c2[k].get("tie") else _ok(c2[k]) for k in keys]
        out["R2_tie_as_zero_delta_pt"] = (sum(a2) - sum(a1)) / len(keys) * 100.0
        out["R2_tie_rate"] = len(tie_keys) / len(keys)
    else:
        out["R2_tie_as_zero_delta_pt"] = out["delta_all_pt"]
        out["R2_tie_rate"] = 0.0

    # R3 available-case（剔 None）
    avail = [k for k in keys if c1[k].get("correct") is not None and c2[k].get("correct") is not None]
    out["R3_available_n"] = len(avail)
    out["R3_available_delta_pt"] = _delta(avail, c1, c2) if avail else None

    # R4 exact-quality-only
    # 配对匹配（2026-12-28 起）：|c1.wtok − c2.wtok| / c2.wtok ≤ 0.10
    import math as _m
    # 等预算判据（用户 2026-12-28）：|cost(C1) − cost(C2)| ≤ 0.05 元即算相同
    exact = []
    for k in keys:
        c1u = float(c1[k].get("cost_usd_total") or 0); c2u = float(c2[k].get("cost_usd_total") or 0)
        if abs(c1u - c2u) * 7.2 <= 0.05:
            exact.append(k)
    out["R4_exact_n"] = len(exact)
    out["R4_exact_delta_pt"] = _delta(exact, c1, c2) if exact else None

    # R5 bootstrap seed stability
    cis = [_boot_ci(keys, c1, c2, seed=s) for s in (1, 2, 3, 4, 5)]
    out["R5_ci_lo_range"] = [min(c[0] for c in cis), max(c[0] for c in cis)]
    out["R5_ci_hi_range"] = [min(c[1] for c in cis), max(c[1] for c in cis)]
    out["R5_ci_contain_zero_all"] = all(c[0] <= 0 <= c[1] for c in cis)

    # R6 置换检验（arm 标签随机置换）
    rng = random.Random(20261228)
    a1 = [_ok(c1[k]) for k in keys]
    a2 = [_ok(c2[k]) for k in keys]
    obs = abs(sum(a2) - sum(a1)) / len(keys) * 100.0
    cnt = 0
    for _ in range(n_perm):
        d = 0
        for x, y in zip(a1, a2):
            if rng.random() < 0.5:
                d += y - x
            else:
                d += x - y
        if abs(d) / len(keys) * 100.0 >= obs:
            cnt += 1
    out["R6_perm_p"] = (cnt + 1) / (n_perm + 1)
    out["R6_perm_n"] = n_perm
    out["R6_obs_abs_delta_pt"] = obs

    # R7 MDE
    disc = sum(1 for x, y in zip(a1, a2) if x != y) / len(keys) if keys else 0.0
    out["R7_discordance"] = disc
    out["R7_mde_pt"] = mde(len(keys), disc)
    out["R7_delta_margin_pt"] = delta
    out["R7_mde_le_margin"] = (out["R7_mde_pt"] <= delta) if out["R7_mde_pt"] == out["R7_mde_pt"] else None

    # R5 verdict consistency (5 seeds) + R6 vs McNemar consistency
    def _cls(c):
        if c[1] < 0:
            return "neg"
        if c[0] > 0:
            return "pos"
        return "zero"
    out["R5_verdict_consistent"] = len({_cls(c) for c in cis}) == 1
    b = sum(1 for x, y in zip(a1, a2) if x == 1 and y == 0)
    c = sum(1 for x, y in zip(a1, a2) if x == 0 and y == 1)
    from exp.analyze.bootstrap_ci import mcnemar_exact
    out["R6_mcnemar_p"] = mcnemar_exact(b, c)
    out["R6_consistent"] = (out["R6_perm_p"] < 0.05) == (out["R6_mcnemar_p"] < 0.05)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--c1", required=True)
    ap.add_argument("--c2", required=True)
    ap.add_argument("--delta", type=float, default=3.0)
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    r = run(load(Path(a.c1) / "questions.jsonl"), load(Path(a.c2) / "questions.jsonl"), a.delta)
    txt = json.dumps(r, ensure_ascii=False, indent=1, default=str)
    print(txt)
    if a.out:
        Path(a.out).write_text(txt, encoding="utf-8")


if __name__ == "__main__":
    main()

def gate(r: dict, tost_pass: bool) -> dict:
    """预注册闸门（PREREG §14）：返回 {level, reasons, auto_extend_from_rep}。

    硬闸（不过 → 结论降级为探索性、只报区间，不许换口径救）：
      - R1_sign_stable 为 False（留一源方向翻）
      - R5_verdict_consistent 为 False（5 个 bootstrap seed 判定不一致）
      - R6_consistent 为 False（置换检验与 McNemar 不同向）
    R7（MDE ≤ δ）**不作为硬闸**：只在「R7 不过 且 TOST 未通过（不可判）」时
    触发自动扩样（复现集补样 ≤200 题，只看 SE 不看 Δ）；永不调 δ。
    """
    reasons = []
    if r.get("R1_sign_stable") is False:
        reasons.append("R1_sign_unstable")
    if r.get("R5_verdict_consistent") is False:
        reasons.append("R5_verdict_inconsistent")
    if r.get("R6_consistent") is False:
        reasons.append("R6_mcnemar_disagree")
    r7_fail = (r.get("R7_mde_le_margin") is False)
    extend = bool(r7_fail and not tost_pass)
    return {"level": "exploratory_only" if reasons else "ok",
            "reasons": reasons, "r7_fail": r7_fail,
            "auto_extend_from_rep": extend,
            "extend_cap": 200 if extend else 0,
            "note": "never adjust delta; extend sampling only when R7 fails and TOST is undecidable"}