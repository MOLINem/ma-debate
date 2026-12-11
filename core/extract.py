from __future__ import annotations
"""答案抽取（口径三前置阶段，v1.1.0）。

依据：真实模型输出是 LaTeX + Markdown + 多数字散文（见 runs/real-api-001）。
"多个数字即 None" 在真实数据上导致 87.5% parse_fail，故改为分策略抽取：

优先级：boxed > 答案行 > 最后一条短行(仅一个数字) > None
原则：没有显式答案行/boxed 就不猜——猜出来的数会把"格式不遵循"记成"答错"。

v1.1.0 修正（证据 docs/CHANGELOG.md C-082）：
  - _ANS_LINE 跑在 raw 上，行首一旦是 "**"（模型的加粗写法）就整行匹配不到；
    现跑在 light() 之后的文本上，只剥行首尾的加粗/代码/数学标记，不改内容
  - extract_choice 在整段里 re.search 第一个字母，"答案：The answer is D" -> 'A'；
    现委托 core.verdict.extract_choice，与判定器共用同一套边界匹配
"""
import re
import unicodedata
from typing import Optional

_MINUS = {"\u2212": "-", "\u2013": "-", "\u2014": "-", "\uff0d": "-"}
_BOX = re.compile(r"\\boxed\s*\{")


def find_boxed(text):
    r"""返回 [(start, content)]，按出现顺序。

    C-085：正则只能支持固定层数的嵌套，`\boxed{\frac{1}{\sqrt{2}}}` 就抽不出来。
    改成扫描 + 深度配对，任意嵌套都成立。
    """
    out = []
    for m in _BOX.finditer(text or ""):
        i, depth, j = m.end(), 1, m.end()
        while j < len(text) and depth:
            ch = text[j]
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
            j += 1
        if depth == 0:
            out.append((m.start(), text[i:j - 1]))
    return out
_ANS_LINE = re.compile(
    r"^\s*(?:最终|最后|故|所以|因此)?\s*(?:正确答案|答案|final\s*answer|answer)"
    r"\s*[:：]?\s*(?:是|为)?\s*(.+?)\s*$", re.IGNORECASE | re.MULTILINE)
_EQ_TAIL = re.compile(r"=\s*([-+]?\d*\.?\d+(?:[eE][-+]?\d+)?)\s*[。.]?\s*$")
_NUM = re.compile(r"[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?")


_BOLD_LEAD = re.compile(r"^\s*(?:(?:\*\*|__|\$|`)+|(?:[-+>]|\*+)\s+)", re.MULTILINE)
_BOLD_TAIL = re.compile(r"(?:\*\*|__|`)+[\s。.，,;；:：]*$", re.MULTILINE)


def light(t: str) -> str:
    """只剥行首尾的加粗/代码/数学标记，保留行结构与中间内容。

    给 _ANS_LINE 用。clean() 会把 ** 与 $ 全局删掉，但那样会破坏
    "答案：B" 之外的证据（例如 $\\frac{3}{2}$ 的边界），所以这里只动行首尾。
    """
    return _BOLD_TAIL.sub("", _BOLD_LEAD.sub("", str(t or "")))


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
    lt = light(raw)
    # C-083：旧实现让 boxed 无条件优先。若中间步骤写过 \boxed{2}、最后一行才是
    # "答案：4"，会抽出 2。现按"谁出现得更靠后"决定，同位置时答案行优先。
    mb = find_boxed(lt)
    ma = list(_ANS_LINE.finditer(lt))
    if mb and (not ma or mb[-1][0] > ma[-1].start()):
        return mb[-1][1].strip(), "boxed"
    if ma:
        return ma[-1].group(1).strip(), "answer_line"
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
    """选项抽取。

    v1.1.0：委托 core.verdict.extract_choice 做边界匹配。
    旧实现在整段里 re.search(cls)，"答案：The answer is D" 会被抠成 'A'；
    同一个坑在 verdict 里已经修过，这里又踩了一次——现统一到一处。
    """
    from .verdict import extract_choice as _choice      # 延迟导入：verdict 反向依赖本模块
    raw = str(text or "")
    # C-084：extract_answer 已按"谁出现得更靠后"取舍，这里漏改，导致
    # "中间 \boxed{A}，最后 答案：B" 仍抽出 A。同一个修复必须覆盖两个分支。
    lt = light(raw)
    mb = find_boxed(lt)
    ma = list(_ANS_LINE.finditer(lt))
    cands = []
    if mb:
        cands.append((mb[-1][0], 1, mb[-1][1], "boxed"))
    if ma:
        cands.append((ma[-1].start(), 0, ma[-1].group(1), "answer_line"))
    # 位置靠后的优先（-start）；同一位置时答案行（rank 0）优先于 boxed（rank 1）
    for _, _, seg, why in sorted(cands, key=lambda z: (-z[0], z[1])):
        v = _choice(clean(seg), n_choices)
        if v:
            return v, why
    # 既没有 \boxed 也没有"答案："行时，退回整段做一次边界匹配
    # （"Option B" 这类），与 core.verdict.extract_choice 的通用分支对齐。
    v = _choice(clean(raw), n_choices)
    if v:
        return v, "generic"
    return None, "no_answer_line"
