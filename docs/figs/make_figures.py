# -*- coding: utf-8 -*-
"""生成 README 配图（数据全部来自 runs/ 归档，不调用模型）。"""
import json, pathlib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = pathlib.Path(__file__).resolve().parents[2]
RUNS = ROOT / "runs"
OUT = pathlib.Path(__file__).resolve().parent

# ---------- 数据 ----------
ladder = json.loads((RUNS / "fairness_ladder.json").read_text(encoding="utf-8-sig"))

e2 = {r["qid"]: r for r in (RUNS / "stratum" / "per_q.jsonl").open(encoding="utf-8") and
      [json.loads(l) for l in (RUNS / "stratum" / "per_q.jsonl").open(encoding="utf-8")]}
v10 = [json.loads(l) for l in (RUNS / "stratum" / "v10_arm.jsonl").open(encoding="utf-8")]
pairs = [(e2[r["qid"]], r) for r in v10 if r["qid"] in e2]
groups = {}
for lab, want in (("same-neighbourhood\n(single discipline)", False),
                  ("cross-domain\n(needs 2+)", True)):
    sub = [(a, b) for a, b in pairs if a["cross"] == want]
    if not sub:
        continue
    groups[lab] = (
        sum(a["e2_ok"] for a, _ in sub) / len(sub),
        sum(b["e10_ok"] for _, b in sub) / len(sub),
        len(sub),
    )

# ---------- 画布 ----------
fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 4.2))

# 左：公平性阶梯
labels = ["E2 capped at 12 tok\n+ mismatched extraction",
          "unified extraction",
          "E2 given equal\nreasoning budget",
          "official protocol\n(n=230)"]
gaps = [r["gap_pt"] for r in ladder]
bars = ax1.bar(range(len(gaps)), gaps, color=["#c0392b", "#e67e22", "#f1c40f", "#27ae60"])
ax1.set_xticks(range(len(gaps)))
ax1.set_xticklabels(labels, fontsize=7.5)
ax1.set_ylabel("accuracy gap (percentage points)", fontsize=9)
ax1.set_title("Every fairness fix halves the effect", fontsize=11, pad=10)
for b, g in zip(bars, gaps):
    ax1.text(b.get_x() + b.get_width() / 2, g + 1, f"{g:+.1f}",
             ha="center", fontsize=10, fontweight="bold")
ax1.set_ylim(0, max(gaps) * 1.22)
ax1.spines[["top", "right"]].set_visible(False)

# 右：分层结果
if groups:
    names = list(groups)
    x = range(len(names))
    w = 0.36
    e2v = [groups[k][0] for k in names]
    e3v = [groups[k][1] for k in names]
    ns = [groups[k][2] for k in names]
    b1 = ax2.bar([i - w / 2 for i in x], e2v, w, label="single model", color="#95a5a6")
    b2 = ax2.bar([i + w / 2 for i in x], e3v, w, label="draft → verify → merge", color="#2980b9")
    ax2.set_xticks(list(x))
    ax2.set_xticklabels([f"{n}\nn={m}" for n, m in zip(names, ns)], fontsize=8)
    ax2.set_ylim(0.6, 1.0)
    ax2.set_ylabel("accuracy", fontsize=9)
    ax2.set_title("Neither stratum is significant (p = 0.194 / 0.250)",
                  fontsize=11, pad=10)
    for bars_ in (b1, b2):
        for b in bars_:
            ax2.text(b.get_x() + b.get_width() / 2, b.get_height() + 0.008,
                     f"{b.get_height():.3f}", ha="center", fontsize=8)
    ax2.legend(fontsize=8, frameon=False, loc="lower left", handlelength=1.2)
    ax2.spines[["top", "right"]].set_visible(False)

fig.suptitle("ma-debate: what the numbers actually say", fontsize=12.5, y=1.00)
fig.tight_layout()
out = OUT / "results_overview.png"
fig.savefig(out, dpi=160, bbox_inches="tight", facecolor="white")
print("saved", out, f"{out.stat().st_size/1024:.0f} KB")

