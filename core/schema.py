"""核心 schema（冻结 v1.1.0）。

v1.1.0 变更（证据 docs/CHANGELOG.md C-004）：
  - 新增 Position 强类型：补 concept_labels（覆盖表来源）与 depends_on（论证依赖声明）
  - RoundRec 新增 voting_ids：显式记录参与共识投票的成员（干扰项不投票）
  - 移除 QuestionResult.equal_cost_quality：等成本是 run 级属性，不属于单题
  - 新增 DependencyRec（deps.jsonl）：跨学科前提闭合的显式记录
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, ValidationError

SCHEMA_VERSION = "1.5.0"
COST_MODEL_VERSION = "cm-2026-01"
VERDICT_VERSION = "1.1.0"
CORR_VERSION = "1.0.1"

AnswerType = Literal["numeric", "choice", "symbolic", "code", "open"]
Role = Literal["router", "agent", "distractor", "judge", "adjudicator", "gap", "embed"]
# C-089（H4）：早停要能区分"回合 1 就停"（真省一轮）与"跑满两轮才 accept"（不省调用）。
# 旧标签 sprt_accept/sprt_reject 保留，用于读历史归档（extra="forbid"，不能删）。
StopBy = Literal["sprt_accept", "sprt_reject", "round_cap", "timeout", "error",
                 "sprt_accept_r1", "sprt_reject_r1", "sprt_accept_r2", "sprt_reject_r2"]
Tier = Literal["t1", "t2", "t3"]
Decision = Literal["continue", "accept", "reject", "round_cap"]
Participant = Literal["agent", "distractor", "gap"]


def now_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class _Base(BaseModel):
    model_config = ConfigDict(extra="forbid")
    schema_version: str = SCHEMA_VERSION


class Question(_Base):
    qid: str
    source: str
    split: str
    question: str
    choices: Optional[list[str]] = None
    gold: str
    answer_type: AnswerType
    surface_domain: str
    necessary_domains: list[str] = Field(default_factory=list)
    is_hidden: Optional[bool] = None
    annot: Optional[dict[str, Any]] = None
    meta: dict[str, Any] = Field(default_factory=dict)


class CallRec(_Base):
    run_id: str
    call_id: str
    qid: str
    round: int
    role: Role
    model_key: str
    cluster_id: str
    is_local: bool
    in_tokens: int
    out_tokens: int
    cost_usd: float
    latency_ms: int
    ok: bool
    error: Optional[str] = None
    attempt: int = 1
    cache_hit_tokens: int = 0
    cache_miss_tokens: int = 0
    reasoning_tokens: int = 0
    price_status: str = "unverified"
    ts: str = Field(default_factory=now_utc)


class Position(_Base):
    """一个成员在某轮的立场。concept_labels 喂覆盖表；depends_on 是论证依赖声明。"""
    agent_id: str
    cluster_id: str
    participant: Participant
    stance_label: str
    answer: str
    text_sha: str
    out_tokens: int
    concept_labels: list[str] = Field(default_factory=list)
    depends_on: list[dict[str, Any]] = Field(default_factory=list)
    timed_out: bool = False
    latency_ms: int = 0          # v1.4.0: 该 Agent 本次响应的墙钟时间


class RoutingRec(_Base):
    run_id: str
    qid: str
    K: int
    cand_ids: list[str]
    cand_scores: list[float]
    M: int
    M_window_n: int
    M_median: Optional[float] = None
    M_coldstart: bool = False
    selected: list[str]
    distractors: list[str]
    gap_pulled: list[str]
    gap_flags: dict[str, bool]
    coverage_misses: list[str]
    coverage_hit: float
    layer: str = "L1"
    l1_labels: list[str] = Field(default_factory=list)
    l23_labels: list[str] = Field(default_factory=list)
    l23_conf: Optional[float] = None
    question_text: str = ""                                    # v1.4.0
    distractor_labels: list[list[str]] = Field(default_factory=list)  # v1.4.0
    ts: str = Field(default_factory=now_utc)


class RoundRec(_Base):
    run_id: str
    qid: str
    round: int
    positions: list[Position]
    voting_ids: list[str]
    judge_scores: list[float]
    consensus_score: float
    llr_delta: float
    llr_cum: float
    A_prime: float
    B_prime: float
    k_inf: float
    decision: Decision
    timeout_ids: list[str] = Field(default_factory=list)
    gap_pulled_new: list[str] = Field(default_factory=list)
    ts: str = Field(default_factory=now_utc)


class DependencyRec(_Base):
    """跨学科前提闭合：agent 声明依赖的外部学科前提，主控检查谁闭合了它。"""
    run_id: str
    qid: str
    round: int
    agent_id: str
    subject: str
    claim: str
    closed_by: Optional[str] = None
    depth: int = 1
    ts: str = Field(default_factory=now_utc)


class LabelRec(_Base):
    run_id: str
    qid: str
    pred: str
    gold: str
    tier: Tier
    correct: Optional[bool]
    reason: str
    adjudicators: list[str] = Field(default_factory=list)
    stable: Optional[dict[str, Any]] = None
    human_spotcheck: Optional[bool] = None
    human_agree: Optional[bool] = None
    ts: str = Field(default_factory=now_utc)


class QuestionResult(_Base):
    run_id: str
    qid: str
    final_answer: str
    verdict: dict[str, Any]
    cost_usd_total: float
    calls_n: int
    rounds_n: int
    stopped_by: StopBy
    latency_ms: int
    agents_used: list[str]
    clusters_used: list[str]
    early_stop_round: Optional[int] = None          # C-089: 真正提前停止的回合（1-based）
    calls_saved_by_early_stop: int = 0              # C-089: 因早停省掉的成员调用数
    true_labels: list[str] = Field(default_factory=list)   # v1.4.0: 层级标签真值
    total_tokens: int = 0                                   # v1.4.0: 加权 token 合计
    question_text: str = ""                                 # v1.4.0
    ts: str = Field(default_factory=now_utc)


KINDS = {
    "question": Question,
    "calls": CallRec,
    "routing": RoutingRec,
    "rounds": RoundRec,
    "labels": LabelRec,
    "questions": QuestionResult,
    "deps": DependencyRec,
}


def append_jsonl(path, obj: BaseModel) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a", encoding="utf-8") as f:
        f.write(obj.model_dump_json() + "\n")


def validate_line(kind: str, line: dict) -> tuple[bool, Optional[str]]:
    cls = KINDS[kind]
    try:
        cls(**line)
        return True, None
    except ValidationError as e:
        first = e.errors()[0]
        loc = ".".join(str(x) for x in first["loc"])
        return False, f"{loc}: {first['msg']}"


def validate_file(path, kind: str) -> dict:
    p = Path(path)
    if not p.exists():
        return {"ok": False, "n": 0, "errors": [{"line": 0, "msg": "file missing"}]}
    ok_n, errors = 0, []
    with p.open("r", encoding="utf-8") as f:
        for i, raw in enumerate(f, 1):
            raw = raw.strip()
            if not raw:
                continue
            try:
                obj = json.loads(raw)
            except json.JSONDecodeError as e:
                errors.append({"line": i, "field": "<json>", "msg": str(e)})
                continue
            ok, msg = validate_line(kind, obj)
            if ok:
                ok_n += 1
            else:
                errors.append({"line": i, "field": msg.split(":")[0], "msg": msg})
    return {"ok": len(errors) == 0, "n": ok_n, "errors": errors[:20]}


def qids_sha256(qids: list[str]) -> str:
    h = hashlib.sha256()
    for q in sorted(qids):
        h.update(q.encode("utf-8"))
        h.update(b"\n")
    return h.hexdigest()


def cost_invariant_ok(calls: list[CallRec], result: QuestionResult, tol: float = 1e-9) -> bool:
    return abs(sum(c.cost_usd for c in calls) - result.cost_usd_total) <= max(tol, 1e-12)
