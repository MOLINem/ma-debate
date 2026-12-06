from __future__ import annotations
"""讨论协议：同步屏障（全部独立立场后汇总）+ 超时降级 + 发言权配额（F-4）。"""
import asyncio
import hashlib
from dataclasses import dataclass
from typing import Callable, Optional

CTX_QUOTA_TOKENS = 2048


@dataclass
class Member:
    agent_id: str
    cluster_id: str
    model_key: str
    participant: str = "agent"


def _sha(t: str) -> str:
    return hashlib.sha256(t.encode("utf-8")).hexdigest()[:12]


async def _one(call_fn: Callable, m: Member, qid: str, round_: int, prompt: str,
               timeout_s: float) -> dict:
    """call_fn 为同步函数：在独立 task 中执行，互不共享上下文（同步屏障）。"""
    try:
        res = await asyncio.wait_for(asyncio.to_thread(call_fn, m.model_key, prompt),
                                    timeout=timeout_s)
        text = res[0] if isinstance(res, tuple) else str(res)
        return {"agent_id": m.agent_id, "cluster_id": m.cluster_id,
                "participant": m.participant, "text": text, "timed_out": False}
    except asyncio.TimeoutError:
        return {"agent_id": m.agent_id, "cluster_id": m.cluster_id,
                "participant": m.participant, "text": "", "timed_out": True}
    except Exception as e:
        return {"agent_id": m.agent_id, "cluster_id": m.cluster_id,
                "participant": m.participant, "text": "", "timed_out": True,
                "error": f"{type(e).__name__}: {e}"[:120]}


async def independent_positions(members: list[Member], qid: str, round_: int,
                                prompt_fn: Callable[[Member], str],
                                call_fn: Callable, timeout_s: float = 90.0,
                                concurrency: int = 8) -> list[dict]:
    """阶段一：全部成员在相同初始问题下独立生成立场，全部完成或超时后才返回。"""
    sem = asyncio.Semaphore(concurrency)

    async def guarded(m):
        async with sem:
            return await _one(call_fn, m, qid, round_, prompt_fn(m), timeout_s)

    return await asyncio.gather(*[guarded(m) for m in members])


def to_positions(raw: list[dict], answer_extractor: Callable[[str], tuple],
                 label_extractor: Optional[Callable[[str], list]] = None) -> list[dict]:
    out = []
    for r in raw:
        val, strat = answer_extractor(r["text"]) if not r["timed_out"] else (None, "timeout")
        labs = label_extractor(r["text"]) if (label_extractor and not r["timed_out"]) else []
        out.append({"agent_id": r["agent_id"], "cluster_id": r["cluster_id"],
                    "participant": r["participant"],
                    "stance_label": (val or "")[:40], "answer": r["text"],
                    "text_sha": _sha(r["text"]), "out_tokens": max(1, len(r["text"]) // 3),
                    "concept_labels": labs or [], "depends_on": [],
                    "timed_out": r["timed_out"]})
    return out


def voting_ids(positions: list[dict]) -> list[str]:
    """F-4：干扰项结论不投票。

    C-017：超时成员也不进投票名单。规格里超时被标为「本轮缺口」，
    若仍计入分母，vote_share 会被稀释，SPRT 的共识信号随之失真。
    """
    return [p["agent_id"] for p in positions
            if p["participant"] == "agent" and not p.get("timed_out", False)]


def effective_n(positions: list[dict], final_concept_labels: list[str]) -> tuple[int, bool]:
    """F-1：贡献了被最终采纳概念标签的成员数；无标签时退化为答案一致数。"""
    vot = [p for p in positions if p["participant"] == "agent"]
    if final_concept_labels:
        fs = set(final_concept_labels)
        return sum(1 for p in vot if fs & set(p.get("concept_labels") or [])), False
    if not vot:
        return 0, False
    from collections import Counter
    c = Counter(p["stance_label"] for p in vot)
    top = c.most_common(1)[0][0]
    return sum(1 for p in vot if p["stance_label"] == top), True


def vote_share(positions: list[dict]) -> float:
    """共识信号（F-3 修订）：投票成员里占多数的比例。零额外调用。"""
    vals = [p["stance_label"] for p in positions
            if p["participant"] == "agent" and p.get("stance_label")]
    if not vals:
        return float("nan")
    from collections import Counter
    c = Counter(vals)
    return c.most_common(1)[0][1] / len(vals)


def split_vote_share(positions: list[dict]) -> tuple[float, str | None]:
    """返回 (一致率, 众数答案)。"""
    vals = [p["stance_label"] for p in positions
            if p["participant"] == "agent" and p.get("stance_label")]
    if not vals:
        return float("nan"), None
    from collections import Counter
    c = Counter(vals)
    top, n = c.most_common(1)[0]
    return n / len(vals), top
