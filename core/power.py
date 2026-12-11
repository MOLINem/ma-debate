# -*- coding: utf-8 -*-
"""配对符号检验的样本量：精确二项功效（单一口径，供全仓共用）。

C-083：旧实现散落三处且互相矛盾——

  * `exp/eval/check_recall_power.py` 的闭式解在 ratio=2/3 时 sqrt 参数为负，返回 nan，
    修 nan 时又把拒绝域的搜索方向写反，输出"需约 1 个不一致对 → 约 10 题"；
  * `exp/analyze/analyze_v4.py` 直接硬编码 `need_nd = 25`；
  * README 写 611 题（对应 d≈69，单侧）。

三处口径不同，谁也不是从"精确二项 + 声明检验方向"算出来的。本模块统一。

约定
----
* 检验统计量 X ~ Bin(d, p)，H0: p = 0.5，d = 不一致对数。
* `sided=2`（默认）：等尾双侧，拒绝域 P(X<=lo) <= alpha/2 或 P(X>=hi) <= alpha/2。
* `sided=1`：右尾单侧，拒绝域 P(X>=k) <= alpha。
* 功效按真比例 p 计算。
"""
from __future__ import annotations

import math


def _cdf(d: int, k: int) -> float:
    k = max(-1, min(d, k))
    return sum(math.comb(d, i) for i in range(0, k + 1)) / 2 ** d if k >= 0 else 0.0


def _sf(d: int, k: int) -> float:
    k = max(0, min(d + 1, k))
    return sum(math.comb(d, i) for i in range(k, d + 1)) / 2 ** d if k <= d else 0.0


def tails(d: int, alpha: float = 0.05, sided: int = 2):
    """返回拒绝域 (lo, hi)：X<=lo 或 X>=hi。None 表示该侧没有可用拒绝域。

    lo 取「满足 P(X<=lo) <= alpha/2 的最大 lo」；hi 取「满足 P(X>=hi) <= alpha/2 的最小 hi」。
    C-083：上一版 lo 取的是最小、hi 从 d 往下走到第一个满足就停（也就是 hi=d），
    等于只保留最极端一个点；再用 min(lo,d) 累加整个下尾，功效被加成 1.0。
    """
    a = alpha if sided == 1 else alpha / 2
    lo = None
    for k in range(0, d + 1):
        if _cdf(d, k) <= a + 1e-15:
            lo = k
        else:
            break
    hi = None
    for k in range(d, -1, -1):
        if _sf(d, k) <= a + 1e-15:
            hi = k
        else:
            break
    if sided == 1:
        lo = None
    return lo, hi


def power(d: int, p: float, alpha: float = 0.05, sided: int = 2) -> float:
    """在真比例 p 下，d 个不一致对落入拒绝域的概率。"""
    if d <= 0:
        return 0.0
    lo, hi = tails(d, alpha, sided)
    tot = 0.0
    for i in range(0, d + 1):
        pi = math.comb(d, i) * p ** i * (1 - p) ** (d - i)
        if (lo is not None and i <= lo) or (hi is not None and i >= hi):
            tot += pi
    return tot


def need_discordant(p_alt: float = 2 / 3, alpha: float = 0.05,
                    target_power: float = 0.8, sided: int = 2,
                    d_max: int = 5000) -> int:
    """达到目标功效所需的最少不一致对数。找不到返回 -1。"""
    if not (0.5 < p_alt < 1.0):
        return -1
    for d in range(1, d_max + 1):
        if power(d, p_alt, alpha, sided) >= target_power:
            return d
    return -1


def need_n(disc_rate: float, p_alt: float = 2 / 3, alpha: float = 0.05,
           target_power: float = 0.8, sided: int = 2):
    """由不一致率折算总题量；返回 (不一致对数, 总题量)。"""
    d = need_discordant(p_alt, alpha, target_power, sided)
    if d < 0 or not (0 < disc_rate <= 1):
        return d, float("inf")
    return d, d / disc_rate