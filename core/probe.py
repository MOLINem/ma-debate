"""旁路探针的请求/解析（PREREG §7 / lsdata README §11.3）。

强制 JSON：{"answer": ..., "reason": "<=120 字", "confidence": "high|medium|low"}
- answer 的取值与云终答同形（选择题=字母，数值=数字，符号=表达式），判等价走 core/judge.py
- 失败重试至多 1 次（原 prompt 尾部追加「只输出一个 JSON 对象」）
- 仍失败 -> parse_fail，跳过该行，不猜
"""
from __future__ import annotations

import json
import re
from typing import Optional

PROBE_JSON_HINT = (
    '只输出一个 JSON 对象，不要输出任何其它文字：\n'
    '{"answer": "<按题目要求给出答案：选择题只写字母，数值题只写数字，符号题写表达式>", '
    '"reason": "<不超过120字的理由>", "confidence": "high|medium|low"}\n'
)

RETRY_SUFFIX = "\n\n上次输出不是合法 JSON。只输出一个 JSON 对象，不要输出任何其它文字。"

CONFIDENCES = ("high", "medium", "low")


def build_messages(question_text: str, cond: str = "solo",
                   summary_text: Optional[str] = None) -> list:
    """cond: solo = 只给题面；after = 题面 -> 摘要（顺序固定：题目在前）。"""
    if cond not in ("solo", "after"):
        raise ValueError(f"unknown cond: {cond}")
    q = str(question_text or "")
    if cond == "solo":
        user = q + "\n\n" + PROBE_JSON_HINT
    else:
        if not summary_text:
            raise ValueError("cond=after requires summary_text")
        user = q + "\n\n" + str(summary_text) + "\n\n" + PROBE_JSON_HINT
    return [{"role": "user", "content": user}]


def _strip_fences(text: str) -> str:
    t = str(text or "").strip()
    if t.startswith("```"):
        t = re.sub(r"^```[a-zA-Z]*\s*", "", t)
        t = re.sub(r"\s*```$", "", t)
    return t.strip()


def _first_json_object(text: str) -> Optional[str]:
    t = _strip_fences(text)
    i = t.find("{")
    if i < 0:
        return None
    depth = 0
    for j in range(i, len(t)):
        ch = t[j]
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return t[i:j + 1]
    return None


def parse_probe_json(text: str) -> tuple[Optional[dict], str]:
    """返回 (dict|None, err)。"""
    raw = _strip_fences(text)
    # 直接解析优先
    try:
        obj = json.loads(raw)
        if isinstance(obj, dict):
            return _norm(obj), ""
    except Exception:
        pass
    cand = _first_json_object(text)
    if cand is None:
        return None, "no_json_object"
    try:
        obj = json.loads(cand)
    except Exception as e:
        return None, f"json_error:{type(e).__name__}"
    if not isinstance(obj, dict):
        return None, "not_object"
    return _norm(obj), ""


def _norm(obj: dict) -> dict:
    out = dict(obj)
    for k in ("answer", "reason", "confidence"):
        out[k] = obj.get(k) if obj.get(k) is not None else ""
    out["answer"] = str(out["answer"]).strip()
    out["reason"] = str(out["reason"]).strip()[:120]
    c = str(out["confidence"]).strip().lower()
    out["confidence"] = c if c in CONFIDENCES else ""
    return out


_ANS_PREFIX = re.compile(r"^\s*(答案|answer)\s*[:：]\s*", re.I)


def normalize_answer(answer, answer_type: Optional[str] = None,
                     n_choices: Optional[int] = None):
    """把 answer 归一成可喂 core.judge.py 的 pred。"""
    if answer is None:
        return None
    a = str(answer).strip()
    a = _ANS_PREFIX.sub("", a).strip()
    if answer_type == "choice":
        from .extract import extract_choice
        try:
            v, _ = extract_choice(a, n_choices)
            if v:
                return v
        except Exception:
            pass
        m = re.match(r"^[（(]?([A-Ja-j])[）)\.、\s]", a)
        if m:
            return m.group(1).upper()
        if re.fullmatch(r"[A-Ja-j]", a):
            return a.upper()
        return a
    return a or None


def answer_matches(a, b, answer_type: str = "numeric", answer_format=None) -> Optional[bool]:
    """等价判定（adopt 用它，不用字符串相等）。"""
    from .judge import answers_equivalent
    try:
        ok, _why = answers_equivalent(a, b, answer_type, answer_format)
        return ok
    except Exception:
        return None