from __future__ import annotations
"""答错判定（口径三 v1.2.0）。

v1.1.0 修正（证据 docs/CHANGELOG.md C-005）：
  - 分数 a/b 与 \frac{a}{b} 被截断成第一个整数 -> 改为整体解析
  - Unicode 减号 U+2212/U+2013/U+2014 未归一 -> 符号翻转
  - 多个数字时静默取第一个 -> 改为 ambiguous -> None
  - 选项提取在单词内部抠字母（"Because" -> B）-> 改为边界匹配
  - 弱匹配一律 None，不判错（延续 None != False 原则）

v1.2.0 修正（证据 docs/CHANGELOG.md C-082，归宗后）：
  - norm() 不剥 LaTeX 定界符 -> \\(\\frac{3}{2}\\) 与 \\frac{3}{2} 被当作不同答案；
    现由 strip_latex() 统一先剥 \\( \\) \\[ \\] $ 与 \\text{}/\\mathrm{}/\\mathbf{}
  - judge_symbolic 解析失败时返回 False -> 违反本模块自己的 None != False 原则；
    现返回 (None, "symbolic_parse_fail")
  - extract_choice 的括号分支正则无捕获组却读 group(1) -> 对 "(B)"、"答案是(C)"
    这类真实输出直接抛 IndexError；现已补捕获组
  - majority_vote 的 tie_prefer 不校验是否属于最高票集合 -> 1 票可击败 2 票；
    现只允许在同一最高票集合内打破平票
  - 新增 kind_of()：由 gold 的形状推断题型，供 core.judge 做题型感知判定
"""
import re
import unicodedata
from fractions import Fraction
from typing import Callable, Optional, NamedTuple

# C-089（judge 3.4.0）：容差的唯一定义在 core/numeric.py，用有理数表示。
from . import numeric as NU                                    # noqa: E402
RTOL = NU.RTOL          # 相对容差 1/1000，作用在 max(|pred|,|gold|) 上（对称）
ATOL = NU.ATOL          # 绝对容差 0：零附近不再有"绝对 1e-3"的后门

_MINUS = {"\u2212": "-", "\u2013": "-", "\u2014": "-", "\u2010": "-", "\u2011": "-",
          "\uff0d": "-"}
_PREFIXES = ["the answer is", "answer:", "final answer:", "答案是", "答案：", "答案:",
             "故选", "所以选", "因此选", "正确答案是", "正确选项是", "选项", "選項"]
_EXPLICIT = r"(?:答案|選項|选项|answer\s*is|answer\s*:|选|選)\s*[:：]?\s*"


_DELIM = (r"\(", r"\)", r"\[", r"\]", "$")
_TEXT_WRAP = re.compile(r"\\(?:text|mathrm|mathbf|mathit)\{([^{}]*)\}")
_SYM_HINT = re.compile(
    r"\\(?:frac|dfrac|tfrac|sqrt|text|mathrm|mathbf|begin|end|cup|cap|infty|pi|cdot|times)"
    r"|\^|_\{|\\circ|∪|∩|∞|π|√|∠|△")


def strip_latex(s: str) -> str:
    """剥掉「包裹用」的 LaTeX 记号，不改变数学语义。

    只做四件事：去掉行内/行间定界符、展开 \\text{}/\\mathrm{}/\\mathbf{}、
    把 \\dfrac/\\tfrac 统一成 \\frac、去掉角度与温度单位标记。
    不做任何数值化简——化简归 canon_number 与 sympy 管。
    """
    t = str(s)
    for d in _DELIM:
        t = t.replace(d, "")
    t = _TEXT_WRAP.sub(r"\1", t)
    t = t.replace(r"\dfrac", r"\frac").replace(r"\tfrac", r"\frac")
    # 36^\circ ≡ 36°，但 f\circ g 是函数复合，不能把 \circ 吃掉。
    # 只在"去掉标记后整串就是个数值"时才剥。
    _flat = re.sub(r"\s+", "", t)
    _cut = (_flat.replace(r"^\circ", "").replace(r"\circ", "")
                 .replace("°", "").replace("℃", ""))
    if re.fullmatch(r"[-+]?\d+(?:[.,]\d+)?", _cut):
        t = _cut
    return t.strip()


def norm(s: str) -> str:
    if s is None:
        return ""
    s = strip_latex(unicodedata.normalize("NFKC", str(s))).strip().lower()
    for k, v in _MINUS.items():
        s = s.replace(k, v)
    s = re.sub(r"\s+", "", s)
    return s.rstrip(".。，,;；")


def norm_exact(s) -> str:
    """判等价用：不折叠大小写，保留字母之间的空白。

    C-083：`norm()` 会无条件 lower() + 删全部空白 + 删 \\circ，于是
      judge("X", "x")            -> True   （混淆大小写变量）
      judge("xy", "x y")         -> True   （混淆单符号与乘积）
      judge(r"f\\circ g", "fg")  -> True   （混淆复合与乘积）
    这些都违反"只判等价"。宽松版 norm() 继续供多数票/展示用。
    """
    if s is None:
        return ""
    t = strip_latex(unicodedata.normalize("NFKC", str(s))).strip()
    for k, v in _MINUS.items():
        t = t.replace(k, v)
    # 只折叠运算符/标点周围的空白，保留字母之间的空白
    t = re.sub(r"\s*([=+\-*/^<>()\[\]{}|,])\s*", r"\1", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t.rstrip(".。，,;；")


def kind_of(gold: str, n_choices: Optional[int] = None,
            answer_type: Optional[str] = None) -> str:
    """由 gold 的形状推断题型，供 core.judge 使用。

    顺序：choice -> numeric -> symbolic -> text。
    判据刻意保守：只要 gold 里出现数学记号就归 symbolic，
    绝不把符号表达式送进数值分支（否则 \\sqrt{5} 会等于 5）。
    """
    if answer_type in ("choice", "numeric", "symbolic", "text"):
        return answer_type
    if gold is None:
        return "text"
    g = strip_latex(unicodedata.normalize("NFKC", str(gold))).strip()
    if not g:
        return "text"
    letters = "ABCDEFGHIJ"[: (n_choices or 10)]
    bare = re.sub(r"[\s\.。，,;；:：()\[\]]", "", g).upper()
    if n_choices and len(bare) == 1 and bare in letters:
        # C-083：只有调用方明确给了选项数，才把单字母当选项；
        # 否则 gold="x" 会被当成选项，judge("X", "x") 就因大小写不敏感而判 True。
        return "choice"
    # 含字母或等号的答案按符号处理：2k / p-q / x=5 / (a+5)(b+2) 都是表达式
    if re.search(r"[A-Za-z]", g) or "=" in g:
        return "symbolic"
    if _SYM_HINT.search(g):
        return "symbolic"
    if re.fullmatch(r"[-+]?\d+(?:[.,]\d+)?%?", g):
        return "numeric"
    if re.fullmatch(r"[-+]?\d+(?:\.\d+)?\s*/\s*[-+]?\d+(?:\.\d+)?", g):
        return "numeric"
    return "text"


def strip_prefix(s: str) -> str:
    t = str(s) if s is not None else ""
    t = unicodedata.normalize("NFKC", t)
    for k, v in _MINUS.items():
        t = t.replace(k, v)
    t2 = t.strip()
    changed = True
    while changed:
        changed = False
        for p in _PREFIXES:
            if t2.lower().startswith(p):
                t2 = t2[len(p):].lstrip(" :：")
                changed = True
    return t2


def canon_number(s: str):
    """兼容包装：返回 (值, 是否带百分号, 原因)。

    C-089：真正的解析在 core/numeric.py（整串匹配、精确有理数、不经过 float）。
    这里只把 NumericLiteral 摊平成旧的三元组，供还没迁移的调用方使用。
    新代码请直接用 numeric.parse_literal / numeric.key_of / judge_numeric。
    """
    lit, why = NU.parse_literal(s)
    if lit is None:
        return None, ("%" in str(s or "")), why
    v = lit.value
    val = v.numerator if v.denominator == 1 else v
    return val, lit.has_percent, why


def judge_numeric(pred: str, gold: str) -> tuple[Optional[bool], str]:
    """两个数值字面量是否等价。

    C-089：整串解析 + **对称**容差。旧实现的三个毛病一起修掉：
      * `findall` 从任意串抓数字 -> `\sqrt{5}` 与 `5` 同值（H3）；
      * 分母钉在 gold 上 -> 999.5/1000.5 正向对、反向错（H2 不对称）；
      * |gold|<1 时退化成绝对 1e-3 -> `0` 与 `0.000544` 判等（H2 零值）。
    inf/nan 不再可能进入这里：科学计数法走精确有理数，超限直接返回 None（H1）。
    """
    # C-090：div_zero / number_out_of_range / empty 是**结论性**失败，不能再退回
    # 散文解析，否则 5000 位整数会被报成 ambiguous（原因码误导），
    # 超限输入应该一路回答"不可判，因为超范围"。
    _HARD = ("div_zero", "number_out_of_range", "empty")
    a, ra = NU.parse_literal(pred)
    b, rb = NU.parse_literal(gold)
    if a is None and ra not in _HARD:
        a, ra = NU.parse_prose(pred)          # "3 apples" -> 3（含记号则拒绝）
    if b is None and rb not in _HARD:
        b, rb = NU.parse_prose(gold)
    if a is None or b is None:
        return None, (ra if a is None else rb)
    ok, reason = NU.compare(a, b)
    unit = "unit_mismatch" if a.has_percent != b.has_percent else ""
    return ok, (f"{reason}|{unit}" if unit else reason)


def extract_choice(s: str, n_choices: Optional[int] = None) -> Optional[str]:
    """只有强匹配才返回字母；弱匹配返回 None（不从单词里抠）。"""
    letters = "ABCDEFGHIJ" if not n_choices else "ABCDEFGHIJ"[:n_choices]
    cls = "[" + letters + "]"
    t = unicodedata.normalize("NFKC", str(s or "")).strip()
    bare = re.sub(r"[\s\.。，,;；:：()\[\]]", "", t).upper()
    if len(bare) == 1 and bare in letters:
        return bare
    m = re.search(_EXPLICIT + cls, t, flags=re.IGNORECASE)
    if m:
        return m.group(1).upper() if m.lastindex else m.group(0)[-1].upper()
    m = re.search(r"[\(\[]\s*(" + cls + r")\s*[\)\]]", t)
    if m:
        return m.group(1).upper()
    m = re.search(r"(?<![A-Za-z0-9])(" + cls + r")(?![A-Za-z0-9])", t.upper())
    if not m:
        return None
    cands = re.findall(r"(?<![A-Za-z0-9])" + cls + r"(?![A-Za-z0-9])", t.upper())
    if len(set(cands)) != 1:
        return None
    return None if len(t) > 12 else m.group(1).upper()


def judge_choice(pred: str, gold: str, n_choices: Optional[int] = None) -> tuple[Optional[bool], str]:
    gp = extract_choice(gold, n_choices)
    pp = extract_choice(pred, n_choices)
    if gp is None:
        return None, "gold_parse_fail"
    if pp is None:
        return None, "parse_fail"
    ok = (pp == gp)
    return ok, "exact" if ok else "choice_mismatch"


_SET_HINT = re.compile(r"∪|\\cup|\\cap|∩")
_INTERVAL = re.compile(r"^[\(\[]\s*[-+]?(?:\\[A-Za-z]+|[\w.∞]+)\s*,\s*[-+]?(?:\\[A-Za-z]+|[\w.∞]+)\s*[\)\]]$")


_PLAIN_NUM = re.compile(r"^[-+]?\d+(?:[.,]\d+)?%?$")
_PLAIN_FRAC = re.compile(r"^[-+]?\d+(?:\.\d+)?\s*/\s*[-+]?\d+(?:\.\d+)?$")


def has_math_notation(s) -> bool:
    """pred 里是否含数学记号（\\frac、^、√、∪…）。

    用于判定器决定"这句话该走数值 tier 还是符号 tier"：
    散文里出现一个数字可以按数值比；出现 \\sqrt{5} 就不能把 5 当答案。
    """
    if s is None:
        return False
    return bool(_SYM_HINT.search(strip_latex(strip_prefix(str(s)))))


def is_plain_number(s) -> bool:
    """pred 是不是一个"纯数值字面量"。

    数值 tier 之前必须先过这一关。否则 gold=5、pred=\\sqrt{5} 会走进
    canon_number 的 findall，把根号里的 5 当答案，判成"对"。
    """
    if s is None:
        return False
    # C-089：与 judge_numeric 共用 core/numeric.py 的解析器，不再维护第二份正则。
    return NU.parse_literal(strip_prefix(s))[0] is not None


def canon_set(s: str) -> Optional[str]:
    """区间的并/交的规范形式：去空白、\\cup 统一成 ∪、按分量排序。

    只对"看起来像集合"的答案生效；排序是合法的，因为并集与交集满足交换律。
    返回 None 表示不像集合，交给后面的 tier。
    """
    t = strip_latex(unicodedata.normalize("NFKC", str(s or "")))
    for k, v in _MINUS.items():
        t = t.replace(k, v)
    t = re.sub(r"\s+", "", t)
    t = t.replace(r"\cup", "∪").replace(r"\cap", "∩").replace(r"\infty", "∞")
    parts = [p for p in re.split(r"([∪∩])", t) if p]
    if not _SET_HINT.search(t) and not any(_INTERVAL.match(p) for p in parts):
        return None
    parts = [pp.strip("()（）") if pp in "∪∩" else pp for pp in parts]
    ops = [pp for pp in parts if pp in ("∪", "∩")]
    atoms = [pp for pp in parts if pp not in ("∪", "∩")]
    if not atoms or len(set(ops)) > 1:
        return None
    atoms = sorted(atoms)
    if not ops:
        return atoms[0]
    return ops[0].join(atoms)


def _split_letter_run(m):
    """把 xy 拆成 x*y，但不拆 sqrt / pi / log 这类已知名。"""
    w = m.group(0)
    if w in _FUNCS or w in _ATOMS:
        return w
    keep = {}
    out = w
    for name in sorted(_FUNCS, key=len, reverse=True):
        if name in out:
            mark = "\x00" * len(name)
            out = out.replace(name, mark)
            keep[mark] = name
    out = "*".join(out)
    for mark, name in keep.items():
        out = out.replace("*".join("\x00" for _ in mark), name)
    return out


_FRAC = re.compile(r"\\frac\s*\{([^{}]*)\}\s*\{([^{}]*)\}")
_FUNCS = {"sqrt", "log", "ln", "sin", "cos", "tan", "cot", "sec", "csc",
          "exp", "abs", "Abs", "sinh", "cosh", "tanh", "pi"}
# C-084：sympy 的原子名不能被"字母间隐式乘法"拆开。
# 原来 \infty -> oo 之后会被拆成 o*o，于是 judge("\infty", "o\cdot o") 判等。
_ATOMS = {"oo", "nan", "zoo", "E", "I"}
_SQRT = re.compile(r"\\sqrt\s*\{([^{}]*)\}")
_SQRT1 = re.compile(r"\\sqrt\s*(\d+(?:\.\d+)?)")


_ASSIGN = re.compile(r"^\s*[A-Za-z]\s*=\s*")
# C-084：to_sympy 会无条件剥掉"单字母="前缀，于是 x=5 与 y=5 都变成 5 而判等。
# 变量名是答案的一部分，两侧都带前缀且字母不同就不可判。
_ASSIGN_FULL = re.compile(r"^\s*([A-Za-z])\s*=\s*(.+)$")


def to_sympy(s: str) -> str:
    """把常见 LaTeX 转成 sympy 可解析的表达式。只做语法翻译，不做数值化简。

    C-083：`x=5` 这类单变量赋值式 sympy 解析不了，会被判成"不可判"；
    对"求解 x"的题，`x=5` 与 `5` 是同一个答案，剥掉左侧单字母再比。
    """
    t = strip_latex(strip_prefix(s))
    t = _ASSIGN.sub("", t)
    prev = None
    while prev != t:                      # 处理嵌套 \frac{a}{\frac{b}{c}}
        prev = t
        t = _FRAC.sub(lambda m: f"(({m.group(1)})/({m.group(2)}))", t)
    t = _SQRT.sub(lambda m: f"sqrt({m.group(1)})", t)
    t = _SQRT1.sub(lambda m: f"sqrt({m.group(1)})", t)
    for a, b in ((r"\left", ""), (r"\right", ""), (r"\cdot", "*"), (r"\times", "*"),
                 (r"\div", "/"), (r"\pi", "pi"), (r"\infty", "oo"),
                 (r"\ln", "log"), (r"\log", "log")):
        t = t.replace(a, b)
    # 隐式乘法：6sqrt(2) -> 6*sqrt(2)，x(y+1) -> x*(y+1)；函数名不被拆
    t = re.sub(r"(?<=[0-9])(?![eE][-+]?\d)(?=[A-Za-z(])", "*", t)
    t = re.sub(r"[A-Za-z]{2,}", _split_letter_run, t)
    t = re.sub(r"([A-Za-z]+)\(",
               lambda m: m.group(0) if m.group(1) in _FUNCS else m.group(1) + "*(", t)
    t = re.sub(r"(?<=\))(?=[0-9A-Za-z(])", "*", t)
    return t.strip()


def judge_symbolic(pred: str, gold: str) -> tuple[Optional[bool], str]:
    """符号判定：字符串等价 -> True；sympy 等价 -> True；解析失败 -> None。

    v1.2.0：先看字符串等价。旧实现把这一步放在 except 兜底里，
    等价时返回 True、不等价时返回 False —— 后者把"解析不了"写成"答错"。
    """
    if norm_exact(pred) == norm_exact(gold):
        return True, "normalized_equal"
    # 两侧都是 "单字母=" 赋值式时，变量名必须一致（x=5 与 y=5 不是同一个答案）
    _pm = _ASSIGN_FULL.match(norm_exact(pred))
    _gm = _ASSIGN_FULL.match(norm_exact(gold))
    if _pm and _gm and _pm.group(1) != _gm.group(1):
        return None, "symbolic_var_mismatch"
    # 2516_8 是"2516 的八进制"记法，而 Python/sympy 会把它读成下划线分隔整数 25168，
    # 于是 judge("2516","2516_8") 判成"不等"。进制记法不做猜测（C-084）。
    if re.search(r"\d_\d", norm_exact(pred)) or re.search(r"\d_\d", norm_exact(gold)):
        return None, "symbolic_base_notation"
    try:
        import sympy as sp
        a = sp.sympify(to_sympy(pred))
        b = sp.sympify(to_sympy(gold))
        if a is None or b is None:
            return None, "symbolic_parse_fail"
        # 两个裸符号相比不是数学判断："ABCD" 与 "B" 不同，不等于"表达式不等"。
        # 看不懂就报不可判，别把"看不懂"写成"答错"（C-083）。
        if isinstance(a, sp.Symbol) or isinstance(b, sp.Symbol):
            return (True, "sympy_bare_symbol") if a == b else (None, "sympy_bare_symbol")
        return bool(sp.simplify(a - b) == 0), "sympy"
    except Exception:
        return None, "symbolic_parse_fail"


def judge_code(pred: str, runner: Optional[Callable[[str], bool]]) -> tuple[Optional[bool], str]:
    if runner is None:
        return None, "no_runner"
    try:
        ok = bool(runner(pred))
        return ok, "code_tests" if ok else "code_fail"
    except Exception:
        return None, "code_exception"


def judge_open(pred: str, gold: str, adjudicators: Optional[list[str]] = None,
               votes: Optional[list[bool]] = None) -> tuple[Optional[bool], str]:
    if votes is None or len(votes) < 2:
        return None, "judge_missing"
    if len(set(adjudicators or [])) < 2:
        raise ValueError("T3 requires >=2 distinct adjudicator vendors")
    if all(votes):
        return True, "judge_agree"
    if not any(votes):
        return False, "judge_agree"
    return None, "judge_disagree"


def stable_class(corrects: list[Optional[bool]]) -> dict:
    none_n = sum(1 for x in corrects if x is None)
    cc = sum(1 for x in corrects if x is True)
    n = len(corrects)
    if n != 5 or none_n >= 2:
        cls = "discard"
    elif cc == 0:
        cls = "stable_wrong"
    elif cc == 5:
        cls = "stable_correct"
    else:
        cls = "unstable"
    return {"n": n, "correct_count": cc, "none_count": none_n, "class": cls}


def dispatch(answer_type: str, pred: str, gold: str, **kw) -> tuple[Optional[bool], str, str]:
    at = (answer_type or "").lower()
    if at == "numeric":
        c, r = judge_numeric(pred, gold); return c, r, "t1"
    if at == "choice":
        c, r = judge_choice(pred, gold, kw.get("n_choices")); return c, r, "t1"
    if at == "code":
        c, r = judge_code(pred, kw.get("runner")); return c, r, "t1"
    if at == "symbolic":
        c, r = judge_symbolic(pred, gold); return c, r, "t2"
    c, r = judge_open(pred, gold, kw.get("adjudicators"), kw.get("votes"))
    return c, r, "t3"



def judge_from_text(answer_type, text, gold, n_choices=None,
                    allow_short_last_line=True, **kw):
    """真实输出入口：先抽取再判定。返回 (correct, reason, tier, strategy)。"""
    from . import extract
    if answer_type == "choice":
        val, strat = extract.extract_choice(text, n_choices)
    elif answer_type in ("numeric", "symbolic"):
        val, strat = extract.extract_answer(text, answer_type, n_choices,
                                            allow_short_last_line)
    else:
        val, strat = text, "raw"
    if val is None:
        tier = "t3" if answer_type == "open" else "t1"
        return None, "extract_fail:" + strat, tier, strat
    c, r, tier = dispatch(answer_type, val, gold, **kw)
    return c, r, tier, strat


def _frac_from_float(x: float) -> Fraction:
    """按十进制字面量把 float 还原成有理数：0.5 -> 1/2，0.6 -> 3/5。

    用二进制展开（Fraction(x)）会把 0.1 变成 3602879701896397/36028797018963968，
    与用户写的 1/10 对不上；按 str(x) 还原才符合"同一个答案的不同写法"这个意图。
    """
    try:
        return Fraction(str(x))
    except (ValueError, OverflowError):
        return Fraction(x)


def normalize_answer(text, answer_type: str = "numeric") -> str:
    """投票用的规范化键（C-024）。

    原实现直接对原始字符串计数，导致 `72°` 与 `72`、`\\(83\\)。` 与 `83`
    被当作不同答案，把本应一致的票拆散。此处按数值规范化。
    """
    if text is None:
        return ""
    if answer_type == "choice":
        c = extract_choice(text)
        return c or norm(text)
    # C-089（judge 3.4.0）：键只能由 core/numeric.py 的**严格整串**解析生成。
    # 旧实现对任意串用 findall 抓数字，于是 `\sqrt{5}` 与 `5` 得到同一个键 n:I5，
    # 判定器判它们不等、投票却并成一票（H3）。用"格式相似"冒充"语义等价"，
    # 在投票层就是把错的答案算成对。
    #
    # 键按**值**构造、不做任何量化：整数（含 5.0）-> n:I，其它 -> n:Q分子/分母。
    # 值相近与否不在键层判断——容差不是等价关系，只能由完全连接归并处理。
    lit, _why = NU.parse_literal(text)
    if lit is None:
        return "t:" + norm(text)
    return NU.key_of(lit)


def answers_equivalent(a, b, answer_type: str = "numeric", answer_format=None):
    """**无方向**的答案等价——投票用的就是这一个入口（judge 有 pred/gold 角色，不合适）。

    C-089（H5）：上一版并桶直接调 judge_numeric，而打分走 judge（可能进 sympy tier），
    两层口径不一致：judge('(\\frac{2}{2})','1') 判 True，judge_numeric 却返回
    ambiguous，于是判定器说相等的两个答案分在两个票桶里。

    顺序：
      1. 规范化键相同 -> True（同形同值）。
      2. 两边都能严格数值解析 -> numeric.compare（对称容差）。
      3. 否则走符号等价（sympy）；解析失败 -> None，调用方不得并桶。
    """
    if a is None or b is None:
        return None, "none_arg"
    ka, kb = normalize_answer(a, answer_type), normalize_answer(b, answer_type)
    if ka and ka == kb:
        return True, "key_equal"
    la, ra = NU.parse_literal(a)
    lb, rb = NU.parse_literal(b)
    if la is None:
        la, ra = NU.parse_prose(a)
    if lb is None:
        lb, rb = NU.parse_prose(b)
    if la is not None and lb is not None:
        ok, why = NU.compare(la, lb)
        return ok, why
    # C-093：符号层给出结论就用它的原因，不再用数值解析失败的原因覆盖
    ok, why = symbolic_equivalent(a, b, answer_format)
    if ok is not None:
        return ok, f"symbolic|{why}"
    if (ra if la is None else rb) == "prose_math":
        return None, f"symbolic|{why}"
    return None, (ra if la is None else rb)


class VoteResult(NamedTuple):
    """多数投票结果。三元组仍可位置解包，但字段名点明哪个能回喂判定器。

    representative: 能直接交给 judge() 的原始答案（如 "126000"）
    key:            规范化键（如 "n:I126000"），**不可**回喂 judge()
    counts:         规范化键 -> 票数
    """
    representative: object
    key: object
    counts: dict


VOTE_POLICIES = ("exact_keys", "complete_link")


def majority_vote(values, answer_type: str = "numeric", tie_prefer=None,
                  answer_format=None, vote_policy: str = "exact_keys",
                  precision=None):
    """先规范化再投票；返回 (代表值, 规范化键, 票数分布)。

    v1.2.0：tie_prefer 只在「最高票集合」内生效。旧实现只要 tk 出现在票箱里
    就采信，于是一个 1 票的答案可以击败两个 2 票的答案。
    平票且 tie_prefer 不在最高票集合内时，代表值按 （票数降序, 键字典序） 取，
    因此**与输入顺序无关**（C-089 更正：旧文档写"取先出现者"，实现一直是字典序）。
    """
    from collections import Counter
    # C-107：精度政策只改变「等价关系」，不参与聚合、不引入 gold。
    # precision=None 时完全保留历史行为（answers_equivalent + answer_format）。
    _pol = None
    if precision is not None:
        from core import precision as _P
        _pol = (precision if isinstance(precision, dict) and "policy" in precision
                else _P.resolve(precision, answer_type))

    def _eq_impl(x, y):
        if _pol is None:
            return answers_equivalent(x, y, answer_type, answer_format)[0] is True
        from core import precision as _P
        return _P.equivalent(x, y, _pol)[0] is True

    def _bucket_eq(x, y):
        """并桶用的等价关系。

        exact_keys 的票桶定义是「判定器 RTOL 容差并桶」，C-107 不改变它——
        否则精度政策会偷偷改掉 exact_keys 的语义。complete_link 才是按政策等价。
        """
        return answers_equivalent(x, y, answer_type, answer_format)[0] is True

    pairs = [(v, normalize_answer(v, answer_type)) for v in values if v is not None]
    if not pairs:
        return VoteResult(None, None, {})
    cnt = Counter(k for _, k in pairs)
    merged_of = {}          # 原始键 -> 归并后的票桶键
    groups = []             # 票桶；非数值题型不并桶，但下面 tie_prefer 要读它
    if vote_policy not in VOTE_POLICIES:
        raise ValueError(f"vote_policy 必须是 {VOTE_POLICIES} 之一，收到 {vote_policy!r}")
    # C-101：默认 exact_keys 只做数值容差并桶（C-087/C-089 行为不变）；
    # complete_link 额外对 vector/interval/finite_set 按判定器等价关系完全连接并桶。
    _merge = (answer_type == "numeric" and vote_policy == "exact_keys") or \
             (vote_policy == "complete_link" and
              (answer_type == "numeric" or answer_format in ("vector", "interval", "finite_set")))
    if _merge and len(cnt) > 1:
        # 只需处理数值型：choice/text 的键相等等价于同形，没有容差这一层。
        # C-086：字符串键只能对齐"同值不同写法"（1/2 与 0.5）。判定器的等价关系
        # 还含一层相对容差（1.2345678 与 1.2345679 判等），键做不到。
        #
        # C-087：上一版按"代表值"逐个归并，而相对容差**不是传递关系**：
        # 1.0000≈1.0009、1.0009≈1.0018，但 1.0000≉1.0018，链式合并会把
        # 判定器明确判不等的两端算成一票。现在改成**完全连接**：
        # 一个桶只有与组内**每一个**成员都判等才并入，于是
        # "judge 说不等 -> 一定不同票"成立（"说等 -> 同票"在传递闭包冲突时
        # 无法同时成立，此时优先保证不误并）。
        rep_raw = {}
        for raw, k in pairs:
            rep_raw.setdefault(k, raw)
        for k in sorted(cnt, key=lambda k: (-cnt[k], k)):
            raw = rep_raw.get(k, k)
            # C-089（H5）：用无方向的 answers_equivalent，和"打分"同一套关系。
            _eq = _eq_impl if vote_policy == "complete_link" else _bucket_eq
            hit = next((g for g in groups
                        if all(_eq(raw, m) for m in g["items"])), None)
            if hit is None:
                groups.append({"key": k, "n": cnt[k], "items": [raw]})
                merged_of[k] = k
            else:
                hit["items"].append(raw)
                hit["n"] += cnt[k]
                merged_of[k] = hit["key"]
        cnt = Counter({g["key"]: g["n"] for g in groups})
    top_n = max(cnt.values())
    tied = [k for k, c in cnt.items() if c == top_n]
    key = min(tied)          # C-101：无有效偏好时按规范化键字典序，与输入顺序无关
    if len(tied) > 1 and tie_prefer is not None:
        tk = normalize_answer(tie_prefer, answer_type)
        # C-088：容差归并后一个票桶可能含多个原始键，而 tied 只保留代表键。
        # 原来直接拿 tk 去比，只要首选答案被并进别的桶就认不出来，偏好静默失效
        # （["1.0000","1.0009","2.0000","2.0009"] + tie_prefer="2.0009" 会选 1.0000）。
        tk = merged_of.get(tk, tk)
        if tk in tied:
            key = tk
        else:
            # C-089：首选值可能换了等价写法、且不在原始键集合里（例如写成
            # "2.00090" 而桶的代表是 "2.0009"）。按等价关系找桶，而不是只比键。
            # C-090：非数值题型没有票桶（groups 为空），回退到 键 -> 原始串。
            rep_of = ({g["key"]: g["items"][0] for g in groups}
                      if groups else {k: raw for raw, k in pairs})
            cand = [k for k in tied if _eq_impl(tie_prefer, rep_of.get(k, k))]
            # 非传递容差下可能同时等价于多个并列桶：按 (票数降序, 键字典序) 取第一个，
            # 保证结果与输入顺序无关。
            if cand:
                key = sorted(cand, key=lambda k: (-cnt[k], k))[0]
    rep = next(v for v, k in pairs if merged_of.get(k, k) == key)
    return VoteResult(rep, key, dict(cnt))

_INTERVAL_ONE = re.compile(r"^\s*([\[(])\s*(.+?)\s*,\s*(.+?)\s*([\])])\s*$")


def _num_endpoint(txt: str):
    """端点 -> sympy 表达式；解析不了返回 None。"""
    try:
        import sympy as sp
        e = sp.sympify(to_sympy(txt), rational=True)
        return e
    except Exception:
        return None


def parse_interval(s: str):
    """单个区间的结构化表示；不是单区间返回 None。

    返回 dict(lower, upper, left_closed, right_closed, empty)。
    端点用 sympy 规范化，因此 [0,1] 与 [0.0,1.0] 得到同一个结构。
    """
    t = strip_latex(unicodedata.normalize("NFKC", str(s or "")))
    for k, v in _MINUS.items():
        t = t.replace(k, v)
    t = t.replace(r"\infty", "∞").replace("∞", "oo").strip()
    m = _INTERVAL_ONE.match(t)
    if not m:
        return None
    lo, hi = _num_endpoint(m.group(2)), _num_endpoint(m.group(3))
    if lo is None or hi is None:
        return None
    lc, rc = m.group(1) == "[", m.group(4) == "]"
    try:
        empty = bool(lo > hi) or (bool(lo == hi) and not (lc and rc))
    except TypeError:
        return None
    return dict(lower=lo, upper=hi, left_closed=lc, right_closed=rc, empty=empty)


ANSWER_FORMATS = ("auto", "expression", "interval", "vector", "finite_set")


def check_answer_format(fmt):
    """校验取值；拼错必须报错，不静默退回 auto（C-095）。"""
    f = "auto" if fmt is None else str(fmt).strip().lower()
    if f not in ANSWER_FORMATS:
        raise ValueError(f"unknown answer_format: {fmt!r}; 允许 {ANSWER_FORMATS}")
    return f


def symbolic_equivalent(a, b, answer_format=None):
    """符号答案的**无方向**等价，统一原因码（不带 "symbolic|" 前缀，由调用方加）。

    顺序（C-093 定案）：
      1. 规范化字符串相同 -> True
      2. 单区间结构化比较 -> True/False（端点不同可证不等；空区间单独处理）
      3. 显式有限集合 {..} 比较 -> True/False
      4. 区间并/交规范形相同 -> True；不同 -> None（不因规范形不同判错）
      5. 赋值式 / sympy 等价 -> True/False/None
    """
    if a is None or b is None:
        return None, "none_arg"
    fmt = check_answer_format(answer_format)
    if fmt == "vector":
        return vector_equivalent(a, b)
    if fmt == "finite_set":
        return finite_set_equivalent(a, b)
    if fmt == "interval":
        ia, ib = parse_interval(a), parse_interval(b)
        if ia is not None and ib is not None:          # 单区间：保持原 reason 码
            return _compare_intervals(ia, ib)
        ua, ub = parse_interval_union(a), parse_interval_union(b)
        if ua is not None and ub is not None:          # C-106：并集
            return _compare_interval_unions(ua, ub)
        return None, "interval_parse_fail"
    if norm_exact(a) == norm_exact(b):
        return True, "normalized_equal"

    # C-106：并集只在显式 answer_format=interval 下启用（opt-in）。
    # auto 路径保持单区间语义——放宽它会让已归档的 230 题出现三值变化，
    # 那需要单独的版本升级与归档重生成，不混进"新增题型支持"。
    ia, ib = parse_interval(a), parse_interval(b)
    if ia is not None and ib is not None:
        return _compare_intervals(ia, ib)

    def _finite_set(t):
        u = norm_exact(t)
        if not (u.startswith("{") and u.endswith("}")):
            return None
        body = u[1:-1].strip()
        if not body:
            return frozenset()
        parts = [x for x in re.split(r"[,，]", body) if x.strip()]
        out = set()
        for x in parts:
            e = _num_endpoint(x)
            if e is None:
                return None
            out.add(str(e))
        return frozenset(out)

    sa, sb = _finite_set(a), _finite_set(b)
    if sa is not None and sb is not None:
        return (True, "set_equal") if sa == sb else (False, "set_mismatch")

    ca, cb = canon_set(a), canon_set(b)
    if ca is not None and cb is not None:
        if ca == cb:
            return True, "set_canon_equal"
        return None, "set_canon_diff"

    ok, why = judge_symbolic(a, b)
    if ok is None:
        return None, why
    return ok, why

def _norm_inf_closed(iv):
    """C-097：±∞ 处的闭端没有意义，统一规范化为开放，避免 (2,oo] 与 (2,oo) 被当成两个集合。"""
    try:
        import sympy as _sp
        if iv["upper"] == _sp.oo and iv["right_closed"]:
            iv = dict(iv, right_closed=False)
        if iv["lower"] == -_sp.oo and iv["left_closed"]:
            iv = dict(iv, left_closed=False)
    except Exception:
        pass
    return iv


def _compare_intervals(ia, ib):
    """区间结构化比较（供 auto 与显式 interval 共用）。"""
    ia, ib = _norm_inf_closed(ia), _norm_inf_closed(ib)
    if ia["empty"] and ib["empty"]:
        return True, "interval_empty_equal"
    if ia["empty"] != ib["empty"]:
        return False, "interval_mismatch"
    try:
        same = bool(ia["lower"] == ib["lower"] and ia["upper"] == ib["upper"])
    except TypeError:
        return None, "interval_undecidable"
    if same and ia["left_closed"] == ib["left_closed"] \
            and ia["right_closed"] == ib["right_closed"]:
        return True, "interval_equal"
    if not same:
        return False, "interval_mismatch"
    return False, "interval_endpoint_open_mismatch"


_UNION_SEP = re.compile(r"\s*(?:∪|\\cup|\\bigcup|\\cup\b|\bU\b|\bor\b)\s*")


def parse_interval_union(s):
    """区间并集 -> 已合并、已排序的分量列表；任一分量解析失败返回 None。

    单区间也合法（返回长度 1 的列表），因此并集比较可以覆盖原有代码路径。
    集合语义：重叠或相接（含端点闭合条件）的分量合并，如 [0,1)∪[1,2] -> [0,2]。
    """
    t = strip_latex(unicodedata.normalize("NFKC", str(s or "")))
    for k, v in _MINUS.items():
        t = t.replace(k, v)
    t = t.replace(r"\infty", "∞").replace("∞", "oo").strip()
    parts = [x for x in _UNION_SEP.split(t) if x.strip()]
    if not parts:
        return None
    comps = []
    for part in parts:
        iv = parse_interval(part)
        if iv is None:
            return None
        if not iv["empty"]:
            comps.append(_norm_inf_closed(iv))
    return _merge_union(comps)


def _merge_union(comps):
    """按集合语义合并重叠/相接区间。"""
    comps = sorted(comps, key=lambda iv: (str(iv["lower"]), iv["left_closed"]))
    out = []
    for iv in comps:
        if not out:
            out.append(dict(iv))
            continue
        cur = out[-1]
        try:
            overlap = bool(iv["lower"] < cur["upper"]) or (
                bool(iv["lower"] == cur["upper"]) and (cur["right_closed"] or iv["left_closed"]))
        except TypeError:
            return None
        if not overlap:
            out.append(dict(iv))
            continue
        if bool(iv["upper"] > cur["upper"]):
            cur["upper"], cur["right_closed"] = iv["upper"], iv["right_closed"]
        elif bool(iv["upper"] == cur["upper"]):
            cur["right_closed"] = cur["right_closed"] or iv["right_closed"]
    return out


def _compare_interval_unions(ua, ub):
    """并集等价：分量数量、端点、开闭必须逐一相同（合并后已唯一）。"""
    if ua is None or ub is None:
        return None, "interval_union_parse_fail"
    if len(ua) != len(ub):
        return False, "interval_union_mismatch"
    for x, y in zip(ua, ub):
        try:
            same = bool(x["lower"] == y["lower"] and x["upper"] == y["upper"])
        except TypeError:
            return None, "interval_union_undecidable"
        if not (same and x["left_closed"] == y["left_closed"]
                and x["right_closed"] == y["right_closed"]):
            return False, "interval_union_mismatch"
    return True, "interval_union_equal"


def finite_set_equivalent(a, b):
    """无序有限多重集等价（C-095 显式分派）。

    "{1,2}" 与 "{2,1}" 相等；"[2,1]" 在 finite_set 声明下按集合比较，不再当区间。
    元素按 NU.compare 连边后求最大匹配（容差关系不传递，不是真正的等价类），
    匹配不上即不等。
    """
    def parse(t):
        u = strip_latex(unicodedata.normalize("NFKC", str(t or ""))).strip()
        if len(u) < 2 or u[0] not in "{[" or u[-1] not in "}]":
            return None
        if "{[".index(u[0]) != "}]".index(u[-1]):    # C-097：拒绝混用闭合
            return None
        parts = [x for x in (_split_top_commas(u[1:-1]) or []) if x.strip()]
        return parts if parts else []                  # 空集是合法集合

    pa, pb = parse(a), parse(b)
    if pa is None or pb is None:
        return None, "finite_set_parse_fail"
    if not pa and not pb:
        return True, "finite_set_equal"
    va = [NU.parse_literal(x)[0] for x in pa]
    vb = [NU.parse_literal(x)[0] for x in pb]
    if any(v is None for v in va) or any(v is None for v in vb):
        return None, "finite_set_parse_fail"
    if len(va) != len(vb):
        return False, "finite_set_size_mismatch"
    # C-110：元素匹配必须求最大匹配，不能贪心。
    # 反例（真实归档形态）：[1.0009, 1.0000] vs [1.0000, 1.0018]
    #   RTOL=1e-3 下 1.0009~1.0000 与 1.0009~1.0018 都判等，贪心会把 1.0009 先配给
    #   1.0000，剩下 1.0000 配不上 1.0018，于是错判 False；实际存在匹配
    #   1.0009~1.0018、1.0000~1.0000，应为 True。
    n = len(va)
    adj = [[j for j in range(n) if NU.compare(va[i], vb[j])[0] is True] for i in range(n)]
    match_b = [-1] * n

    def _try(i, seen):
        for j in adj[i]:
            if seen[j]:
                continue
            seen[j] = True
            if match_b[j] == -1 or _try(match_b[j], seen):
                match_b[j] = i
                return True
        return False

    for i in range(n):
        if not _try(i, [False] * n):
            return False, "finite_set_mismatch"
    return True, "finite_set_equal"


def _split_top_commas(body: str):
    """按括号深度切分顶层逗号；切不开返回 None。"""
    out, depth, cur = [], 0, []
    for ch in body:
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
            if depth < 0:
                return None
        if ch == "," and depth == 0:
            out.append("".join(cur))
            cur = []
        else:
            cur.append(ch)
    if depth != 0:
        return None
    out.append("".join(cur))
    return [x.strip() for x in out]


def vector_equivalent(pred, gold):
    """有序数值向量：逐分量比较，分量走 core.numeric 的对称容差（C-094）。

    与区间/有限集语义严格区分：向量有序、分量有意义，才允许容差。
    """
    def parse(t):
        # C-096：先剥 LaTeX 定界符（\((1,2)\) 与 (1,2) 同等对待）
        u = strip_latex(unicodedata.normalize("NFKC", str(t or ""))).strip()
        if not u or u[0] not in "([" or u[-1] not in ")]":
            return None
        if "([".index(u[0]) != ")]".index(u[-1]):      # C-097：拒绝混用闭合
            return None
        parts = _split_top_commas(u[1:-1])
        if not parts or len(parts) < 2 or any(x == "" for x in parts):
            return None
        return parts

    pa, pg = parse(pred), parse(gold)
    if pa is None or pg is None:
        return None, "vector_parse_fail"
    if len(pa) != len(pg):
        return False, "vector_length_mismatch"

    undecided = False
    tol_used = False
    for x, y in zip(pa, pg):
        la, ra = NU.parse_literal(x)
        lb, rb = NU.parse_literal(y)
        if la is not None and lb is not None:
            ok, why = NU.compare(la, lb)
            if ok is False:
                return False, "vector_component_mismatch"
            if ok is None:
                undecided = True
            elif why != "exact":
                tol_used = True
            continue
        ok, why = symbolic_equivalent(x, y)
        if ok is False:
            return False, "vector_component_mismatch"
        if ok is None:
            undecided = True
    if undecided:
        return None, "vector_component_undecidable"
    return True, ("vector_tol" if tol_used else "vector_equal")

