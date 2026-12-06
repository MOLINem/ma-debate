import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
"""Fig.5：四种配置下 E3−E2 的配对差值。"""
import json, pathlib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

RUNS = pathlib.Path(_R(r"runs"))
FIGS = pathlib.Path(_R(r"figs"))
plt.rcParams.update({"font.size": 9, "axes.grid": True, "grid.alpha": 0.3,
                     "figure.dpi": 160, "savefig.bbox": "tight"})
rows = json.loads((RUNS / "compare_runs.json").read_text(encoding="utf-8"))

labels, deltas, ps, ns, cols = [], [], [], [], []
for r in rows:
    pool = "with Kimi" if "含 Kimi" in r["run"] else "no Kimi"
    agg = "unweighted" if r["mode"] == "unweighted" else "ability-weighted"
    labels.append(f"{pool}\n{agg}")
    deltas.append(100 * r["delta"]); ps.append(r["p"]); ns.append(r["n"])
    cols.append("#d62728" if r["delta"] < 0 else "#2ca02c")

fig, ax = plt.subplots(figsize=(5.4, 3.2))
x = np.arange(len(labels))
bars = ax.bar(x, deltas, color=cols, alpha=0.85, width=0.6)
ax.axhline(0, color="k", lw=0.9)
for i, (d, p, n) in enumerate(zip(deltas, ps, ns)):
    ax.text(i, d + (0.5 if d >= 0 else -0.9), f"{d:+.1f}pt\np={p:.2f}\nn={n}",
            ha="center", va="bottom" if d >= 0 else "top", fontsize=7.5)
ax.set_xticks(x); ax.set_xticklabels(labels, fontsize=8)
ax.set_ylabel("E3 − E2 (accuracy, pp)")
ax.set_ylim(-8, 6)
ax.set_title("Architecture vs self-consistency at equal cost\n"
             "(negative = architecture worse)", fontsize=9)
fig.savefig(FIGS / "fig5_configs.png"); plt.close(fig)
print("Fig.5 ->", FIGS / "fig5_configs.png")
for l, d, p, n in zip(labels, deltas, ps, ns):
    print(f"  {l.replace(chr(10),' / '):34s} {d:+.1f}pt  p={p:.4f}  n={n}")
