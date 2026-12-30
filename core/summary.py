"""300 字讨论链摘要（PREREG §7 / lsdata README §10.3）。

固定模板（规则拼，不调 LLM）：
  【参考】答案：<云终答>
  要点：<末轮主立场 answer 去掉「答案/依赖」两行后的理由，按句号截到 <=120 字>
  分歧：<末轮 stance 分布> / 无分歧
硬校验：总长 <=300；摘要里的「答案」必须逐字等于 cloud_final。
sha256 存 summary_sha（同一条摘要供 4b 与 35b 复用）。
"""
from __future__ import annotations

import hashlib
import re
from typing import Optional, Sequence

SUMMARY_MAX = 300
POINT_MAX = 120
DIVERGE_MAX = 40

_SENT_END = "。；;！!？?\n"


def _strip_answer_head(text: str) -> str:
    """去掉「答案：X」「依赖：无」这类首部行，留下理由正文。"""
    lines = [l.strip() for l in str(text or "").splitlines()]
    keep = []
    seen_answer = False
    for l in lines:
        s = l.strip()
        if not s:
            continue
        if s.startswith("答案") or s.startswith("依赖"):
            if s.startswith("答案"):
                seen_answer = True
            continue
        keep.append(s)
    if keep:
        return " ".join(keep)
    # 全是首部行时，退回去掉前缀的原文
    t = str(text or "").strip()
    t = re.sub(r"^\s*答案\s*[:：]\s*", "", t)
    t = re.sub(r"^\s*依赖\s*[:：].*$", "", t, flags=re.M)
    return t.strip()


def _cut_sentence(s: str, limit: int) -> str:
    s = " ".join(str(s or "").split())
    if len(s) <= limit:
        return s
    head = s[:limit]
    # 尽量在句末截断
    cut = max(head.rfind(ch) for ch in _SENT_END)
    if cut >= limit // 3:
        return head[:cut + 1].strip()
    return head.rstrip() + "…"


def _stance_of(pos: dict) -> str:
    lab = pos.get("stance_label")
    if lab is not None and str(lab).strip() != "":
        return str(lab).strip()
    t = str(pos.get("answer") or "")
    m = re.search(r"答案\s*[:：]\s*(\S+)", t)
    if m:
        return m.group(1).strip()
    return t.strip().splitlines()[0][:8] if t.strip() else "?"


def summarize(cloud_final: str, positions: Sequence[dict],
              voting_ids: Optional[Sequence] = None) -> dict:
    """positions: 末轮的 positions（dict：agent_id/stance_label/answer）。"""
    cloud_final = "" if cloud_final is None else str(cloud_final).strip()
    pos = [p for p in positions if isinstance(p, dict)]
    if voting_ids is not None:
        vids = {str(v) for v in voting_ids}
        pos_v = [p for p in pos if str(p.get("agent_id", p.get("id", ""))) in vids]
        pos = pos_v or pos

    labels = [_stance_of(p) for p in pos]
    # 主立场 = 出现最多者（并列取最早）
    from collections import Counter
    cnt = Counter(labels)
    if cnt:
        top_n = max(cnt.values())
        top_label = next(l for l in labels if cnt[l] == top_n)
        div = "无分歧" if len(cnt) == 1 else " ".join(
            f"{k}:{v}" for k, v in cnt.most_common())
        div = _cut_sentence("分歧：" + div, DIVERGE_MAX + 3)
    else:
        top_label, div = "", "分歧：无数据"

    text = ""
    for p in pos:
        if _stance_of(p) == top_label:
            cand = _strip_answer_head(p.get("answer") or "")
            if len(cand) > len(text):
                text = cand
    point = _cut_sentence(text or "（无要点）", POINT_MAX)

    def compose(pt: str) -> str:
        return (f"【参考】答案：{cloud_final}\n"
                f"要点：{pt}\n{div}")

    out = compose(point)
    while len(out) > SUMMARY_MAX and POINT_MAX > 0:
        point = _cut_sentence(point, max(0, len(point) - 20))
        out = compose(point)
        if len(point) <= 1:
            break
    if len(out) > SUMMARY_MAX:
        out = out[:SUMMARY_MAX - 1] + "…"

    sha = hashlib.sha256(out.encode("utf-8")).hexdigest()
    return {"text": out, "sha": sha, "answer": cloud_final,
            "point": point, "diverge": div,
            "chars": len(out), "n_positions": len(pos),
            "labels": labels}


def verify(summary: dict, cloud_final: str) -> bool:
    """硬校验：长度 <=300，且摘要里的「答案」逐字等于 cloud_final。"""
    t = str(summary.get("text") or "")
    if len(t) > SUMMARY_MAX:
        return False
    first = t.splitlines()[0] if t else ""
    return first == f"【参考】答案：{str(cloud_final).strip()}"