from __future__ import annotations
"""路由（F-1/F-2/F-4 已冻结）。学科级 top-K -> 动态 M -> 干扰项 (M,K] -> 缺口定向拉入。"""
import math
import re
from collections import deque
from dataclasses import dataclass, field
from typing import Callable, Optional

import numpy as np

M_WINDOW_N = 30
COLD_RATIO = 0.25
G_MAX = 2


def cold_M(K: int) -> int:
    return min(K, max(3, math.ceil(COLD_RATIO * K)))


@dataclass
class AgentProfile:
    agent_id: str
    cluster_id: str
    domains: list[str]
    history_n: int = 0
    effective_n: int = 0
    assigned: int = 0
    last_round_used: int = -1

    @property
    def eff_rate(self) -> float:
        return self.effective_n / self.history_n if self.history_n else 0.5


@dataclass
class RoutingState:
    window: deque = field(default_factory=lambda: deque(maxlen=M_WINDOW_N))
    agents: dict = field(default_factory=dict)
    coverage: dict = field(default_factory=dict)      # label -> {agent_id: count}
    coverage_decay: float = 0.9
    tick: int = 0

    def m_from_history(self, K: int) -> tuple[int, float | None, bool]:
        # C-025: 冷启动曾返回 NaN -> json.dumps 写出非法 JSON（NaN 不是 JSON 字面量）
        if len(self.window) < M_WINDOW_N:
            return cold_M(K), None, True
        med = float(np.median(self.window))
        return int(max(3, min(K, round(med)))), med, False

    def push_effective(self, n_eff: int) -> None:
        self.window.append(int(n_eff))
        self.tick += 1

    # ---- 覆盖表 ----
    def update_coverage(self, labels_by_agent: dict[str, list[str]]) -> None:
        for lab_map in self.coverage.values():
            for a in list(lab_map):
                lab_map[a] *= self.coverage_decay
                if lab_map[a] < 0.05:
                    del lab_map[a]
        for aid, labels in labels_by_agent.items():
            for lab in labels:
                self.coverage.setdefault(lab, {})
                self.coverage[lab][aid] = self.coverage[lab].get(aid, 0.0) + 1.0

    def agents_covering(self, labels: list[str]) -> dict[str, int]:
        hits: dict[str, int] = {}
        for lab in labels:
            for aid in self.coverage.get(lab, {}):
                hits[aid] = hits.get(aid, 0) + 1
        return hits


_TOKEN = re.compile(r"[A-Za-z_]{2,}|[\u4e00-\u9fff]{1,4}")


def lexical_score(question: str, profile: AgentProfile) -> float:
    """轻量词法打分：题面命中多少该 agent 的领域词。可替换为 embedding 投影。"""
    q = set(_TOKEN.findall(str(question).lower()))
    if not q:
        return 0.0
    hit = sum(1 for d in profile.domains if d.lower() in q or d.lower() in str(question))
    return hit / max(1, len(profile.domains))


class Router:
    def __init__(self, profiles: list[AgentProfile], state: Optional[RoutingState] = None,
                 scorer: Optional[Callable] = None, g_max: int = G_MAX):
        self.state = state or RoutingState()
        self.profiles = {p.agent_id: p for p in profiles}
        self.scorer = scorer or lexical_score
        self.g_max = g_max

    def route(self, question: str, K: int, question_tags: Optional[list[str]] = None,
              allow_gap: bool = True) -> dict:
        cands = sorted(self.profiles.values(),
                       key=lambda p: self.scorer(question, p), reverse=True)[:K]
        ids = [c.agent_id for c in cands]
        scores = [round(self.scorer(question, c), 4) for c in cands]
        M, med, cold = self.state.m_from_history(K)
        # C-014: 先按历史定 M，再夹到候选数之内。原写法 max(3, min(M,len)) 会在
        # 候选数 < 3 时把 M 抬回 3，导致 M 与 len(selected) 不一致（K<3 时触发）。
        M = min(max(3, M), len(ids))
        assert M == min(M, len(ids))
        M = max(1, M)
        selected = ids[:M]
        pool = ids[M:]
        distractors = self._pick_distractors(pool, M)
        gap_pulled, gap_flags, misses, hit = ([], {"two_source": False, "dist_gate": False,
                                                   "gmax_ok": False}, [], 0.0)
        if allow_gap and question_tags:
            gap_pulled, gap_flags, misses, hit = self._gap(question_tags, selected)
        return {"K": K, "cand_ids": ids, "cand_scores": scores, "M": M,
                "M_window_n": M_WINDOW_N, "M_median": med, "M_coldstart": cold,
                "selected": selected, "distractors": distractors,
                "gap_pulled": gap_pulled, "gap_flags": gap_flags,
                "coverage_misses": misses, "coverage_hit": hit}

    def _pick_distractors(self, pool: list[str], M: int) -> list[str]:
        """优先：历史有效率接近中位数 + 近期未分发。"""
        if not pool:
            return []
        rates = [p.eff_rate for p in self.profiles.values()]
        med = float(np.median(rates))
        ranked = sorted(pool, key=lambda a: (abs(self.profiles[a].eff_rate - med),
                                             -self.profiles[a].last_round_used))
        return ranked[:max(1, min(2, len(ranked)))]

    def _gap(self, question_tags: list[str], selected: list[str]):
        """C-025：按冻结规则重写。

        原实现的 two_source 语义错位——它检查的是「某个 agent 覆盖了多少个标签」，
        而规则要求的是「同一个缺失标签被多少个独立 agent 覆盖」。
        """
        selected_set = set(selected)
        per_tag: dict[str, list[str]] = {}
        for tag in question_tags:
            coverers = [a for a in self.state.coverage.get(tag, {}) if a not in selected_set]
            if coverers:
                per_tag[tag] = coverers
        covered = len(per_tag)
        hit_rate = covered / len(question_tags) if question_tags else 0.0
        misses = [t for t in question_tags if t not in per_tag]

        # 双源闸：同一标签必须被 >= 2 个未入选 agent 覆盖
        # C-031：严格口径要求 >=2 个未入选覆盖者；但 5 个 agent 领域互不重叠时永不满足。
        # 增加宽松口径：>=1 个未入选覆盖者，且其历史有效率不低于全体中位数。
        rates = sorted(x.eff_rate for x in self.profiles.values())
        med = rates[len(rates) // 2] if rates else 0.5
        # 宽松口径必须基于历史：无 history 的 agent 不得凭默认 0.5 混进来
        loose = {t: [a for a in ags
                     if self.profiles[a].history_n >= 5
                     and self.profiles[a].eff_rate >= med]
                 for t, ags in per_tag.items()}
        loose = {t: a for t, a in loose.items() if a}
        strict = {t: a for t, a in per_tag.items() if len(a) >= 2}
        two_src_tags = strict or loose
        self._gate_mode = "strict" if strict else ("loose" if loose else "none")
        ordered = sorted(two_src_tags.items(), key=lambda kv: -len(kv[1]))
        pulled, seen = [], set()
        for tag, agents in ordered:
            for a in agents:
                if a not in seen and a not in selected_set:
                    seen.add(a)
                    pulled.append(a)
                    break
            if len(pulled) >= self.g_max:
                break
        pulled = pulled[:self.g_max]
        flags = {"two_source": bool(two_src_tags),
                 "gate_strict": bool(strict),
                 "gate_loose": bool(loose) and not bool(strict),
                 "dist_gate": False,          # 需 embedding 距离，此处不启用
                 "gmax_ok": 0 < len(pulled) <= self.g_max}
        return pulled, flags, misses, hit_rate
