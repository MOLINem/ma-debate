"""主判定：配对 Δ + bootstrap CI + McNemar + TOST（PREREG §6）。

用法：
  python exp/analyze/bootstrap_ci.py --c1 runs/arm600-c1-k8 --c2 runs/arm600-c2-k8

读两份 questions.jsonl，按 qid 配对；ITT 口径（correct=None 记 0）。
输出：acc1, acc2, delta_pp, CI95, McNemar p, TOST 判定（δ=3pt）。
"""
from __future__ import annotations

import argparse
import json
import math
import random
from pathlib import Path

DELTA_PT = 3.0   # δ（百分点）
B_BOOT = 10000
SEED = 20261228


def load(path: Path) -> dict:
    out = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            d = json.loads(line)
            out[d["qid"]] = d
    return out


def _bin(p: float, n: int, k: int) -> float:
    return math.comb(n, k) * (p ** k) * ((1 - p) ** (n - k))


def mcnemar_exact(b: int, c: int) -> float:
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    tail = sum(_bin(0.5, n, i) for i in range(0, k + 1))
    return min(1.0, 2 * tail)


def analyze(c1: dict, c2: dict, delta_pt: float = DELTA_PT, n_boot: int = B_BOOT) -> dict:
    qids = sorted(set(c1) & set(c2))
    if not qids:
        raise SystemExit("no paired qids")
    a1 = [1 if c1[q].get("correct") is True else 0 for q in qids]
    a2 = [1 if c2[q].get("correct") is True else 0 for q in qids]
    n = len(qids)
    acc1 = sum(a1) / n
    acc2 = sum(a2) / n
    delta = (acc2 - acc1) * 100.0
    b = sum(1 for x, y in zip(a1, a2) if x == 1 and y == 0)   # c1 对 c2 错
    c = sum(1 for x, y in zip(a1, a2) if x == 0 and y == 1)
    rng = random.Random(SEED)
    boots = []
    for _ in range(int(n_boot)):
        idx = [rng.randrange(n) for _ in range(n)]
        boots.append((sum(a2[i] for i in idx) - sum(a1[i] for i in idx)) / n * 100.0)
    boots.sort()
    lo = boots[int(0.025 * n_boot)]
    hi = boots[int(0.975 * n_boot)]
    p = mcnemar_exact(b, c)
    if lo > delta_pt:
        verdict = f"c2_wins (CI lo {lo:.2f} > +delta)"
    elif hi < -delta_pt:
        verdict = f"c1_wins (CI hi {hi:.2f} < -delta)"
    elif -delta_pt < lo and hi < delta_pt:
        verdict = "equivalent (CI within +/-delta, TOST pass)"
    else:
        verdict = "undecidable (CI spans +/-delta)"
    se = (sum((x - delta) ** 2 for x in boots) / len(boots)) ** 0.5
    return {"n_paired": n, "acc_c1": acc1, "acc_c2": acc2, "delta_pt": delta,
            "ci95_lo": lo, "ci95_hi": hi, "boot_se_pt": se,
            "discordant": {"c1_only": b, "c2_only": c},
            "mcnemar_p_two_sided": p, "delta_margin_pt": delta_pt,
            "verdict": verdict, "itt": True}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--c1", required=True)
    ap.add_argument("--c2", required=True)
    ap.add_argument("--delta", type=float, default=DELTA_PT)
    ap.add_argument("--boot", type=int, default=B_BOOT)
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    r = analyze(load(Path(a.c1) / "questions.jsonl"), load(Path(a.c2) / "questions.jsonl"),
                a.delta, a.boot)
    txt = json.dumps(r, ensure_ascii=False, indent=1)
    print(txt)
    if a.out:
        Path(a.out).write_text(txt, encoding="utf-8")


if __name__ == "__main__":
    main()