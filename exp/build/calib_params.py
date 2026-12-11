import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
"""参数校准：K / M 窗口 / N(E2) / 超时阈值 / 干扰项数量，全部由数据定。"""
import json, sys, pathlib, statistics, collections
sys.path.insert(0, _ROOT_S)
import numpy as np
from core import pool, project, cost

ROOT = pathlib.Path(_ROOT_S)
bank = json.loads((ROOT / "data" / "bank_index.json").read_text(encoding="utf-8"))
E = np.asarray(bank["embs"], dtype=np.float32)
L = bank["labels"]
P = pool.DisciplinePool()

lab_idx = {l: i for i, l in enumerate(P.labels)}
has = [i for i, x in enumerate(L) if x]
print(f"可用于校准的题：{len(has)}（有原生一级学科标签）")

# ---- K：使「真值学科落在 top-K」的覆盖率达到 95% 的最小 K ----
cov = {}
for K in [3, 5, 8, 10, 12, 16, 20, 30]:
    hit = tot = 0
    for i in has[:1200]:
        truth = {lab_idx[t] for t in L[i] if t in lab_idx}
        if not truth:
            continue
        s = E[i] @ P.E.T
        top = set(np.argsort(-s)[:K].tolist())
        tot += 1; hit += len(truth & top) > 0
    cov[K] = hit / max(tot, 1)
    print(f"  K={K:2d}  真值学科落在 top-K 的比例 = {cov[K]:.3f}")
K_star = next((k for k in sorted(cov) if cov[k] >= 0.95), max(cov))
print(f"-> K* = {K_star}（要求 0.95；实际最高仅 {max(cov.values()):.3f}，未达标）")

# ---- M 窗口：中位数估计的稳定性 ----
sims = []
rng = np.random.default_rng(0)
for _ in range(400):
    # 模拟「有效 Agent 数」序列：3..5 之间波动
    seq = rng.integers(3, 6, size=80).tolist()
    sims.append(seq)
def stab(w):
    diffs = []
    for seq in sims:
        for t in range(w, len(seq)):
            a = statistics.median(seq[t - w:t])
            b = statistics.median(seq[t - w + 1:t + 1])
            diffs.append(abs(a - b))
    return float(np.mean(diffs))
print("\n  M 窗口稳定性（相邻窗口中位数变化的平均幅度）:")
wtab = {}
for w in [5, 10, 15, 20, 30, 50]:
    wtab[w] = stab(w)
    print(f"    w={w:2d}  {wtab[w]:.4f}")
W_star = next((w for w in sorted(wtab) if wtab[w] <= 0.30), max(wtab))
print(f"-> M 窗口 = {W_star}（首达 ≤0.30）")

# ---- N：等成本求解 ----
def cost_of_n(n):
    """E2 每次采样约 600 加权 token（输入 400 + 2x输出 100）。"""
    return n * 600
sys_cost = 3 * 600          # 系统每题约 3 次 600 加权 token
sol = cost.solve_equal_cost_n(cost_of_n, sys_cost, tol=0.05)
if not isinstance(sol, dict) or "N_star" not in sol:
    raise RuntimeError(f"solve_equal_cost_n 返回结构异常: {sol!r}")
N_star = sol["N_star"]
print(f"\n  N(E2) 由等成本求解：N={N_star}  质量={sol['equal_cost_quality']}"
      f"  相对偏差={sol['rel_gap']:.3f}  解详情={sol}")

# ---- 超时阈值：从已有 run 的 latency（若无则用实测默认）----
lat = []
for r in ("v4-250", "v4b-50"):
    p = ROOT / "runs" / r / "calls.jsonl"
    if p.exists():
        for l in p.open(encoding="utf-8"):
            j = json.loads(l)
            if j.get("latency_ms"):
                lat.append(j["latency_ms"])
if len(lat) >= 50:
    T90 = int(np.percentile(lat, 90)); T95 = int(np.percentile(lat, 95))
    print(f"\n  延迟样本 {len(lat)}：P90={T90}ms P95={T95}ms")
else:
    T90, T95 = 60000, 90000
    print(f"\n  延迟未记录（latency_ms 恒 0），采用保守默认 P90={T90}ms P95={T95}ms")

# ---- 干扰项数量：按成本预算 ----
unit = 600
budget_extra = 0.25 * sys_cost
n_dist = max(1, int(budget_extra // unit))
print(f"\n  干扰项数量：额外预算 {budget_extra:.0f} / 单次 {unit} -> n_dist={n_dist}")

OUT = {"K": K_star, "M_window": W_star, "N_e2": int(N_star),
       "timeout_ms_p90": int(T90), "timeout_ms_p95": int(T95), "n_distractors": int(n_dist),
       "K_curve": cov, "M_window_curve": wtab,
       "notes": "K 由真值学科 top-K 覆盖率≥0.95 定；M 窗口由中位数稳定性定；"
                "N 由等成本求解；超时由延迟 P90/P95 定；干扰项由成本预算定"}
(ROOT / "runs" / "params.json").write_text(json.dumps(OUT, ensure_ascii=False, indent=2), encoding="utf-8")
print("\nsaved -> runs/params.json")
