import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
"""核对论文中的分析类数字（相关性/M扫描/投票规则/缺口精度/SPRT模拟/合并对照）。"""
import sys, json, pathlib, collections
from math import comb
sys.path.insert(0, _ROOT_S)
import numpy as np
from core import verdict, corr, stop

R = pathlib.Path(_R(r"runs"))
OK = FAIL = 0
def check(name, got, want, tol=0.0):
    global OK, FAIL
    if isinstance(want, (list, tuple)):
        good = (len(got) == len(want) and
                all(abs(float(g) - float(w)) <= tol for g, w in zip(got, want)))
    elif isinstance(want, str):
        good = str(got) == want
    else:
        good = abs(float(got) - float(want)) <= tol
    OK += good; FAIL += (not good)
    print(f"  {'PASS' if good else 'FAIL'}  {name:44s} 实测={got}  声称={want}")

# ---- 1. ICC / phi ----
fc = json.loads((R / "final_compose.json").read_text(encoding="utf-8"))
PH = np.array(fc["phi"], float)
AG = fc["agents"]; n = fc["n"]
icc = corr.icc21
Y = []
qmap = {}
for line in open(_R(r"data\questions.jsonl"), encoding="utf-8"):
    q = json.loads(line); qmap[q["qid"]] = q
icc_dir = R / "icc-probe"
rows = []
for f in icc_dir.glob("*.json"):
    if f.name == "icc.json": continue
    j = json.loads(f.read_text(encoding="utf-8"))
    if "qid" in j: rows.append(j)
M = []
for j in rows:
    c = j.get("correct") or {}
    if any(c.get(a) is None for a in AG[:4]): continue
    M.append([1.0 if c.get(a) else 0.0 for a in AG[:4]] + [np.nan])
print("=" * 96); print("一、相关性"); print("=" * 96)
CL = {"a_math":"ds","a_phys":"ds","a_cs":"loc","a_stat":"loc","a_kimi":"ki"}
same, cross = [], []
for i in range(len(AG)):
    for j2 in range(i+1, len(AG)):
        v = PH[i][j2]
        (same if CL[AG[i]] == CL[AG[j2]] else cross).append(v)
check("同簇 phi 均值", round(float(np.mean(same)), 2), 0.60, 0.02)
check("跨簇 phi 均值", round(float(np.mean(cross)), 2), 0.38, 0.02)
check("phi 矩阵对称", bool(np.allclose(PH, PH.T)), True)
check("ICC 记录存在", (R/"icc-probe"/"icc.json").exists(), True)

# ---- 2. M 扫描 / 投票规则 ----
vr = json.loads((R / "vote_rules.json").read_text(encoding="utf-8"))
print("\n" + "=" * 96); print("二、M 扫描与投票规则（n=94）"); print("=" * 96)
check("样本 n", vr["n"], 94)
c = vr["curves"]
for name, want in (("strict majority (as implemented)", [77.7, 67.0, 77.7, 63.8, 66.0]),
                   ("ties broken by strongest", [77.7, 77.7, 77.7, 75.5, 66.0]),
                   ("ability-weighted (logit)", [77.7, 77.7, 83.0, 83.0, 85.1])):
    got = [round(x*100, 1) for x in c[name]]
    check(f"{name[:28]} 曲线", got, want, 0.05)

# ---- 3. 合并 300 题 ----
print("\n" + "=" * 96); print("三、v4+v4b 合并（n=277）"); print("=" * 96)
po = json.loads((R / "pooled300.json").read_text(encoding="utf-8"))
check("配对 n", po["未加权"]["n"], 277)
check("未加权 Δ(pt)", round(100*po["未加权"]["delta"], 1), -3.6, 0.05)
check("未加权 p", round(po["未加权"]["p"], 3), 0.121, 0.001)
check("能力加权 Δ(pt)", round(100*po["能力加权"]["delta"], 1), 2.9, 0.05)
check("能力加权 p", round(po["能力加权"]["p"], 3), 0.152, 0.001)

# ---- 4. 缺口精度 ----
print("\n" + "=" * 96); print("四、缺口检测精度"); print("=" * 96)
gp = json.loads((R / "gap_precision.json").read_text(encoding="utf-8"))
check("原始层 精确率", round(gp["precision"]*100, 1), 0.0, 0.05)
check("原始层 召回率", round(gp["recall"]*100, 1), 0.0, 0.05)
check("原始层 TP", gp["tp"], 0)
check("原始层 FP", gp["fp"], 48)
gf = json.loads((R / "gap_fix_attempt.json").read_text(encoding="utf-8"))
check("门类层 最优精确率", round(gf["best"]["precision"]*100, 1), 6.1, 0.05)
check("门类层 最优召回率", round(gf["best"]["recall"]*100, 1), 37.5, 0.05)

# ---- 5. SPRT 模拟 ----
print("\n" + "=" * 96); print("五、SPRT 相关性模拟"); print("=" * 96)
sm = json.loads((R / "sprt_sim.json").read_text(encoding="utf-8"))
check("无相关 误停率", sm["nocorr_fa"][0], 7.88, 0.01)
check("强相关 误停率", sm["nocorr_fa"][-1], 20.60, 0.01)
check("膨胀后 误停率", sm["inflate_fa"][-1], 16.88, 0.01)
check("重校准 误停率", sm["recal_fa"][-1], 0.32, 0.01)
check("重校准 功效", sm["recal_pw"][-1], 16.3, 0.05)
bd = corr.inflate_boundaries(0.05, 0.10, 2.0, 0.336)
check("ICC=0.336 时 A'", round(bd["A_prime"], 3), 3.341, 0.002)

# ---- 6. v4 成员准确率 ----
print("\n" + "=" * 96); print("六、v4 成员准确率"); print("=" * 96)
va = json.loads((R / "v4_analysis.json").read_text(encoding="utf-8"))
ma = va["memacc"]
check("a_math", round(ma["a_math"]*100, 1), 77.3, 0.05)
check("a_phys", round(ma["a_phys"]*100, 1), 74.5, 0.05)
check("a_stat", round(ma["a_stat"]*100, 1), 53.3, 0.05)
check("a_cs", round(ma["a_cs"]*100, 1), 48.1, 0.05)

# ---- 7. 参数校准 ----
print("\n" + "=" * 96); print("七、参数校准（params.json）"); print("=" * 96)
pa = json.loads((R / "params.json").read_text(encoding="utf-8"))
check("K", pa["K"], 30)
check("M 窗口", pa["M_window"], 5)
check("N_e2", pa["N_e2"], 3)
check("n_distractors", pa["n_distractors"], 1)
check("K=30 覆盖率(<0.95)", pa["K_curve"]["30"], 0.873, 0.001)

print("\n" + "=" * 96)
print(f"核对：PASS {OK}   FAIL {FAIL}")
print("=" * 96)
