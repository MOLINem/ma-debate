# -*- coding: utf-8 -*-
"""并列感知的 top-K 命中期望（C-087）。

用途：任何"按分数排序取前 K"的命中率，只要分数里有并列，`argsort` 的顺序就是
任意约定。`train_gate_l1` 的 surface 基线是一把 one-hot（命中门 1.0、其余全 0），
`np.argsort(-score)[:3]` 于是稳定地补上 DOORS 下标 0、1（哲学、经济学）——
这两个类一出现在目标里就算命中，`cross_hit3=0.3457` 有一部分是这么白送的。

这里给出并列随机打破下的**期望**概率，用超几何精确计算，不依赖任何排序约定。
"""
from math import comb
from typing import Iterable, Sequence

import numpy as np


def exp_hit(score: Sequence[float], tgt: Iterable[int], K: int) -> float:
    """top-K（K 个位置）里至少出现一个目标的期望概率。"""
    tgt = set(int(t) for t in tgt)
    if K <= 0 or not tgt:
        return 0.0
    sc = np.asarray(score, dtype=float)
    uniq = np.unique(sc)[::-1]
    taken, p_miss = 0, 1.0
    for v in uniq:
        group = np.where(sc == v)[0]
        n_g = len(group)
        t_g = len(set(group.tolist()) & tgt)
        slots = min(K - taken, n_g)
        if slots <= 0:
            break
        if t_g and slots < n_g:
            free = n_g - t_g
            p_miss *= (comb(free, slots) / comb(n_g, slots)) if free >= slots else 0.0
        elif t_g:
            return 1.0
        taken += slots
        if taken >= K:
            break
    return 1.0 - p_miss


def exp_all(score: Sequence[float], tgt: Iterable[int], K: int) -> float:
    """top-K 里**包含全部**目标的期望概率。"""
    tgt = set(int(t) for t in tgt)
    if not tgt:
        return 1.0
    sc = np.asarray(score, dtype=float)
    uniq = np.unique(sc)[::-1]
    taken, p, covered = 0, 1.0, 0
    for v in uniq:
        group = np.where(sc == v)[0]
        n_g = len(group)
        t_g = len(set(group.tolist()) & tgt)
        slots = min(K - taken, n_g)
        if slots <= 0:
            break
        if t_g:
            if slots >= n_g:
                covered += t_g                    # 整组入选，组内目标全覆盖
            elif slots >= t_g:
                p *= comb(n_g - t_g, slots - t_g) / comb(n_g, slots)
                covered += t_g
            else:
                return 0.0
        taken += slots
        if taken >= K:
            break
    # 还有目标没被前 K 覆盖到 -> 不可能"全部命中"（原实现这里漏了，返回 1.0）
    return p if covered >= len(tgt) else 0.0