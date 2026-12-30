# -*- coding: utf-8 -*-
"""生成论文三张图：门控 AUC 排序、链长曲线、温度阶梯。"""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False

ROOT = Path(r"G:\ma-debate")
FIG = ROOT / "docs" / "thesis" / "v3" / "figures"
FIG.mkdir(parents=True, exist_ok=True)

# ---------- fig1: 门控信号 AUC ----------
sig = [
    ("云 logprob (T=1.0, n=100)", .828, "other"),
    ("C1 采样行为 (21 维)", .82, "behavior"),
    ("C1 采样行为 (7 维)", .787, "behavior"),
    ("语义熵 maxshare(反)", .734, "text"),
    ("语义熵 H", .703, "text"),
    ("云 consensus", .661, "other"),
    ("云 confnum", .647, "other"),
    ("self-critique 文本", .631, "text"),
    ("题面 TF-IDF", .618, "text"),
    ("字符 CNN", .607, "text"),
    ("4b confnum", .607, "other"),
    ("4b consensus", .568, "other"),
    ("字符 Transformer", .555, "text"),
    ("云 reflect", .550, "other"),
    ("4b 扰动一致性", .537, "other"),
    ("云 need_debate", .512, "other"),
    ("4b reflect", .487, "other"),
]
sig.sort(key=lambda x: x[1])
names = [s[0] for s in sig]; vals = [s[1] for s in sig]
col = {"behavior": "#d62728", "text": "#1f77b4", "other": "#9e9e9e"}
colors = [col[s[2]] for s in sig]
fig, ax = plt.subplots(figsize=(7.5, 5.2))
bars = ax.barh(names, vals, color=colors)
ax.axvline(0.5, color="k", lw=.8, ls="--")
ax.set_xlim(0.45, 0.9)
ax.set_xlabel("AUC（对 y = C1 错）")
ax.set_title("门控信号 AUC：只有采样行为（及 logprob）过线", fontsize=11)
for b, v in zip(bars, vals):
    ax.text(v + .004, b.get_y() + b.get_height() / 2, f"{v:.3f}", va="center", fontsize=7)
plt.tight_layout()
plt.savefig(FIG / "fig1_gate_auc.png", dpi=160)
plt.close()

# ---------- fig2: 链长曲线 ----------
x = [120, 300, 600, 1000, 2000, 4000]
y = [21.7, 25.0, 34.2, 59.2, 88.3, 97.5]
fig, ax = plt.subplots(figsize=(6.2, 3.6))
ax.plot(range(len(x)), y, marker="o", color="#1f77b4")
for i, (xx, yy) in enumerate(zip(x, y)):
    ax.annotate(f"{yy}%", (i, yy), textcoords="offset points", xytext=(0, 6), ha="center", fontsize=8)
ax.set_xticks(range(len(x))); ax.set_xticklabels([str(v) for v in x])
ax.set_xlabel("要点字数（C1 推理原文截断，无答案行）")
ax.set_ylabel("4b 被带对率 (%)")
ax.set_ylim(0, 105)
ax.set_title("链长曲线：120 题，4b 错 & C1 对（答案可见组 100%）", fontsize=10)
plt.tight_layout()
plt.savefig(FIG / "fig2_chain_length.png", dpi=160)
plt.close()

# ---------- fig3: 温度阶梯 ----------
temps = ["0.3", "0.6", "0.9"]
anyc = [39.5, 37.2, 60.5]
tot = [35, 40, 60]
fig, ax = plt.subplots(figsize=(4.8, 3.6))
bars = ax.bar(temps, anyc, color=["#4c72b0", "#55a868", "#c44e52"], width=.55)
for b, v, tt in zip(bars, anyc, tot):
    ax.text(b.get_x() + b.get_width() / 2, v + 1.5, f"{v:.1f}%\n(命中 {tt})", ha="center", fontsize=8)
ax.set_xlabel("温度 T（k=8 次采样）")
ax.set_ylabel("any_correct (%)")
ax.set_ylim(0, 80)
ax.set_title("温度阶梯（43 道 pass@k 命中题重采）", fontsize=10)
plt.tight_layout()
plt.savefig(FIG / "fig3_temp_ladder.png", dpi=160)
plt.close()
print("figs saved:", [p.name for p in FIG.glob("*.png")])