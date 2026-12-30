"""一键分析（离线）：审计 → 主判定 → 稳健性 → 旁路报告 → 敏感性。

用法（最简）：
  python scripts/analyze_all.py --c1 runs/arm600-c1-k8 --c2 runs/arm600-c2-k8

可选：--probe runs/probe4b/results.jsonl --out runs/analysis
输出：runs/analysis/{audit,bootstrap,robustness,probe_metrics,sensitivity}.json
     并打印一页摘要（Δ / CI / 判定 / 稳健性闸门 / 旁路指标）。
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from exp.analyze.bootstrap_ci import analyze as boot_analyze   # noqa: E402
from exp.analyze.robustness import gate, run as rob_run        # noqa: E402
from exp.eval.audit_new_runs import audit                      # noqa: E402


def _jl(p: Path):
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


def _load_run(p: Path):
    return {d["qid"]: d for d in _jl(p / "questions.jsonl")}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--c1", required=True)
    ap.add_argument("--c2", required=True)
    ap.add_argument("--probe", default="runs/probe4b/results.jsonl")
    ap.add_argument("--out", default="runs/analysis")
    ap.add_argument("--delta", type=float, default=3.0)
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)

    c1, c2 = _load_run(Path(a.c1)), _load_run(Path(a.c2))
    res = {}

    res["audit"] = [audit(Path(a.c1)), audit(Path(a.c2))]
    b = boot_analyze(c1, c2, a.delta)
    res["bootstrap"] = b
    r = rob_run(c1, c2, a.delta)
    tost_pass = b["verdict"].startswith("equivalent")
    r["gate"] = gate(r, tost_pass)
    res["robustness"] = r

    # 旁路（有结果才跑）
    probe_path = Path(a.probe)
    if probe_path.exists() and probe_path.stat().st_size > 0:
        for script, extra in (("exp/analyze/probe_report.py",
                               ["--runs", a.c1, a.c2, "--results", a.probe, "--out", str(out / "probe")]),
                              ("exp/analyze/sensitivity.py",
                               ["--c1", a.c1, "--c2", a.c2, "--table", str(out / "probe" / "table.csv"),
                                "--out", str(out / "sensitivity.json")])):
            subprocess.run([sys.executable, str(ROOT / script)] + extra, check=False)
        pm = out / "probe" / "metrics.json"
        if pm.exists():
            res["probe_metrics"] = json.loads(pm.read_text(encoding="utf-8"))

    for k in ("audit", "bootstrap", "robustness"):
        (out / f"{k}.json").write_text(json.dumps(res[k], ensure_ascii=False, indent=1), encoding="utf-8")

    print("=" * 72)
    print(f"n={b['n_paired']}  acc(C1)={b['acc_c1']:.4f}  acc(C2)={b['acc_c2']:.4f}  Δ={b['delta_pt']:+.2f}pt")
    print(f"CI95=[{b['ci95_lo']:+.2f}, {b['ci95_hi']:+.2f}]  McNemar p={b['mcnemar_p_two_sided']:.4g}  TOST δ={a.delta}pt")
    print("判定:", b["verdict"])
    print("稳健性闸门:", r["gate"]["level"], r["gate"]["reasons"],
          "| R7_mde_le_margin =", r["R7_mde_le_margin"], "| auto_extend =", r["gate"]["auto_extend_from_rep"])
    for k in ("R1_sign_stable", "R5_verdict_consistent", "R6_consistent", "R6_perm_p",
              "R2_tie_rate", "R3_available_delta_pt", "R7_mde_pt"):
        print(f"   {k} = {r.get(k)}")
    if res.get("probe_metrics"):
        print("旁路:", json.dumps(res["probe_metrics"], ensure_ascii=False))
    print("输出:", out.resolve())
    print("=" * 72)


if __name__ == "__main__":
    main()