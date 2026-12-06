import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
"""生成论文图 1-4。英文标注（避免中文字体缺失）。"""
import json, pathlib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

FIGS = pathlib.Path(_R(r"figs")); FIGS.mkdir(parents=True, exist_ok=True)
RUNS = pathlib.Path(_R(r"runs"))
plt.rcParams.update({"font.size": 9, "axes.grid": True, "grid.alpha": 0.3,
                     "figure.dpi": 160, "savefig.bbox": "tight"})

# ---------- Fig 1: M sweep ----------
sw = json.loads((RUNS / "msweep.json").read_text(encoding="utf-8"))
Ms = sorted(int(k) for k in sw["sweep"])
mean, best, worst = [], [], []
for M in Ms:
    accs = [a for _, a in sw["sweep"][str(M)]]
    mean.append(np.mean(accs)); best.append(max(accs)); worst.append(min(accs))
fig, ax = plt.subplots(figsize=(4.6, 3.0))
ax.plot(Ms, [b * 100 for b in best], "o-", color="#1f77b4", label="best subset")
ax.plot(Ms, [m * 100 for m in mean], "s--", color="#444", label="mean over subsets")
ax.plot(Ms, [w * 100 for w in worst], "^:", color="#d62728", label="worst subset")
ax.axhline(best[0] * 100, color="#1f77b4", lw=0.8, ls=":", alpha=0.6)
ax.annotate("M=1 and M=3 tie at 77.7%\n(3x cost, zero gain)", xy=(3, 77.7),
            xytext=(1.4, 84), fontsize=7.5,
            arrowprops=dict(arrowstyle="->", lw=0.7))
ax.annotate("M=3 to M=5: −11.7pt", xy=(5, 66), xytext=(3.1, 44), fontsize=7.5,
            arrowprops=dict(arrowstyle="->", lw=0.7))
ax.set_xlabel("number of voting members M"); ax.set_ylabel("accuracy (%)")
ax.set_xticks(Ms); ax.set_ylim(20, 92); ax.legend(fontsize=7.5, loc="lower left")
ax.set_title(f"Coverage has non-monotonic value (n={sw['n']})", fontsize=9)
fig.savefig(FIGS / "fig1_msweep.png"); plt.close(fig)

# ---------- Fig 2: phi heatmap ----------
fc = json.loads((RUNS / "final_compose.json").read_text(encoding="utf-8"))
AG, PH = fc["agents"], np.array(fc["phi"], float)
short = ["math", "phys", "cs", "stat", "kimi"]
fig, ax = plt.subplots(figsize=(4.0, 3.4))
im = ax.imshow(PH, cmap="RdBu_r", vmin=-0.2, vmax=0.8)
ax.set_xticks(range(len(AG))); ax.set_yticks(range(len(AG)))
ax.set_xticklabels(short); ax.set_yticklabels(short)
for i in range(len(AG)):
    for j in range(len(AG)):
        ax.text(j, i, f"{PH[i,j]:.2f}", ha="center", va="center",
                fontsize=8, color="white" if abs(PH[i, j]) > 0.5 else "black")
ax.set_title(f"Pairwise error correlation φ (n={fc['n']})\nsame-cluster 0.60 vs cross-cluster 0.38",
             fontsize=8.5)
ax.grid(False)
fig.colorbar(im, ax=ax, shrink=0.8, label="φ")
fig.savefig(FIGS / "fig2_phi.png"); plt.close(fig)

# ---------- 转录数据（来源见 provenance）----------
sim = {
 "_provenance": "transcribed from exp/sprt_corr3.py output; rerun that script to regenerate",
 "icc": [0.085, 0.154, 0.240, 0.377, 0.488, 0.550],
 "nocorr_fa": [7.88, 11.04, 16.00, 17.44, 18.80, 20.60],
 "nocorr_pw": [98.6, 96.8, 90.7, 80.3, 69.9, 59.4],
 "inflate_fa": [7.40, 9.76, 12.32, 14.36, 16.72, 16.88],
 "recal_fa": [6.24, 5.32, 7.32, 4.60, 1.92, 0.32],
 "recal_pw": [97.9, 96.2, 88.8, 69.3, 36.6, 16.3],
 "rulers": [2.89, 2.80, 3.06, 3.28, 4.20, 9.50],
 "runlog": {"nocorr": [4.14, 4.02, 3.72, 3.40, 3.18, 2.47],
            "recal": [4.14, None, None, None, None, 9.50]},
}
(RUNS / "sprt_sim.json").write_text(json.dumps(sim, ensure_ascii=False, indent=1), encoding="utf-8")
fact = {
 "_provenance": "transcribed from exp/factorial_acc.py output",
 "arms": ["A no-opt generic", "B opt generic", "C no-opt letter", "D opt letter"],
 "extract": [40.0, 100.0, 96.7, 100.0],
 "accuracy": [10.0, 86.7, 26.7, 86.7],
}
(RUNS / "factorial_acc.json").write_text(json.dumps(fact, ensure_ascii=False, indent=1), encoding="utf-8")

# ---------- Fig 3: SPRT ----------
fig, (a1, a2) = plt.subplots(1, 2, figsize=(7.4, 3.0))
x = sim["icc"]
a1.axhline(5, color="k", lw=0.9, ls="--", label="nominal α = 5%")
a1.plot(x, sim["nocorr_fa"], "o-", color="#d62728", label="no correction")
a1.plot(x, sim["inflate_fa"], "s-", color="#ff7f0e", label="boundary inflation")
a1.plot(x, sim["recal_fa"], "^-", color="#2ca02c", label="recalibrated likelihood")
a1.axvline(0.336, color="#1f77b4", lw=0.9, ls=":", label="measured ICC = 0.336")
a1.set_xlabel("ICC among members"); a1.set_ylabel("empirical false-accept rate (%)")
a1.set_title("Correlation breaks SPRT;\ninflation barely helps", fontsize=9)
a1.legend(fontsize=7, loc="upper left")
a2.plot(x, sim["nocorr_pw"], "o-", color="#d62728", label="no correction")
a2.plot(x, sim["recal_pw"], "^-", color="#2ca02c", label="recalibrated")
a2.set_xlabel("ICC among members"); a2.set_ylabel("power (%)")
a2.set_title("Recalibration restores α\nbut destroys power", fontsize=9)
a2.legend(fontsize=7)
fig.savefig(FIGS / "fig3_sprt.png"); plt.close(fig)

# ---------- Fig 4: 2x2 ----------
fig, ax = plt.subplots(figsize=(4.8, 3.0))
xx = np.arange(4); w = 0.36
ax.bar(xx - w / 2, fact["extract"], w, label="extraction success", color="#9ecae1")
ax.bar(xx + w / 2, fact["accuracy"], w, label="accuracy", color="#08519c")
for i in range(4):
    ax.text(xx[i] - w / 2, fact["extract"][i] + 1.5, f"{fact['extract'][i]:.0f}",
            ha="center", fontsize=7)
    ax.text(xx[i] + w / 2, fact["accuracy"][i] + 1.5, f"{fact['accuracy'][i]:.0f}",
            ha="center", fontsize=7)
ax.axhline(25, color="#d62728", lw=0.8, ls=":", label="chance (4 options) = 25%")
ax.set_xticks(xx); ax.set_xticklabels([a.replace(" ", "\n", 1) for a in fact["arms"]], fontsize=7.5)
ax.set_ylabel("%"); ax.set_ylim(0, 112); ax.legend(fontsize=7, loc="upper left")
ax.set_title("Extraction rate can mask accuracy\n(arm C: 96.7% extracted, 26.7% correct)", fontsize=8.5)
fig.savefig(FIGS / "fig4_extract_vs_acc.png"); plt.close(fig)

print("生成完成:")
for f in sorted(FIGS.glob("*.png")):
    print(f"  {f.name:26s} {f.stat().st_size/1024:6.0f} KB")
