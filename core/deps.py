from __future__ import annotations
"""跨学科依赖闭合（规格 §3.5）。

机制：每个 agent 可声明「我的结论依赖某外部学科前提」。
主控检查该前提是否被其他 agent 闭合；未闭合的前提定向质询（深度上限 2）。

C-019：原实现只有 schema 字段，没有判定逻辑 —— 这里补齐。
"""
from dataclasses import dataclass
from typing import Optional

MAX_DEPTH = 2


@dataclass
class Premise:
    agent_id: str
    subject: str
    claim: str
    depth: int = 1
    closed_by: Optional[str] = None


def _norm(s: str) -> str:
    return "".join(str(s).split()).lower()


def check_closure(deps: list[dict], positions: list[dict],
                  domains: dict[str, list[str]]) -> dict:
    """deps: [{agent_id, subject, claim, depth?}]
    positions: [{agent_id, answer, concept_labels, timed_out}]
    domains: agent_id -> 领域标签

    闭合规则（冻结）：
      1. 不能自我闭合
      2. 候选闭合者必须 (a) 领域包含该 subject 或 (b) 概念标签包含该 subject
      3. 候选者未超时，且答案非空
      4. 若 claim 归一化后出现在候选者答案里 -> 强闭合；否则弱闭合（仅领域对口）
      5. 深度 > MAX_DEPTH 一律不闭合并标记 depth_exceeded
    """
    by_agent = {p["agent_id"]: p for p in positions}
    out = []
    for d in deps:
        prem = Premise(d["agent_id"], d["subject"], d["claim"], int(d.get("depth", 1)))
        if prem.depth > MAX_DEPTH:
            out.append({"status": "depth_exceeded", "premise": d, "closed_by": None})
            continue
        cands = []
        for aid, pos in by_agent.items():
            if aid == prem.agent_id or pos.get("timed_out"):
                continue
            if not pos.get("answer"):
                continue
            doms = [_norm(x) for x in domains.get(aid, [])]
            labs = [_norm(x) for x in (pos.get("concept_labels") or [])]
            subj = _norm(prem.subject)
            domain_match = subj in doms or subj in labs
            if not domain_match:
                continue
            strong = _norm(prem.claim) and _norm(prem.claim) in _norm(pos["answer"])
            cands.append((1 if strong else 0, aid))
        if cands:
            cands.sort(reverse=True)
            out.append({"status": "strong" if cands[0][0] else "weak",
                        "premise": d, "closed_by": cands[0][1]})
        else:
            out.append({"status": "open", "premise": d, "closed_by": None})
    open_n = sum(1 for o in out if o["status"] == "open")
    return {"items": out, "n": len(out), "open": open_n,
            "open_rate": (open_n / len(out)) if out else 0.0,
            "need_challenge": [o["premise"] for o in out if o["status"] == "open"]}


def enforce_quota(text: str, quota_tokens: int = 2048, chars_per_token: float = 3.5) -> tuple[str, bool]:
    """F-4 上下文配额：超配额截断并标记（此前 CTX_QUOTA_TOKENS 定义了却从未生效）。"""
    limit = int(quota_tokens * chars_per_token)
    if len(text) <= limit:
        return text, False
    return text[:limit], True
