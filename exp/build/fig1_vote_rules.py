import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
"""重画 Fig.1：三种投票规则下的 M 曲线。"""
import json, pathlib, itertools, sys
sys.path.insert(0, _ROOT_S)
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from core import verdict

RUNS = pathlib.Path(_R(r"runs"))
FIGS = pathlib.Path(_R(r"figs"))
plt.rcParams.update({"font.size": 9, "axes.grid": True, "grid.alpha": 0.3,
                     "figure.dpi": 160, "savefig.bbox": "tight"})

icc = {}
for f in (RUNS / "icc-probe").glob("*.json"):
    if f.name == "icc.json":
        continue
    j = json.loads(f.read_text(encoding="utf-8"))
    if "qid" in j: icc[j["qid"]] = j
ki = {json.loads(f.read_text(encoding="utf-8"))["qid"]:
      json.loads(f.read_text(encoding="utf-8")) for f in (RUNS / "kimi120").glob("*.json")}

AG = ["a_math", "a_phys", "a_cs", "a_stat", "a_kimi"]
rows = []
for q in sorted(set(icc) & set(ki)):
    c = icc[q].get("correct") or {}
    if any(c.get(a) is None for a in AG[:4]): continue
    kv = ki[q].get("val")
    if kv is None: continue
    ck, _, _, _ = verdict.judge_from_text("numeric", "答案：" + str(kv), icc[q]["gold"])
    if ck is None: continue
    r = {a: int(bool(c.get(a))) for a in AG[:4]}; r["a_kimi"] = int(bool(ck))
    rows.append(r)
n = len(rows)
ACC = {a: float(np.mean([r[a] for r in rows])) for a in AG}

def strict(sub):
    return sum(1 for r in rows if sum(r[a] for a in sub) * 2 > len(sub)) / n
def tiebest(sub):
    ok = 0
    for r in rows:
        y = [a for a in sub if r[a]]; no = [a for a in sub if not r[a]]
        if len(y) > len(no): ok += 1
        elif len(y) == len(no) and y and no:
            ok += (max(ACC[a] for a in y) > max(ACC[a] for a in no))
    return ok / n
def weighted(sub):
    w = {a: np.log(ACC[a] / (1 - ACC[a])) for a in sub}
    return sum(1 for r in rows
               if sum(w[a] for a in sub if r[a]) > sum(w[a] for a in sub if not r[a])) / n

Ms = list(range(1, 6))
curves = {}
for name, fn in (("strict majority (as implemented)", strict),
                 ("ties broken by strongest", tiebest),
                 ("ability-weighted (logit)", weighted)):
    curves[name] = [max(fn(s) for s in itertools.combinations(AG, m)) for m in Ms]

fig, ax = plt.subplots(figsize=(4.9, 3.1))
styles = ["o--", "s-.", "^-"]
colors = ["#d62728", "#ff7f0e", "#2ca02c"]
for (name, ys), st, cl in zip(curves.items(), styles, colors):
    ax.plot(Ms, [y * 100 for y in ys], st, color=cl, label=name, lw=1.4)
ax.annotate("−10.6pt artefact of\neven-M tie handling", xy=(2, 67.0), xytext=(2.15, 72.5),
            fontsize=7, arrowprops=dict(arrowstyle="->", lw=0.7))
ax.annotate("+7.4pt over best single", xy=(5, 85.1), xytext=(3.15, 87.5), fontsize=7,
            arrowprops=dict(arrowstyle="->", lw=0.7))
ax.set_xlabel("number of voting members M"); ax.set_ylabel("accuracy (%)")
ax.set_xticks(Ms); ax.set_ylim(60, 91); ax.legend(fontsize=7, loc="lower left")
ax.set_title(f"Coverage value depends on the voting rule (n={n})", fontsize=9)
fig.savefig(FIGS / "fig1_msweep.png"); plt.close(fig)

(RUNS / "vote_rules.json").write_text(json.dumps(
    {"n": n, "acc": ACC, "M": Ms,
     "curves": {k: [float(x) for x in v] for k, v in curves.items()}},
    ensure_ascii=False, indent=1), encoding="utf-8")
print("Fig.1 重画完成")
for k, v in curves.items():
    print("  " + k + ": " + "  ".join(f"{x:.1%}" for x in v))
