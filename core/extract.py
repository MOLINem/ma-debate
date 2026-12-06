from __future__ import annotations
"""答案抽取（口径三前置阶段，v1.0.0）。

依据：真实模型输出是 LaTeX + Markdown + 多数字散文（见 runs/real-api-001）。
"多个数字即 None" 在真实数据上导致 87.5% parse_fail，故改为分策略抽取：

优先级：boxed > 答案行 > 最后一条短行(仅一个数字) > None
原则：没有显式答案行/boxed 就不猜——猜出来的数会把"格式不遵循"记成"答错"。
"""
import re
import unicodedata
from typing import Optional

_MINUS = {"\u2212": "-", "\u2013": "-", "\u2014": "-", "\uff0d": "-"}
_BOX = re.compile(r"\\boxed\s*\{([^{}]*)\}")
_ANS_LINE = re.compile(
    r"^\s*(?:最终|最后|故|所以|因此)?\s*(?:正确答案|答案|final\s*answer|answer)"
    r"\s*[:：]?\s*(?:是|为)?\s*(.+?)\s*$", re.IGNORECASE | re.MULTILINE)
_EQ_TAIL = re.compile(r"=\s*([-+]?\d*\.?\d+(?:[eE][-+]?\d+)?)\s*[。.]?\s*$")
_NUM = re.compile(r"[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?")


def clean(t: str) -> str:
    t = unicodedata.normalize("NFKC", str(t or ""))
    for k, v in _MINUS.items():
        t = t.replace(k, v)
    t = re.sub(r"\\[\(\[]|\\[\)\]]", " ", t)
    t = t.replace("**", "").replace("$", "").replace("`", "")
    t = re.sub(r"\\(?:text|mathrm)", " ", t)
    return t


def parse_number(s: str):
    s = clean(s)
    s = re.sub(r"\\frac\s*\{([^{}]+)\}\s*\{([^{}]+)\}",
               lambda m: "(" + m.group(1) + ")/(" + m.group(2) + ")", s)
    s = re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "", s)
    m = re.fullmatch(r"\s*\(?\s*([-+]?\d+(?:\.\d+)?)\s*\)?\s*/\s*\(?\s*([-+]?\d+(?:\.\d+)?)\s*\)?\s*", s)
    if m:
        d = float(m.group(2))
        return (float(m.group(1)) / d, "fraction") if abs(d) > 1e-12 else (None, "div_zero")
    nums = _NUM.findall(s)
    if not nums:
        return None, "no_number"
    try:
        return float(nums[-1]), "last_number"
    except ValueError:
        return None, "parse_fail"


def extract_answer(text: str, answer_type: str, n_choices: Optional[int] = None,
                   allow_short_last_line: bool = True):
    raw = str(text or "")
    boxes = _BOX.findall(raw)
    if boxes:
        return boxes[-1].strip(), "boxed"
    m = _ANS_LINE.findall(raw)
    if m:
        return m[-1].strip(), "answer_line"
    if answer_type in ("numeric", "symbolic") and allow_short_last_line:
        lines = [l.strip() for l in clean(raw).splitlines() if l.strip()]
        if lines:
            last = lines[-1]
            mq = _EQ_TAIL.search(last)
            if mq:
                return mq.group(1), "eq_tail"
            nums = _NUM.findall(last)
            if len(last) <= 40 and len(nums) == 1:
                return last, "short_last_line"
    return None, "no_answer_line"


def extract_choice(text: str, n_choices: Optional[int] = None):
    letters = "ABCDEFGHIJ"[: (n_choices or 10)]
    cls = "[" + letters + "]"
    raw = str(text or "")
    boxes = _BOX.findall(raw)
    if boxes:
        m = re.search(cls, boxes[-1].upper())
        if m:
            return m.group(0), "boxed"
    m = _ANS_LINE.findall(raw)
    if m:
        seg = clean(m[-1]).upper()
        mm = re.search(cls, seg)
        if mm:
            return mm.group(0), "answer_line"
    return None, "no_answer_line"
