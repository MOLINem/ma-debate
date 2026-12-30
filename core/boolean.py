"""布尔题答案规范化（TheoremQA 的 True/False 题）。

judge 的 text tier 只做 exact 比较（'yes' vs 'True' 会判 None），
所以把常见写法先折叠成 "True"/"False"。
"""
from __future__ import annotations

import re

_TRUE = {"true", "t", "yes", "y", "对", "是", "正确", "对的", "正确。", "真"}
_FALSE = {"false", "f", "no", "n", "错", "否", "错误", "错的", "不对", "假"}


def _strip(s) -> str:
    t = str(s or "").strip()
    t = re.sub(r"^\\text\{(.*)\}$", r"\1", t).strip()   # \text{Yes}
    t = t.strip(" 。.。!！:：\"'`")
    return t.lower()


def canon_bool(v):
    """返回 "True" / "False" / None。"""
    t = _strip(v)
    if t in _TRUE:
        return "True"
    if t in _FALSE:
        return "False"
    return None


def is_bool_gold(g) -> bool:
    return str(g).strip() in ("True", "False")