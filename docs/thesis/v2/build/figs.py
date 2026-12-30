# -*- coding: utf-8 -*-
"""生成论文插图。"""
import pathlib, math
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei"]
plt.rcParams["axes.unicode_minus"] = False
OUT = pathlib.Path(r"G:\ma-debate\docs\thesis\v2\figs")
OUT.mkdir(parents=True, exist_ok=True)

# ---------------- 图3-1 审计流程 ----------------
def fig_flow():
    fig, ax = plt.subplots(figsize=(7.2, 6.4))
    ax.set_xlim(0, 10); ax.set_ylim(0, 10); ax.axis("off")

    steps = [
        ("1  列出全部中间量\n及其计算式", 8.6),
        ("2  去掉测试\n终值是否改变", 7.1),
        ("3  未改变者按五类分栏\n冻结型须给不冻结敏感度", 5.5),
        ("4  承重者报条件数\n分段：带内有限 / 阈值无界", 3.9),
        ("5  对审计工具本身施加\n三类强制校验", 2.3),
        ("结论：承重环集合\n+ 不承重原因", 0.75),
    ]
    for txt, y in steps:
        fc = "#eaf2fb" if y > 1 else "#e8f6ec"
        box = FancyBboxPatch((2.0, y - 0.62), 6.0, 1.24,
                             boxstyle="round,pad=0.06,rounding_size=0.12",
                             linewidth=1.1, edgecolor="#2c5f8a" if y > 1 else "#2e7d4f",
                             facecolor=fc)
        ax.add_patch(box)
        ax.text(5.0, y, txt, ha="center", va="center", fontsize=10.2)

    for i in range(len(steps) - 1):
        y1 = steps[i][1] - 0.64
        y2 = steps[i + 1][1] + 0.66
        ax.add_patch(FancyArrowPatch((5.0, y1), (5.0, y2),
                                     arrowstyle="-|>", mutation_scale=16,
                                     linewidth=1.2, color="#444444"))
    # 回退箭头
    ax.add_patch(FancyArrowPatch((8.1, 5.5), (8.1, 7.1),
                                 connectionstyle="arc3,rad=-0.45",
                                 arrowstyle="-|>", mutation_scale=14,
                                 linewidth=1.0, color="#b03a2e", linestyle="--"))
    ax.text(9.35, 6.3, "判定为\n冻结型时\n回退补敏感度", ha="center", va="center",
            fontsize=8.4, color="#b03a2e")
    p = OUT / "fig3_1_audit_flow.png"
    fig.savefig(p, dpi=200, bbox_inches="tight", facecolor="white")
    plt.close(fig); print("  ", p.name)

# ---------------- 图3-2 临界曲线 ----------------
def fig_curve():
    B, k, phi_c = 3.8, 3, 0.38
    N_same = 11
    cover = k / (1 + (k - 1) * phi_c)          # 1.705
    def neff_same(phi): return N_same / (1 + (N_same - 1) * phi)
    phi_star = (N_same / cover - 1) / (N_same - 1)        # 0.439

    phis = [i / 1000 for i in range(100, 801)]
    vals = [neff_same(p) for p in phis]

    fig, ax = plt.subplots(figsize=(7.0, 4.2))
    ax.plot(phis, vals, color="#c0392b", lw=2.2, label="反复采样的等效独立数 $N_{eff}(B,\\varphi_{same})$")
    ax.axhline(cover, color="#2471a3", lw=2.2, ls="-",
               label=f"覆盖的等效独立数 = {cover:.3f}")
    ax.axvline(phi_star, color="#7d3c98", lw=1.4, ls=":")

    ax.fill_between(phis, vals, cover, where=[v < cover for v in vals],
                    color="#1e8449", alpha=0.11)
    ax.fill_between(phis, vals, cover, where=[v > cover for v in vals],
                    color="#c0392b", alpha=0.09)

    ax.plot([phi_star], [cover], "o", color="#7d3c98", ms=7, zorder=5)
    ax.annotate(f"临界 $\\varphi^*$ = {phi_star:.3f}",
                xy=(phi_star, cover), xytext=(0.145, cover + 0.42),
                fontsize=10, color="#7d3c98",
                arrowprops=dict(arrowstyle="->", color="#7d3c98", lw=1.1,
                                connectionstyle="arc3,rad=-0.25"))

    ax.text(0.20, 2.86, "此区间反复采样更优\n→ 覆盖失效", fontsize=10, color="#922b21", va="top")
    ax.text(0.60, 1.10, "此区间覆盖更优\n→ 覆盖有效", fontsize=10, color="#1e8449", va="bottom")
    ax.set_xlabel("同一模型内的错误相关度 $\\varphi_{same}$", fontsize=10.5)
    ax.set_ylabel("等效独立判断数 $N_{eff}$", fontsize=10.5)
    ax.set_xlim(0.10, 0.80); ax.set_ylim(1.0, 3.2)
    ax.grid(alpha=0.25, ls="--")
    ax.legend(fontsize=9, frameon=False, loc="upper right")
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    p = OUT / "fig3_2_critical_curve.png"
    fig.savefig(p, dpi=200, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print("  ", p.name, f"(phi*={phi_star:.4f})")

# ---------------- 图5-1 系统架构 ----------------
def fig_arch():
    fig, ax = plt.subplots(figsize=(7.4, 5.6))
    ax.set_xlim(0, 10); ax.set_ylim(0, 10); ax.axis("off")

    def box(x, y, w, h, txt, fc="#ffffff", ec="#333333", fs=9.6, bold=False):
        ax.add_patch(FancyBboxPatch((x, y), w, h,
                     boxstyle="round,pad=0.05,rounding_size=0.10",
                     linewidth=1.1, edgecolor=ec, facecolor=fc))
        ax.text(x + w/2, y + h/2, txt, ha="center", va="center", fontsize=fs,
                fontweight="bold" if bold else "normal")

    def arrow(x1, y1, x2, y2, c="#444444"):
        ax.add_patch(FancyArrowPatch((x1, y1), (x2, y2), arrowstyle="-|>",
                     mutation_scale=15, linewidth=1.2, color=c))

    box(3.6, 8.7, 2.8, 0.85, "输入题目", fc="#f4f6f7", bold=True)
    box(3.0, 7.2, 4.0, 0.85, "第一级　门类判定（13 类）", fc="#eaf2fb")
    box(2.4, 5.7, 5.2, 0.85, "第二级　一级学科判定（85 槽位）", fc="#eaf2fb")
    box(3.0, 4.2, 4.0, 0.85, "第三级　原始学科映射", fc="#eaf2fb")
    box(1.6, 2.7, 2.6, 0.85, "动态成员数 M\n（逆辛普森指数）", fc="#fdf3e3", fs=9.0)
    box(5.6, 2.7, 2.8, 0.85, "概念覆盖\n缺口检测", fc="#fdf3e3", fs=9.0)

    box(0.5, 0.7, 4.2, 1.15, "结构 A　分工 + 代码汇总\n（多判据题）", fc="#e8f6ec", fs=9.0)
    box(5.2, 0.7, 4.2, 1.15, "结构 B　草稿 + 分域校验\n（串行派生链）", fc="#e8f6ec", fs=9.0)

    arrow(5.0, 8.7, 5.0, 8.05)
    arrow(5.0, 7.2, 5.0, 6.55)
    arrow(5.0, 5.7, 5.0, 5.05)
    arrow(4.2, 4.2, 3.0, 3.55)
    arrow(5.8, 4.2, 7.0, 3.55)
    arrow(2.9, 2.7, 2.6, 1.85)
    arrow(7.0, 2.7, 7.3, 1.85)

    ax.text(0.15, 9.6, "三层路由", fontsize=9.5, color="#1a5276", fontweight="bold")
    ax.text(0.15, 3.05, "组织方式", fontsize=9.5, color="#7e5109", fontweight="bold")
    ax.text(0.15, 1.95, "输出结构", fontsize=9.5, color="#196f3d", fontweight="bold")
    p = OUT / "fig5_1_architecture.png"
    fig.savefig(p, dpi=200, bbox_inches="tight", facecolor="white")
    plt.close(fig); print("  ", p.name)

print("生成插图：")
fig_flow(); fig_curve(); fig_arch()
