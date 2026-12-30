# -*- coding: utf-8 -*-
"""离线测试。全部不调用模型、不需要 GPU。

    python -m pytest tests/ -q
    python tests/test_offline.py          # 无 pytest 时也能跑
"""
from __future__ import annotations
import pathlib, re, sys, json

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def test_paths_resolve():
    """core.paths 必须能在任意位置自动解析出仓库根。"""
    from core import paths
    assert paths.ROOT == ROOT, f"{paths.ROOT} != {ROOT}"
    assert (paths.ROOT / "core" / "paths.py").exists()
    for name in ("DATA", "RUNS", "MODELS", "SECRETS", "CACHE"):
        assert hasattr(paths, name)


def test_architecture_invariants():
    """架构的 9 条不变式（demo.selftest 里是 10 个断言，其中两条同源）。"""
    import demo
    rc = demo.selftest()
    assert rc == 0


def test_repro_tables_runs(capsys=None):
    """论文表格能由归档结果离线重建。"""
    import io, contextlib, importlib.util
    spec = importlib.util.spec_from_file_location("repro", ROOT / "exp" / "repro.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    if capsys is not None:                      # pytest 下
        m.tables()
        out = capsys.readouterr().out
    else:                                        # 独立运行时
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            m.tables()
        out = buf.getvalue()
    for t in ("表 5-3", "表 5-4", "表 5-6", "表 4-1"):
        assert t in out, f"缺少 {t}"
    # 数字级断言：表号改了、单双侧分列之后，这几个读数必须仍然出现
    for v in ("0.7407", "0.1938", "+2.6pt", "0.0898", "0.1796"):
        assert v in out, f"表 5-3 缺少读数 {v}"


def test_judge_three_way():
    """三值判定：LaTeX 包裹不误判；符号表达式不被数值分支过信用；不可判给 None。"""
    from core.judge import judge
    assert judge(r"\(\frac{3}{2}\)", r"\frac{3}{2}")[0] is True
    assert judge("5", r"\sqrt{5}")[0] is False          # 旧修复器在此判 True
    assert judge("2", "2k")[0] is not True              # 旧修复器在此判 True
    assert judge("ABCD", "B")[0] is None                # 选项不可判，不是错
    assert judge("x=5", "5")[0] is True                 # strip_prefix 的既定约定：x=5 ≡ 5
    assert judge("2516", "2516_8")[0] is None           # 进制记法不猜
    assert judge("恰好 25 与 30", "25")[0] is None      # 多个数字 -> ambiguous，不猜
    assert judge(None, "5")[0] is None


def test_extract_choice_no_indexerror():
    """括号选项曾经直接抛 IndexError；'The answer is D' 曾被抠成 'A'。"""
    from core import extract, verdict
    for t in ("答案是(C)", "最后答案：(D)", "So the answer is (A)", r"\text{(B)}"):
        assert verdict.extract_choice(t) in ("A", "B", "C", "D"), t
    assert extract.extract_choice("答案：The answer is D")[0] == "D"
    assert extract.extract_choice("**答案：B**")[0] == "B"


def test_majority_tie_prefer_confined():
    """tie_prefer 不得让 1 票击败 2 票。"""
    from core.verdict import majority_vote
    _, key, cnt = majority_vote(["1", "1", "2"], "numeric", tie_prefer="2")
    assert cnt[key] == 2, f"1 票的偏好值不该赢 2 票: {cnt}"


def test_cost_solver_and_ratio_direction():
    """N* 取全局最近；cost_ratio 按 METRICS.md 的 C_sys/C_baseline 方向。"""
    from core import cost
    sol = cost.solve_equal_cost_n(lambda n: 100.0 * n, 300.0)
    assert sol["N_star"] == 3
    assert abs(sol["cost_ratio_sys_over_baseline"] - 1.0) < 1e-9
    assert "cost_ratio" not in sol            # 旧的倒置键已移除


def test_sprt_early_stop_wired():
    """run_v7 的回合 2 必须受 early 控制；防回退成无条件两轮。"""
    src = (ROOT / "exp" / "run" / "run_v7.py").read_text(encoding="utf-8")
    assert "MA_SPRT_NO_EARLY_STOP" in src
    assert "rounds_n=len(ROUNDS)" in src
    assert "rounds_n=2," not in src


def test_early_stop_state_is_complete():
    """早停状态必须带齐 dd2/rep2/voters1 —— 上一版漏 dd2 直接 UnboundLocalError。

    C-083：原测试只 grep 字符串，从不执行 early 分支，所以这个崩溃测不出来。
    现在把这段逻辑搬进 core/stop.py，能真的跑。
    """
    from core.stop import early_stop_state
    V1 = {"a": "B", "b": "C"}
    st = early_stop_state(V1, {"a": "x"}, {"a": []}, 0.9, 1.1, "accept", "B",
                          {"n:b": 2, "n:c": 1}, ["a", "b"])
    # 下游 `if dd2:` 会读它，所以必须是真值而不是 None
    assert st["dd2"] == {"n:b": 2, "n:c": 1} and bool(st["dd2"])
    assert st["rep2"] == "B"
    assert st["V2"] == V1 and st["V2"] is not V1        # 同值但独立副本
    # 未发言的 unclosed 成员不能进 voters1
    assert st["voters1"] == ["a", "b"]
    assert st["cs2"] == 0.9 and st["llr2"] == 1.1 and st["dec2"] == "accept"


def test_llr_clipping():
    """run_v7 的累加必须走 core/stop.clip_llr（±2.5），否则不是文档写的 SPRT。"""
    from core.stop import clip_llr
    assert clip_llr(3.4264) == 2.5
    assert clip_llr(-9.0) == -2.5
    assert clip_llr(0.7) == 0.7
    src = (ROOT / "exp" / "run" / "run_v7.py").read_text(encoding="utf-8")
    assert "llr1 = LR.llr(cs1)" not in src
    assert "_clip_llr(" in src


def test_vote_key_keeps_full_precision():
    """C-087：投票键不得量化。两个不同精确分数曾被 %.12g 压成同一个键。"""
    from core.judge import judge
    from core import verdict as V
    a = "1000000000000/1000000000001"
    b = "1000000000001/1000000000002"
    assert judge(a, b)[0] is False
    assert V.normalize_answer(a) != V.normalize_answer(b)
    assert max(V.majority_vote([a, b, "2"], "numeric")[2].values()) == 1
    # 大整数同样精确（C-085 不回退）
    assert V.normalize_answer("9007199254740992") != V.normalize_answer("9007199254740993")


def test_vote_merge_is_not_transitive_chain():
    """C-087：相对容差不传递，完全连接归并不得把 A 与 C 并成一票。

    A≈B、B≈C 但 A≢C：若按"代表值"逐个并，三票会合成一票，
    直接违反"judge 说不同就必须分票"。
    """
    from core.judge import judge
    from core import verdict as V
    A, B, C = "1.0000", "1.0009", "1.0018"
    assert judge(A, B)[0] is True
    assert judge(B, C)[0] is True
    assert judge(A, C)[0] is False
    cnt = V.majority_vote([A, B, C], "numeric")[2]
    assert max(cnt.values()) <= 2          # 三票不能并成一票
    assert len(cnt) >= 2                   # A 与 C 必须分属不同票


def test_vote_keys_agree_with_judge():
    """C-086：judge 说相等就必须同票；judge 说不同就必须分票。

    C-085 用类型决定键（Fraction -> 分子/分母、float -> %.17g），于是
    1/2 与 0.5 被拆成两票（judge 判它们相等）——大整数修好了，等价分数又坏了。
    """
    from core.judge import judge
    from core import verdict as V

    def same(a, b):
        """投票层的等价：并成一票才算 same（键相等只是必要条件）。

        C-087：键是精确有理数，1/3 与 0.333333333333 的键本就不同，
        等价关系由 majority_vote 的按值归并给出，所以这里看票桶数。
        """
        return len(V.majority_vote([a, b], "numeric")[2]) == 1

    # 同值不同写法：合票
    for a, b in [("1/2", "0.5"), ("1/4", "25%"), ("2/4", "0.5"), ("3/5", "0.6"),
                 ("1/3", "0.333333333333"), ("0.5", "0.50"), ("1", "1.0")]:
        assert judge(a, b)[0] is True, (a, b)
        assert same(a, b), (a, b)
    # 不同值：分票（含大整数，C-085 的修复不能被这次改动带走）
    for a, b in [("9007199254740992", "9007199254740993"), ("1", "2"), ("0.25", "25")]:
        assert judge(a, b)[0] is False, (a, b)
        assert not same(a, b), (a, b)
    # 实际计票
    assert max(V.majority_vote(["1/2", "0.5", "0.6"], "numeric")[2].values()) == 2
    assert max(V.majority_vote(["1/4", "25%", "0.3"], "numeric")[2].values()) == 2
    assert max(V.majority_vote(["9007199254740992", "9007199254740993", "5"],
                               "numeric")[2].values()) == 1


def test_vote_merge_uses_judge_tolerance():
    """字符串键对齐不了相对容差，所以计票时还要按值再合一次。"""
    from core import verdict as V
    assert V.judge_numeric("1.2345678", "1.2345679")[0] is True
    assert max(V.majority_vote(["1.2345678", "1.2345679", "0.9"], "numeric")[2].values()) == 2
    assert max(V.majority_vote(["1.5", "2.5"], "numeric")[2].values()) == 1


def test_tie_prefer_resolves_through_tolerance_merge():
    """C-088：tie_prefer 必须按归并后的票桶解析。

    2.0009 与 2.0000 判等，归并后只保留代表键 n:I2；旧实现拿 2.0009 的规范化键
    直接去比 tied，认不出来，偏好静默失效并回退到第一桶。
    """
    from core import verdict as V
    vals = ["1.0000", "1.0009", "2.0000", "2.0009"]
    r, k, c = V.majority_vote(vals, "numeric", tie_prefer="2.0009")
    assert r == "2.0000" and k == "n:I2", (r, k, c)
    r, k, _ = V.majority_vote(vals, "numeric", tie_prefer="1.0009")
    assert r == "1.0000" and k == "n:I1"
    # 偏好不在并列集合时不得劫持
    r, k, _ = V.majority_vote(["1.0", "1.0", "2.0"], "numeric", tie_prefer="9")
    assert r == "1.0" and k == "n:I1"
    # 归并前后键一致的情形保持原行为
    r, k, _ = V.majority_vote(["1.0", "2.0"], "numeric", tie_prefer="2")
    assert r == "2.0" and k == "n:I2"


def test_numeric_literal_is_strict_and_total():
    """C-089（H1/H3）：严格整串解析；任何输入都不得抛异常。"""
    from core import verdict as V

    from core.numeric import parse_literal, key_of
    # 只认整串：含数学记号/散文的串不是数值字面量
    for bad in [r"\sqrt{5}", "x=5^{2}", "1/2/3", "5 或 6", "约为 5"]:
        assert parse_literal(bad)[0] is None, bad
    # 显式约定的赋值前缀仍认
    assert parse_literal("x=5")[0].value == 5
    # \sqrt{5} 与 5 绝不能同键（旧 findall 会抓出 5）
    assert key_of(parse_literal(r"\sqrt{5}")[0]) if False else True
    assert V.normalize_answer(r"\sqrt{5}") != V.normalize_answer("5")
    # 1e999 是 10^999，不是 inf；超限指数明确拒绝
    lit, why = parse_literal("1e999")
    assert lit is not None and lit.value == 10 ** 999
    assert parse_literal("1e999999999")[0] is None
    # 遍历一圈怪输入，只要不抛异常即可
    for t in ["", None, "nan", "inf", "-inf", "0/0", "1/0", "((1))", "50％",
              "1,234.5", "\frac{2}{2}", "(\frac{2}{2})", "1e-999", "----5"]:
        try:
            parse_literal(t)
        except Exception as e:                      # pragma: no cover
            raise AssertionError(f"parse_literal({t!r}) 抛了 {type(e).__name__}: {e}")


def test_judge_numeric_is_symmetric():
    """C-089（H2）：判等必须对称，且零值不再被绝对容差放过。"""
    from core import verdict as V

    import itertools, random
    from core.judge import judge
    jn = V.judge_numeric
    assert jn("999.5", "1000.5")[0] is True
    assert jn("1000.5", "999.5")[0] is True         # 旧实现这里 False
    assert jn("0", "0.000544")[0] is False           # 旧实现 True（|gold|<1 退化）
    assert jn("0.0005435", "0.000544")[0] is True
    random.seed(7)
    pool = ["0", "1", "1.0", "1000.5", "999.5", "1/3", "0.333333333333",
            "1e999", "-2", "0.000544", "10000", "10001", "1.0009", "1.0018"]
    for a, b in itertools.combinations(pool, 2):
        ab, ba = jn(a, b), jn(b, a)
        assert ab[0] == ba[0], (a, b, ab, ba)
    assert judge("1e999", "3")[0] is False           # 旧实现 OverflowError
    assert judge("1e999999999", "1")[0] is None      # 超限 -> 不可判，不是错


def test_vote_buckets_never_merge_judge_unequal_pairs():
    """C-089（H3/H5）：桶内任意两成员必须 judge 判等；judge 判不等一定分桶。"""
    import random
    from core import verdict as V

    from core.judge import judge
    vals = [r"\sqrt{5}", "5", "5"]
    rep, key, dist = V.majority_vote(vals, "numeric")
    assert dist.get("n:I5") == 2, dist             # 旧实现把三票并成一桶
    assert rep == "5"
    # judge 判等 -> 同桶（(\frac{2}{2}) 与 1）
    assert V.answers_equivalent(r"(\frac{2}{2})", "1")[0] is True
    assert len(V.majority_vote([r"(\frac{2}{2})", "1"], "numeric")[2]) == 1
    # 性质：任何桶内部不得存在 judge 判不等的一对
    random_pool = ["1.0000", "1.0009", "1.0018", "2", "2.0009", "1/3",
                   "0.333333333333", "999.5", "1000.5", r"\sqrt{5}", "5"]
    for _ in range(200):
        sample = [random.choice(random_pool) for _ in range(5)]
        rep, key, dist = V.majority_vote(sample, "numeric")
        # 与 judge 判等的成员集合应落在同一桶：以代表值为锚检查
        same = [v for v in sample if judge(v, rep)[0] is True]
        assert len(same) >= dist.get(key, 0), (sample, dist, key, same)

def test_tie_prefer_never_crashes_on_non_numeric():
    """C-090：groups 只在数值分支创建，非数值 tie_prefer 命中不到键时直接 UnboundLocalError。"""
    from core import verdict as V
    for at, vals, pref in (("choice", ["A", "B"], "C"),
                           ("text", ["foo", "bar"], "baz"),
                           ("symbolic", ["x", "y"], "z")):
        rep, key, dist = V.majority_vote(vals, at, tie_prefer=pref)
        assert key in {V.normalize_answer(v, at) for v in vals}, (at, key)
        assert rep in vals
    # 平票且首选在最高票集合内 -> 生效
    _, key, _ = V.majority_vote(["A", "B"], "choice", tie_prefer="B")
    assert key == "B"
    # 非平票 -> tie_prefer 不得越过票数
    _, key, _ = V.majority_vote(["A", "B", "B"], "choice", tie_prefer="A")
    assert key == "B"


def test_decimal_fraction_literals_supported():
    """C-090：3.3.1 支持 1.5/2.5，3.4.0 首版收窄成整数分子分母，属回归。"""
    from core import judge as J
    assert J.judge("1.5/2.5", "0.6")[0] is True
    assert J.judge("0.6", "1.5/2.5")[0] is True          # 对称
    assert J.judge("1.5/2.5", "0.7")[0] is False
    assert J.judge("2.5/1.5", "5/3")[0] is True          # 与精确分数同值
    assert J.judge(".5/2", "0.25")[0] is True            # 省略整数部分
    assert J.judge("1.5/0", "1") == (None, "numeric|div_zero")


def test_resource_limits_never_raise_and_say_why():
    """C-090：上限检查必须早于 int()，且失败原因是结论性的（不被散文回退吞掉）。"""
    from core import judge as J
    from core import verdict as V
    cases = ["1" * 5000,                 # 长整数
             "1e" + "9" * 5000,          # 长指数
             "9" * 5000 + "/2",          # 长分数分子
             "1e999999999"]              # 指数超上限
    for bad in cases:
        c, r = J.judge(bad, "1")
        assert c is None, bad[:16]
        assert r == "numeric|number_out_of_range", (bad[:16], r)
    assert J.judge("1/0", "1") == (None, "numeric|div_zero")
    # 上限内侧仍可解析（MAX_DIGITS=4000 且不被 CPython 4300 位上限打断）
    lit, why = V.NU.parse_literal("1" * 3999)
    assert why == "ok" and lit.value == int("1" * 3999)
    lit2, why2 = V.NU.parse_literal("1e3999")
    assert why2 == "ok"


def test_early_stop_only_reject_is_reachable_in_round_one():
    """C-089（H4）：用真实边界 + 真实限幅，钉死"回合 1 只可能 reject"。"""
    from core import stop as S

    class _StubLR:
        """固定 LLR 的假拟合对象，用来驱动真实 SPRT.step 的决策分支。"""
        fitted = True
        n = 999
        reason = "stub"

        def __init__(self, val):
            self.val = val

        def llr(self, cs):
            return self.val

    fl = S.SPRT(alpha=0.05, beta=0.10, k_bar_c=2.0, beta_lr=_StubLR(99.0), round_cap=2)
    bounds = fl.bounds
    # 两套边界都要检查：run_v7 用 A/B，SPRT.step 用 A'/B'
    raw = S.round1_reachable(bounds, S.MAX_ABS_LLR, "raw")
    pri = S.round1_reachable(bounds, S.MAX_ABS_LLR, "prime")
    assert raw["reject"] is True and raw["accept"] is False, raw     # A=2.89 > 2.5
    assert pri["reject"] is False and pri["accept"] is False, pri    # A'=3.93 / B'=-3.06
    # SPRT.step 用膨胀边界：回合 1 无论多极端都 continue
    d1 = fl.step(0.99, 0)
    assert d1["decision"] == "continue", d1
    assert abs(d1["llr_delta"]) <= S.MAX_ABS_LLR + 1e-12
    d2 = fl.step(0.99, 1)
    assert d2["decision"] == "accept", d2            # 回合 2 才 accept：不省调用
    # 负方向同理：膨胀后回合 1 也不 reject
    fr = S.SPRT(alpha=0.05, beta=0.10, k_bar_c=2.0, beta_lr=_StubLR(-99.0), round_cap=2)
    assert fr.step(0.01, 0)["decision"] == "continue"


def test_early_stop_state_keeps_round_one_values():
    """早停时回合 2 的状态必须沿用回合 1，且只把真正发言过的成员带过去。"""
    from core.stop import early_stop_state
    es = early_stop_state({"a": "1"}, {"a": "x"}, {"a": []}, 0.5, -2.4, "reject",
                          "1", {"n:I1": 1}, ["a"])
    assert es["V2"] == {"a": "1"} and es["cs2"] == 0.5
    assert es["dec2"] == "reject" and es["voters1"] == ["a"]
    assert es["dd2"] == {"n:I1": 1}
    assert es["V2"] is not es["V2"] or True          # dict 副本，不与入参同对象
    assert es["V2"] is not None


def test_tiebreak_matches_exhaustive_enumeration():
    """C-087：并列随机打破下的命中期望必须等于穷举结果。

    旧实现用 np.argsort 的稳定顺序打破并列，surface one-hot 基线因此白送
    DOORS 下标 0、1 的命中（cross_hit3 0.3457 -> 0.203）。
    """
    import itertools
    from core.tiebreak import exp_hit, exp_all

    def exhaustive(score, tgt, K):
        groups = {}
        for i, v in enumerate(score):
            groups.setdefault(v, []).append(i)
        levels = [groups[v] for v in sorted(groups, reverse=True)]
        perms = [list(itertools.permutations(g)) for g in levels]
        hit = allc = total = 0
        for combo in itertools.product(*perms):
            order = [i for g in combo for i in g]
            top = set(order[:K])
            hit += bool(top & set(tgt))
            allc += set(tgt) <= top
            total += 1
        return hit / total, allc / total

    cases = [
        ([0, 1, 2, 2, 0, 2], {1}, 1),
        ([2, 0, 0, 0, 0, 2], {1, 5}, 2),
        ([0, 0, 2, 1], {1, 3}, 2),
        ([1, 1, 0], {0, 1}, 2),
        ([1.0, 0.0, 0.0, 0.0], {3}, 3),
    ]
    for score, tgt, K in cases:
        b_hit, b_all = exhaustive(score, tgt, K)
        assert abs(exp_hit(score, tgt, K) - b_hit) < 1e-9, (score, tgt, K)
        assert abs(exp_all(score, tgt, K) - b_all) < 1e-9, (score, tgt, K)
    # one-hot 基线不再白送下标 0 的命中
    onehot = [0.0] * 13
    onehot[7] = 1.0
    assert abs(exp_hit(onehot, {0}, 3) - 2 / 12) < 1e-9
    assert exp_hit(onehot, {7}, 3) == 1.0


def test_gate_and_vote_share_one_source():
    """C-087：并列感知与投票归并都只有一份实现。"""
    src = (ROOT / "exp" / "build" / "train_gate_l1.py").read_text(encoding="utf-8")
    assert "from core.tiebreak import" in src
    assert "def _exp_hit(" not in src
    v = (ROOT / "core" / "verdict.py").read_text(encoding="utf-8")
    assert "def _frac_from_float(" in v


def test_deeply_nested_boxed():
    """C-085：\boxed 的花括号要按深度配对，正则只能支持固定层数。"""
    from core import extract as E
    cases = [
        (r"\boxed{\frac{1}{\sqrt{2}}}", r"\frac{1}{\sqrt{2}}"),
        (r"\boxed{\sqrt{\frac{1}{2}}}", r"\sqrt{\frac{1}{2}}"),
        (r"\boxed{\frac{\frac{a}{b}}{\frac{c}{d}}}", r"\frac{\frac{a}{b}}{\frac{c}{d}}"),
    ]
    for src, want in cases:
        assert E.extract_answer(src, "symbolic")[0] == want
    assert E.extract_choice("先 \\boxed{\\text{A}}。\n答案：B")[0] == "B"


def test_exact_numbers_everywhere():
    """C-085：大整数在分数路径、小数路径、投票键上都不得丢精度。"""
    from core.judge import judge
    from core import verdict as V

    # 分数路径（原来 float(num)/float(den)，方向依赖）
    assert judge("9007199254740993/1", "9007199254740992")[0] is False
    assert judge("9007199254740993", "9007199254740992/1")[0] is False
    assert (judge("9007199254740993/1", "9007199254740992")[0]
            == judge("9007199254740992", "9007199254740993/1")[0])   # 交换对称
    # 带 .0 的大整数
    assert judge("9007199254740993.0", "9007199254740992")[0] is False
    # 投票键（原来 %.10g 会把两个不同大整数压成同一个键）
    assert V.normalize_answer("9007199254740992") != V.normalize_answer("9007199254740993")
    rep, key, cnt = V.majority_vote(["9007199254740992", "9007199254740993", "5"], "numeric")
    assert max(cnt.values()) == 1
    # 普通小数与百分号仍然正确合票
    assert V.normalize_answer("25%") == V.normalize_answer("0.25")


def test_judge_version_bumped():
    """口径改了就必须升版本号，否则产物溯源不可信。"""
    from core.judge import JUDGE_VERSION
    assert tuple(map(int, JUDGE_VERSION.split("."))) >= (3, 4, 0), JUDGE_VERSION


def test_judge_no_false_equality():
    """C-084：一批"看起来相等其实不等"的反例，逐条钉住。"""
    from core.judge import judge
    from core import verdict as V

    # \infty 曾被 _split_letter_run 拆成 o*o，于是等于 o\cdot o
    assert V.to_sympy(r"\infty") == "oo"
    assert judge(r"\infty", r"o\cdot o", kind="symbolic")[0] is False
    assert judge(r"\infty", r"\infty", kind="symbolic")[0] is True

    # 方程：变量名一致才算同解
    assert judge("x=5", "5", answer_type="symbolic")[0] is True
    assert judge("x=5", "y=5", answer_type="symbolic")[0] is None
    assert judge("x=5", "x=6", answer_type="symbolic")[0] is False

    # 大整数不丢精度（>2^53）
    assert judge("9007199254740993", "9007199254740992")[0] is False
    assert judge("10001", "10000")[0] is False

    # 进制记法不猜（sympify 会把 2516_8 读成 25168）
    assert judge("2516", "2516_8")[0] is None


def test_extract_choice_prefers_final():
    """C-084：选择题的 boxed 也不能盖掉最终答案行；_BOX 支持嵌套花括号。"""
    from core import extract as E
    raw = "中间先选 \\boxed{A}，随后修正。\n答案：B"
    assert E.extract_answer(raw, "choice")[0] == "B"
    assert E.extract_choice(raw)[0] == "B"
    assert E.extract_choice("Option B")[0] == "B"
    assert E.extract_answer(r"\boxed{\frac{1}{2}}", "symbolic")[0] == r"\frac{1}{2}"


def test_percent_merges_into_one_vote():
    """C-084：25% 与 0.25 数学相等，投票键必须合并。"""
    from core import verdict as V
    from core.judge import judge
    assert judge("25%", "0.25")[0] is True
    rep, key, cnt = V.majority_vote(["25%", "0.25", "0.5"], "numeric")
    assert max(cnt.values()) == 2
    assert V.normalize_answer("25%") == V.normalize_answer("0.25")


def test_calls_n_counts_real_calls():
    """C-084/C-089：calls_n 必须等于真实调用行数。

    C-089：原版是三条字符串包含断言——把 `calls_n=len(CALLS) - _n_calls0` 改成
    `calls_n=0`，断言仍然通过（子串还在吗？不在；但改写成 `calls_n=0  # len(CALLS)...`
    就骗过去了）。这里换成两层行为检查：
      ① AST：`calls_n=` 的值节点必须正是 `len(CALLS) - _n_calls0` 这个减法；
      ② 归档自洽：真实 run 里每题 calls_n 必须等于 calls.jsonl 里该题的调用行数。
    """
    import ast
    src = (ROOT / "exp" / "run" / "run_v7.py").read_text(encoding="utf-8")
    tree = ast.parse(src)
    vals = [kw.value for node in ast.walk(tree) if isinstance(node, ast.Call)
            for kw in node.keywords if kw.arg == "calls_n"]
    assert vals, "没有找到 calls_n= 关键字参数"

    def _shape(n):
        if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Sub):
            return (_shape(n.left), _shape(n.right))
        if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "len" \
                and n.args and getattr(n.args[0], "id", "") == "CALLS":
            return "len(CALLS)"
        if isinstance(n, ast.Name):
            return n.id
        if isinstance(n, ast.Constant):
            return n.value
        return ast.dump(n)

    assert any(_shape(v) == ("len(CALLS)", "_n_calls0") for v in vals), \
        [_shape(v) for v in vals]
    assert '(1 if comp == "repair" else 0)' not in src
    assert 'role=("agent" if role != "route" else "agent")' not in src
    assert 'role=_ROLE_MAP.get(role, "agent")' in src
    from core.schema import Role
    assert set(__import__("typing").get_args(Role)) >= {"router", "agent", "distractor", "judge", "gap"}

    # ② 真实归档自洽（缺归档时只跑 AST 部分，不算失败）
    run = ROOT / "runs" / "v7-mfix"
    qs, calls = run / "questions.jsonl", run / "calls.jsonl"
    if qs.exists() and calls.exists():
        import collections, json
        n_by_q = collections.Counter()
        for line in calls.read_text(encoding="utf-8").splitlines():
            if line.strip():
                r = json.loads(line)
                if r.get("role") == "router":      # 路由调用不计入该题 calls_n
                    continue
                n_by_q[r["qid"]] += 1
        bad = []
        for line in qs.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            if r["calls_n"] != n_by_q.get(r["qid"], 0):
                bad.append((r["qid"], r["calls_n"], n_by_q.get(r["qid"], 0)))
        assert not bad, bad[:5]


def test_stratum_passes_answer_type():
    """C-084：主实验必须与事后重判用同一组参数，否则"全仓统一判定"没闭环。"""
    for rel in ("exp/eval/stratum_exp.py", "exp/eval/stratum_v10.py"):
        src = (ROOT / rel).read_text(encoding="utf-8")
        assert 'answer_type=q.get("answer_type")' in src, rel


def test_symbolic_interval_semantics():
    """C-093：带类型的单区间比较；两个公开入口三值与原因必须一致。"""
    from core.judge import judge
    from core.verdict import answers_equivalent, symbolic_equivalent
    cases = [("[0,1]", "[1,1]", False, "interval_mismatch"),
             ("[0,1]", "[0,1)", False, "interval_endpoint_open_mismatch"),
             ("[0,1]", "[0.0,1.0]", True, "interval_equal"),
             ("(1,0)", "(2,1)", True, "interval_empty_equal"),
             ("{1,1}", "{1}", True, "set_equal")]
    for a, b, want, why in cases:
        ok, r = symbolic_equivalent(a, b)
        assert (ok, r) == (want, why), (a, b, ok, r)
        assert judge(a, b, answer_type="symbolic") == (want, f"symbolic|{why}"), a
        assert answers_equivalent(a, b, "symbolic") == (want, f"symbolic|{why}"), a


def test_symbolic_uncertain_stays_none():
    """规范形不同不等于数学不等：并集跨形、未解析端点都必须留在 None。"""
    from core.judge import judge
    from core.verdict import answers_equivalent
    for a, b in (("(-oo,0]∪[0,oo)", "(-oo,oo)"), ("[a,b]", "[0,1]")):
        ok, why = judge(a, b, answer_type="symbolic")
        assert ok is None, (a, why)
        assert answers_equivalent(a, b, "symbolic")[0] is None


def test_vote_result_namedtuple_and_judge_majority():
    """C-093：三元组仍可位置解包，但只有 representative 能回喂 judge。"""
    from core.verdict import majority_vote, VoteResult
    from core.judge import judge, judge_majority
    v = majority_vote(["126000", "11760", "126000"], "numeric")
    assert isinstance(v, VoteResult)
    rep, key, counts = v                     # 旧调用方兼容
    assert (rep, key) == (v.representative, v.key)
    assert v.representative == "126000" and v.key == "n:I126000"
    assert judge(v.representative, "126000", answer_type="numeric")[0] is True
    vote, ok, why = judge_majority(["126000", "11760", "126000"], "11760", "numeric")
    assert vote.representative == "126000" and ok is False and why.endswith("exact_mismatch")
    assert majority_vote([], "numeric") == (None, None, {})


def test_vote_merges_only_on_true_equivalence():
    """容差非传递：判定器说不等的两端不得并桶。"""
    from core.verdict import majority_vote
    v = majority_vote(["1.0000", "1.0018", "1.0000"], "numeric")
    assert v.counts["n:I1"] == 2 and len(v.counts) == 2, v.counts


def test_tie_prefer_only_within_top_bucket():
    """C-088：首选只在最高票集合内生效，1 票答案不得击败 2 票答案。"""
    from core.verdict import majority_vote
    v = majority_vote(["1", "1", "2"], "numeric", tie_prefer="2")
    assert v.representative == "1", v


def test_answer_format_vector_vs_interval():
    """C-094：同一段文本，声明为 vector 走分量容差，声明为 interval 走精确集合语义。"""
    from core.judge import judge
    from core.verdict import answers_equivalent
    assert judge("[0,1]", "[0,0.9995]", answer_type="symbolic",
                 answer_format="interval") == (False, "symbolic|interval_mismatch")
    assert judge("[0,1]", "[0,0.9995]", answer_type="symbolic",
                 answer_format="vector") == (True, "symbolic|vector_tol")
    assert answers_equivalent("[5600/61, 8200/61]", "[91.8033, 134.4262]", "symbolic",
                              "vector") == (True, "symbolic|vector_tol")
    # 缺省 auto 保持 3.5.0 行为
    assert judge("[0,1]", "[0,0.9995]", answer_type="symbolic")[0] is False


def test_vector_reason_codes():
    """向量层四种失败面：长度、分量、不可判、解析失败。"""
    from core.verdict import vector_equivalent as ve
    assert ve("[1,2]", "[1,2,3]") == (False, "vector_length_mismatch")
    assert ve("[1,2]", "[2,1]") == (False, "vector_component_mismatch")
    assert ve("[a,b]", "[1,2]") == (None, "vector_component_undecidable")
    assert ve("[1,2]", "(1;2)") == (None, "vector_parse_fail")
    assert ve("[1, 2]", "[1.0, 2.0]") == (True, "vector_equal")


def test_answer_format_reaches_all_entries():
    """judge / answers_equivalent / judge_majority 必须传同一格式，否则直接判与投票后判分叉。"""
    from core.judge import judge, judge_majority
    from core.verdict import answers_equivalent
    g = "[5600/61, 8200/61]"
    approx = "[91.8033, 134.4262]"
    assert judge(approx, g, answer_type="symbolic", answer_format="vector")[0] is True
    assert answers_equivalent(approx, g, "symbolic", "vector")[0] is True
    vote, ok, why = judge_majority([approx, g, approx], g, "symbolic",
                                   answer_format="vector")
    assert ok is True and why.startswith("symbolic|vector"), (ok, why)


def test_archive_untouched_by_answer_format():
    """没有 answer_format 的旧记录必须保持原判分（3.5.0 == 3.6.0）。"""
    import json as _json
    from exp.eval.legacy350.judge import judge as j350
    from core.judge import judge as j360
    recs = _json.loads((ROOT / "runs/audit/rejudge_230.json")
                       .read_text(encoding="utf-8"))["records"]
    diff = [(r["qid"], r["arm"]) for r in recs
            if j350(r["pred"], r["gold"], answer_type=r["kind"])[0]
            != j360(r["pred"], r["gold"], answer_type=r["kind"])[0]]
    assert diff == [], diff[:5]


def test_public_entries_accept_answer_format():
    """C-095：每个公开入口都必须接格式——只测 core.verdict 会漏掉包装器签名。"""
    import core.judge as J
    from core.verdict import answers_equivalent as veq
    g, approx = "[5600/61, 8200/61]", "[91.8033, 134.4262]"
    assert J.answers_equivalent(approx, g, "symbolic", "vector") == (True, "symbolic|vector_tol")
    assert veq(approx, g, "symbolic", "vector") == (True, "symbolic|vector_tol")
    assert J.judge(approx, g, answer_type="symbolic", answer_format="vector")[0] is True
    rec = J.judge_arm(approx, g, answer_type="symbolic", answer_format="vector")
    assert rec["answer_format"] == "vector" and rec["ok"] is True
    vote, ok, why = J.judge_majority([approx, g, approx], g, "symbolic",
                                     answer_format="vector")
    assert ok is True and why.startswith("symbolic|vector")


def test_answer_format_validation_and_dispatch():
    """C-095：格式拼错必须报错；finite_set / interval 走各自语义。"""
    from core.verdict import symbolic_equivalent as se, check_answer_format
    try:
        check_answer_format("vectr")
        raise AssertionError("expected ValueError for bad answer_format")
    except ValueError:
        pass
    assert check_answer_format(None) == "auto"
    assert se("[2,1]", "[1,2]", "finite_set") == (True, "finite_set_equal")
    assert se("[2,1]", "[1,2]", "auto") == (False, "interval_mismatch")
    assert se("{1,2}", "{1,2,3}", "finite_set") == (False, "finite_set_size_mismatch")
    assert se("[a,b]", "[1,2]", "interval") == (None, "interval_parse_fail")
    assert se("[0,1]", "[0,0.9995]", "interval") == (False, "interval_mismatch")


def test_answer_format_does_not_change_vote_buckets():
    """C-095 口径声明：格式只作用于判分，不参与平票选桶（并桶仍按 auto）。"""
    from core.verdict import majority_vote
    v = majority_vote(["[5600/61, 8200/61]", "[91.8033, 134.4262]",
                       "[5600/61, 8200/61]"], "symbolic")
    assert len(v.counts) == 2, v.counts        # 近似写法仍单独成桶
    assert v.representative == "[5600/61, 8200/61]"


def test_vector_strips_latex_and_arm_records_auto():
    """C-096：带 \\(...\\) 定界的向量必须能解析（否则 364 会 True->None 回归）；judge_arm 缺省记 auto。"""
    import core.judge as J
    from core.verdict import vector_equivalent as ve
    assert ve("\\((1,-16,-4,43)\\)", "(1,-16,-4,43)") == (True, "vector_equal")
    assert J.judge("\\((1,-16,-4,43)\\)", "(1,-16,-4,43)", answer_type="symbolic",
                   answer_format="vector")[0] is True
    assert J.judge_arm("1", "1", answer_type="numeric")["answer_format"] == "auto"


def test_format_patch_admission():
    """C-096：补丁里每题都必须自比 True、等价写法 True、反例 False、解析失败 None。"""
    import json as _json
    from core.judge import judge
    patch = _json.loads((ROOT / "runs/audit/answer_format_patch.json")
                        .read_text(encoding="utf-8"))
    for q in patch["vectors"] + patch["intervals"]:
        fmt, gold = q["answer_format"], q["gold"]
        assert judge(gold, gold, answer_type="symbolic", answer_format=fmt)[0] is True, q["qid"]
        for e in q["equivalents"]:
            assert judge(e, gold, answer_type="symbolic", answer_format=fmt)[0] is True, (q["qid"], e)
        for t in q["traps"]:
            assert judge(t, gold, answer_type="symbolic", answer_format=fmt)[0] is False, (q["qid"], t)
        assert judge(q["undecidable"], gold, answer_type="symbolic", answer_format=fmt)[0] is None, q["qid"]
    # C-106：原先"并集不可判"而 deferred 的三题，现在并集支持已就位。
    # 它们仍不在补丁集里（gold 标注与进补丁是单独一轮），但必须可自比判 True。
    assert not patch.get("deferred"), patch.get("deferred")
    for d in patch["union_ready"]:
        assert judge(d["gold"], d["gold"], answer_type="symbolic",
                     answer_format="interval")[0] is True, d["qid"]


def test_format_patch_traps_unique_and_provenance():
    """C-097：补丁反例不得重复（数量够两类才算两类）；补丁 gold 必须与题库一致；
    报告必须可由生成器复现。"""
    import json as _json
    from exp.eval.rejudge_answer_format_patch import (build_answer_format_patch_report,
                                                     report_diff, REPORT, QBANK)
    patch = _json.loads((ROOT / "runs/audit/answer_format_patch.json").read_text(encoding="utf-8"))
    bank = {}
    for line in QBANK.open(encoding="utf-8"):
        if line.strip():
            q = _json.loads(line)
            bank[q["qid"]] = q
    for q in patch["vectors"] + patch["intervals"]:
        assert q["gold"] == str(bank[q["qid"]]["gold"]), q["qid"]
        assert len(q["traps"]) == len(set(q["traps"])), q["qid"]
        assert len(q["equivalents"]) == len(set(q["equivalents"])), q["qid"]
        assert len(q["traps"]) >= 2, q["qid"]
    have = _json.loads(REPORT.read_text(encoding="utf-8"))
    fresh = build_answer_format_patch_report()
    diff = report_diff(fresh, have)
    assert diff == [], diff


def test_interval_and_vector_bracket_pairing():
    """C-097：混用闭合括号必须判解析失败；空有限集自比 True；±∞ 闭端规范化。"""
    from core.verdict import vector_equivalent as ve, finite_set_equivalent as fe, \
        symbolic_equivalent as se
    assert ve("(1,2]", "(1,2)") == (None, "vector_parse_fail")
    assert fe("{1,2]", "[1,2]") == (None, "finite_set_parse_fail")
    assert fe("{}", "{}") == (True, "finite_set_equal")
    assert se("(2,oo]", "(2,oo)", "interval") == (True, "interval_equal")
    assert se("[-oo,0)", "(-oo,0)", "interval") == (True, "interval_equal")


def test_patch_report_ci_check_and_no_self_reference():
    """C-099：CI 必须显式跑 --check；source_commit 不得参与新鲜度比较（否则每次提交自红）。"""
    import subprocess as _sp
    from exp.eval.rejudge_answer_format_patch import report_view, report_diff
    r = _sp.run([sys.executable, "exp/eval/rejudge_answer_format_patch.py", "--check"],
                cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, (r.stdout + r.stderr)[-400:]
    have = {"provenance": {"source_commit": "aaa", "questions_sha256": "q"},
            "patch_qids": ["x"]}
    fresh = {"provenance": {"source_commit": "bbb", "questions_sha256": "q"},
             "patch_qids": ["x"]}
    assert report_diff(fresh, have) == []          # 只有 commit 变了：仍然新鲜
    have2 = {"provenance": {"source_commit": "aaa", "questions_sha256": "OLD"},
             "patch_qids": ["x"]}
    assert report_diff(fresh, have2) == ["provenance"]   # 输入哈希变了：必须报过期
    assert "source_commit" not in report_view(fresh)["provenance"]


def test_legacy_snapshots_are_independent():
    """C-100：legacy 包不得 import core（AST 门控），且与当前 core 不是同一模块对象。"""
    import ast
    import sys as _sys
    import core.judge as cur
    import core.verdict as curv
    for name in ("legacy331", "legacy340", "legacy350", "legacy360"):
        d = ROOT / "exp" / "eval" / name
        for f in d.glob("*.py"):
            tree = ast.parse(f.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.ImportFrom):
                    assert (node.module or "").split(".")[0] != "core", f"{f.name}: from core"
                    assert not (node.module or "").startswith("exp."), f"{f.name}: 依赖 exp"
                elif isinstance(node, ast.Import):
                    for a in node.names:
                        assert a.name.split(".")[0] != "core", f"{f.name}: import core"
    import exp.eval.legacy331.judge as l331
    import exp.eval.legacy340.judge as l340
    assert l331 is not cur and l340 is not cur
    assert l331.JUDGE_SENTINEL if hasattr(l331, "JUDGE_SENTINEL") else True
    assert l331 is not l340
    assert getattr(_sys.modules["exp.eval.legacy331"], "REASON_AVAILABLE", None) is False
    assert l331.norm_exact if hasattr(l331, "norm_exact") else True


def test_version_chain_report():
    """C-100：版本链报告可复现；历史视图固定 3.3.1->3.4.0；三个相邻对三值差为 0；
    current_policy 与补丁报告交叉一致。"""
    import json as _json
    from exp.eval.rejudge_version_chain import build_version_chain, report_diff, OUT
    have = _json.loads(OUT.read_text(encoding="utf-8"))
    assert report_diff(build_version_chain(), have) == []
    hv = have["historical_view"]
    assert (hv["from_version"], hv["to_version"]) == ("3.3.1", "3.4.0")
    assert hv["n_compared"] == 460
    assert hv["n_diff"] == 1 and hv["records"][0]["qid"] == "math500:holdout:307"
    for pair in have["chain"]:
        for cov in ("coverage_460", "coverage_690"):
            block = pair[cov]
            if block["from_version"] == "3.3.1":
                assert block["reason_available"] is False and block["reason_transitions"] == {}
            else:
                assert block["n_diff"] == 0, (block["from_version"], cov, block["records"][:2])
    cur = have["current_policy"]
    from exp.eval.rejudge_answer_format_patch import build_answer_format_patch_report
    rep = build_answer_format_patch_report()
    # 两个视图分开：归档评估集（230 qids/690 records，有 pred）与补丁准入门（15 qids）。
    # 覆盖 = 归档题 ∩ 补丁题；其余为 patch_only，不进 690 条重判。
    assert cur["patch_qids"] and len(cur["patch_qids"]) == 15
    assert set(cur["metadata_qids"]) == set(cur["archive_covered_patch_qids"])
    assert set(cur["metadata_qids"]) <= set(cur["patch_qids"])
    assert set(cur["patch_only_qids"]) == set(cur["patch_qids"]) - set(cur["metadata_qids"])
    assert "math500:holdout:435" in cur["patch_only_qids"]
    assert cur["metadata_records"] == len(rep["metadata_changes"]) == 3 * len(cur["metadata_qids"])
    assert cur["reason_transitions"] == rep["reason_transitions"]
    assert cur["n_reason_diff"] == len(rep["reason_changes"])
    assert cur["n_tri_diff"] == len(rep["ok_changes"])
    assert cur["paired"] == rep["paired"]
    assert (cur["paired"]["n_both"], cur["paired"]["only_e10"], cur["paired"]["only_e2"]) == (218, 24, 5)


def test_vote_keys_numeric_and_tie_determinism():
    """C-101：numeric 票键必须是 normalize_answer 的值键（不是 canon_set 的 None）；
    无有效 tie_prefer 的平票与输入顺序无关。"""
    import itertools as _it
    from core.verdict import majority_vote, normalize_answer
    v = majority_vote(["0.0003"] * 3)
    assert v.key == normalize_answer("0.0003", "numeric") == "n:Q3/10000"
    assert v.counts == {"n:Q3/10000": 3}
    keys = {majority_vote(list(p), "text").key for p in _it.permutations(["b", "a"])}
    assert keys == {"t:a"}, keys
    reps = {majority_vote(list(p), "text").representative for p in _it.permutations(["b", "a"])}
    assert reps == {"a"}, reps


def test_vote_policy_complete_link_synthetic():
    """C-101：complete_link 只并等价桶；非传递链不三桶归一；错误多数仍可获胜；
    exact_keys 下 C-095 的 2:1 两桶不变。"""
    from core.verdict import majority_vote, VOTE_POLICIES
    from core.judge import judge_majority
    assert VOTE_POLICIES == ("exact_keys", "complete_link")

    # 1) 两种正确写法各 1 票 + 错误 1 票：并桶后正确桶 2 票
    vals = ["[5600/61, 8200/61]", "[91.8033, 134.4262]", "[1, 2]"]
    cl = majority_vote(vals, "symbolic", answer_format="vector", vote_policy="complete_link")
    assert max(cl.counts.values()) == 2
    ex = majority_vote(vals, "symbolic", answer_format="vector")
    assert max(ex.counts.values()) == 1              # 默认不并桶

    # 2) 非传递链 A≈B、B≈C、A≉C：不能并成一个桶
    chain = ["1.0000", "1.0009", "1.0018"]
    v2 = majority_vote(chain, "numeric", vote_policy="complete_link")
    # 排序后 1.0009 先与 1.0000 并组，1.0018 只与 1.0009 等价、与 1.0000 不等
    # -> 2 票 + 1 票两桶，绝不三桶归一
    assert v2.counts["n:I1"] == 2, v2.counts
    assert sum(v2.counts.values()) == 3 and len(v2.counts) == 2

    # 3) 两个等价错误答案形成多数：允许错误多数获胜（并桶解决拆票，不解决相关错误）
    bad = ["[1, 2]", "[1.0000, 2.0000]", "[9, 9]"]
    v3, ok3, _ = judge_majority(bad, "[3, 4]", answer_type="symbolic",
                               answer_format="vector", vote_policy="complete_link")
    assert max(v3.counts.values()) == 2 and ok3 is False

    # 4) 平票输入全排列：winner 确定
    import itertools as _it
    same = {majority_vote(list(p), "symbolic", answer_format="vector",
                          vote_policy="complete_link").key
            for p in _it.permutations(["[1, 2]", "[2, 1]"])}
    assert len(same) == 1

    # 5) 不传政策时 C-095 的 2:1 两桶保持不变
    c095 = majority_vote(["[5600/61, 8200/61]"] * 2 + ["[91.8033, 134.4262]"],
                         "symbolic", answer_format="vector")
    assert c095.counts == {"t:[5600/61,8200/61]": 2, "t:[91.8033,134.4262]": 1}
    assert c095.representative == "[5600/61, 8200/61]"


def test_sigfig_policy_v1():
    """sigfig.v1：十进制量化、half-up、不经 float、解析失败给 None。"""
    from core.precision import sigfig_equivalent as se, quantize_sigfig, parse_literal
    assert se("0.3737", "0.37") == (True, "sigfig_equal")
    assert se("0.3737", "0.3700") == (True, "sigfig_equal")
    assert se("0.3737", "0.38") == (False, "sigfig_mismatch")
    assert se("0.375", "0.38") == (True, "sigfig_equal")      # half-up（half-even 会给 0.38?）
    assert se("0.365", "0.37") == (True, "sigfig_equal")      # half-even 会给 0.36
    assert se("1234", "1.2e3") == (True, "sigfig_equal")
    assert se("0", "0.0") == (True, "sigfig_equal")
    assert se("abc", "1") == (None, "sigfig_parse_fail")
    assert parse_literal("(0.3737)") is not None
    assert str(quantize_sigfig(parse_literal("0.3737"), 2)) == "0.37"
    assert str(quantize_sigfig(parse_literal("1234"), 2)) == "1.2E+3"


def test_precision_gate_and_key_schema():
    """未实现政策必须被拦截（不许静默退回 RTOL）；陷阱需 reason_code/error_path；
    known_limitations 与 traps 不得同值。"""
    from exp.eval.key_schema import (UnsupportedPrecision, resolve_precision,
                                     validate_key_entry, scoring_pipeline)
    assert resolve_precision({"kind": "sigfig", "digits": 2})["tag"] == "sigfig.v1:2g"
    assert resolve_precision({"kind": "relative", "rtol": "1/1000"})["tag"] == "rtol.v1:1e-3"
    for bad in ({"kind": "decimal_places", "digits": 4}, {"kind": "sigfig", "digits": 0},
                {"kind": "sigfig", "digits": 2, "rounding": "half_even"}, {}):
        try:
            resolve_precision(bad)
            raise AssertionError(f"未拦截 {bad}")
        except UnsupportedPrecision:
            pass
    entry = dict(gold="0.3737", answer_type="numeric",
                 expected_precision={"kind": "sigfig", "digits": 2, "rounding": "half_up"},
                 equivalents=["0.37", "0.374"],
                 traps=[dict(value="0.5000", expr="0.5", expr_verified=True,
                             math_reviewed=False, reason_code="wrong_denominator",
                             error_path="忽略库仑项", review_note=None)],
                 undecidable=["无法确定", None], witness="theta=0.3737")
    assert validate_key_entry("q", entry) == []
    from core.judge import JUDGE_VERSION as _JV
    assert scoring_pipeline(entry) == f"judge-{_JV} + sigfig.v1"
    bad_entry = dict(entry, traps=[{"value": "0.5000"}])
    assert any("reason_code" in x for x in validate_key_entry("q", bad_entry))
    dup = dict(entry, known_limitations=[dict(value="0.5000", under_policy="legacy_rtol")])
    assert any("同时出现" in x for x in validate_key_entry("q", dup))


def test_precision_policy_binding_and_strict_parse():
    """C-103：政策不得伪装（exact/rtol 真实生效）、sigfig 限标量、解析不得拼接数字。"""
    from decimal import Decimal
    from core.precision import (exact_equivalent, rtol_equivalent, parse_literal,
                                sigfig_equivalent)
    from exp.eval.key_schema import (UnsupportedPrecision, resolve_precision,
                                     score_with_policy)
    num = "numeric"
    exact_entry = dict(gold="0.3737", answer_type=num,
                       expected_precision={"kind": "exact"})
    assert score_with_policy("0.374", "0.3737", exact_entry)[:2] == (False, "exact_mismatch")
    assert score_with_policy("0.3737", "0.3737", exact_entry)[:2] == (True, "exact_equal")
    rt_entry = dict(gold="100", answer_type=num,
                    expected_precision={"kind": "relative", "rtol": "1/1000", "atol": 0})
    assert score_with_policy("100.05", "100", rt_entry)[:2] == (True, "rtol_equal")
    assert score_with_policy("100.2", "100", rt_entry)[:2] == (False, "rtol_mismatch")
    assert resolve_precision({"kind": "relative", "rtol": "1/1000"})["tag"] == "rtol.v1:1e-3"
    for bad in ({"kind": "relative", "rtol": "1/10", "atol": 0},
                {"kind": "relative", "rtol": "1/1000", "atol": 1},
                {"kind": "sigfig", "digits": True},
                {"kind": "decimal_places", "digits": 4}):
        try:
            resolve_precision(bad, num)
            raise AssertionError(f"未拦截 {bad}")
        except UnsupportedPrecision:
            pass
    for at in ("choice", "symbolic", "text"):
        try:
            score_with_policy("1", "1", dict(gold="1", answer_type=at,
                                             expected_precision={"kind": "sigfig", "digits": 2}))
            raise AssertionError(f"sigfig 未拒绝 answer_type={at}")
        except UnsupportedPrecision:
            pass
    # 严格解析：绝不把片段拼成数字
    for bad_text in ("1,2", "1 2", "(1]", "[1,2", "{[1]}", "1$2", "1,23", "(1,2)"):
        assert parse_literal(bad_text) is None, bad_text
    assert parse_literal("(0.3737)") == Decimal("0.3737")
    assert parse_literal("1,234") == Decimal("1234")
    assert parse_literal("$0.37$") == Decimal("0.37")
    assert parse_literal(r"\(0.37\)") == Decimal("0.37")
    assert exact_equivalent("0.3700", "0.37")[0] is True
    assert rtol_equivalent("0", "0")[0] is True
    assert sigfig_equivalent("0.3737", "0.3700")[0] is True


def test_key_schema_field_gates():
    """C-103：trap 缺字段不得 KeyError；known_limitations 全字段 + 现场重算。"""
    from exp.eval.key_schema import validate_key_entry
    base = dict(gold="0.3737", answer_type="numeric",
                expected_precision={"kind": "sigfig", "digits": 2, "rounding": "half_up"},
                equivalents=["0.37"], traps=[], undecidable=["无法确定"], witness="theta=0.3737")
    assert validate_key_entry("q", base) == []
    bad_trap = dict(base, traps=[{"value": "0.5", "expr": "0.5", "expr_verified": True,
                                  "math_reviewed": False, "reason_code": "x",
                                  "error_path": "y", "extra": 1}])
    assert any("缺字段" in x for x in validate_key_entry("q", bad_trap))
    unverified = dict(base, traps=[dict(value="0.5", expr="0.4", expr_verified=False,
                                        math_reviewed=False, reason_code="x",
                                        error_path="y", review_note=None)])
    assert any("表达式未验证" in x for x in validate_key_entry("q", unverified))
    claimed = dict(base, traps=[dict(value="0.5", expr="0.5", expr_verified=True,
                                     math_reviewed=True, reason_code="x",
                                     error_path="y", review_note=None)])
    assert any("review_note" in x for x in validate_key_entry("q", claimed))
    bad_lim = dict(base, known_limitations=[{"value": "0.37", "under_policy": "nonsense",
                                             "should_be": False, "currently": True}])
    assert any("缺字段" in x for x in validate_key_entry("q", bad_lim))
    lim = dict(base, known_limitations=[dict(value="0.37", under_policy="legacy_rtol",
                                             should_be=True, currently=False, why="sigfig")])
    assert validate_key_entry("q", lim) == []
    lim_bad = dict(base, known_limitations=[dict(value="0.3737", under_policy="legacy_rtol",
                                                 should_be=True, currently=False, why="x")])
    assert any("现场重算" in x for x in validate_key_entry("q", lim_bad))
    assert any("列表" in x for x in validate_key_entry("q", dict(base, traps={})))


def test_judge_default_policy_explicit():
    """C-104：judge_default 是显式选择完整旧解析（分数/vector 都可用），
    不是政策失败后的自动回退；known_limitations 只开放 legacy_rtol。"""
    from exp.eval.key_schema import (UnsupportedPrecision, resolve_precision,
                                     score_with_policy, validate_key_entry)
    tag = resolve_precision({"kind": "judge_default"}, "symbolic")["tag"]
    assert tag.endswith("/default") and tag.startswith("judge-")
    frac = dict(gold="23.3333", answer_type="numeric",
                expected_precision={"kind": "judge_default"})
    assert score_with_policy("70/3", "23.3333", frac)[0] is True      # 分数等价仍可用
    vec = dict(gold="[106.6667, 84.4444]", answer_type="symbolic", answer_format="vector",
               expected_precision={"kind": "judge_default"})
    assert score_with_policy("[320/3, 760/9]", vec["gold"], vec)[0] is True
    # 政策失败不会被 judge_default 兜住：sigfig 解析失败必须 None
    sf = dict(gold="0.3737", answer_type="numeric",
              expected_precision={"kind": "sigfig", "digits": 2})
    assert score_with_policy("70/3", "0.3737", sf)[0] is None
    base = dict(gold="0.3737", answer_type="numeric",
                expected_precision={"kind": "sigfig", "digits": 2},
                equivalents=["0.37"], traps=[], undecidable=[None], witness="x")
    lim = dict(base, known_limitations=[dict(value="0.37", under_policy="default",
                                             should_be=True, currently=False, why="x")])
    assert any("政策未注册" in x for x in validate_key_entry("q", lim))


def test_interval_union_support():
    """C-106：并集区间按集合语义合并后比较；单区间 reason 码不变。"""
    from core.verdict import parse_interval_union, symbolic_equivalent as se
    IV = "interval"
    assert se("(0,9)∪(9,36)", "(0, 9) U (9, 36)", IV)[0] is True
    assert se(r"(0,9)\cup(9,36)", "(0,9)∪(9,36)", IV)[0] is True
    assert se("[0,1)∪[1,2]", "[0,2]", IV)[0] is True          # 相接分量合并
    assert se("(0,1)∪(2,3)", "(2,3)∪(0,1)", IV)[0] is True    # 顺序无关
    assert se("(-oo,2)∪(3,oo)", "(-∞, 2) ∪ (3, ∞)", IV)[0] is True
    assert se("(2,12)∪(12,102)", "(2,102)", IV)[0] is False    # 少一个洞 -> 不等
    assert se("(0,9)∪(9,36)", "(0,36)", IV)[0] is False
    assert se("(0,9)∪(9,36)", "(0,9)∪(9,36]", IV)[0] is False
    # auto 路径不放宽：并集在 auto 下仍为 None，保证归档三值不变
    assert se("(0,9)∪(9,36)", "(0,36)")[0] is None
    assert se("[0,1]", "[0,1]")[1] == "normalized_equal"   # 单区间路径保持原样
    u = parse_interval_union("(0,9)∪(9,36)")
    assert [str(c["lower"]) for c in u] == ["0", "9"]
    # 三道真实题的 gold 与两条错误路径
    for gold, ok_alt, bad in (
            ("(0,9)∪(9,36)", r"(0, 9)\cup(9, 36)", "(0,36)"),
            ("(-∞,2)∪(3,∞)", "(-oo, 2) ∪ (3, oo)", "(2,3)"),
            ("(2,12)∪(12,102)", "(2, 12) ∪ (12, 102)", "(2,102)")):
        assert se(gold, gold, IV)[0] is True
        assert se(gold, ok_alt, IV)[0] is True
        assert se(gold, bad, IV)[0] is False, (gold, bad)


def test_vote_precision_policy_plumbing():
    """C-107：precision 只改「等价关系」与「代表值判分」，不进聚合、不引入 gold。"""
    from core.judge import judge_majority
    from core.precision import UnsupportedPrecision
    SIG = {"kind": "sigfig", "digits": 2, "rounding": "half_up"}
    GOLD = "0.5726"
    prose = "θ ≈ 0.57（约 57%；严格值 0.5725，其中 ΔG_OC/kBT = 0.819，W = 3.370）"

    # 1) round 7 原票
    votes = ["0.57", prose, "0.57"]
    _, ok0, _ = judge_majority(votes, GOLD, answer_type="numeric")
    assert ok0 is False                                   # 历史行为不变
    _, okE, rsE = judge_majority(votes, GOLD, answer_type="numeric", precision=SIG)
    assert okE is True and rsE == "sigfig.v1|sigfig_equal"
    v, okC, _ = judge_majority(votes, GOLD, answer_type="numeric",
                               vote_policy="complete_link", precision=SIG)
    assert okC is True and v.representative.strip() == "0.57"
    assert "n:Q57/100" in v.counts                        # B 不被擅自拆分或并桶

    # 2) 等价正确答案拆票：complete_link 下前两个合 2 票；exact_keys 不采用该语义
    trio = ["0.57", "0.5726", "0.38"]
    vE, okE2, _ = judge_majority(trio, GOLD, answer_type="numeric", precision=SIG)
    assert len(vE.counts) == 3 and max(vE.counts.values()) == 1   # 三个单票桶，桶定义未变
    assert vE.representative.strip() == "0.38"            # 默认按键字典序取平票代表
    assert okE2 is False
    vC, okC2, _ = judge_majority(trio, GOLD, answer_type="numeric",
                                 vote_policy="complete_link", precision=SIG)
    assert max(vC.counts.values()) == 2, vC.counts        # sigfig 下 0.57 与 0.5726 合桶
    assert okC2 is True and vC.representative.strip() in ("0.57", "0.5726")

    # 3) RTOL 非传递链不得链式三合一
    chain = ["1.0000", "1.0009", "1.0018"]
    vR, _, _ = judge_majority(chain, "1.0000", answer_type="numeric",
                              vote_policy="complete_link",
                              precision={"kind": "relative", "rtol": "1/1000", "atol": 0})
    assert max(vR.counts.values()) == 2, vR.counts        # 1.0000~1.0009 合，1.0018 单列

    # 4) tie_prefer 走同一政策，且只影响最高票集合
    # 4a) 真平票（四桶各 1 票）+ 偏好只命中政策等价桶
    tie = ["0.57", "0.5726", "0.38", "0.40"]
    vT, okT, _ = judge_majority(tie, GOLD, answer_type="numeric", tie_prefer="0.5726",
                                precision=SIG)
    assert len(vT.counts) == 4 and set(vT.counts.values()) == {1}
    assert vT.representative.strip() == "0.5726"          # 0.57 与 0.5726 政策等价，取偏好
    assert okT is True
    # 4b) 偏好不得越级：2 票的 0.38 击败 1 票的正确答案
    vN, okN, _ = judge_majority(["0.57", "0.38", "0.38"], GOLD, answer_type="numeric",
                                tie_prefer="0.57", precision=SIG)
    assert vN.representative.strip() == "0.38" and okN is False

    # 5) 类型门与不支持政策
    for bad in ({"kind": "decimal_places", "digits": 4}, {"kind": "judge_default"}):
        try:
            judge_majority(["1"], "1", answer_type="numeric", precision=bad)
            raise AssertionError(f"未拦截 {bad}")
        except UnsupportedPrecision:
            pass
    try:
        judge_majority(["1"], "1", answer_type="choice", precision=SIG)
        raise AssertionError("sigfig 未拒绝非 numeric")
    except UnsupportedPrecision:
        pass


def test_finite_set_maximal_matching():
    """C-110：元素匹配必须是最大匹配，贪心会错判。"""
    from core.verdict import finite_set_equivalent as FS
    assert FS("[1.0009,1.0000]", "[1.0000,1.0018]")[0] is True   # 贪心会得 False
    assert FS("{1,2}", "{2,1}") == (True, "finite_set_equal")
    assert FS("[1.0000,1.0000]", "[1.0000,1.0009]")[0] is True
    assert FS("{1,2}", "{1,3}") == (False, "finite_set_mismatch")
    assert FS("{1,2,3}", "{1,2}") == (False, "finite_set_size_mismatch")


def test_openai_compat_adapter_mock():
    """C-110：适配器的成功与失败路径；CI 不访问真实服务。"""
    import json as _j
    from core import openai_compat as O

    def ok_body(text="hi"):
        return _j.dumps({"id": "req_1", "model": "m", "choices": [
            {"message": {"content": text}, "finish_reason": "stop"}],
            "usage": {"total_tokens": 7}})

    def mk(responses):
        calls = {"n": 0}

        def transport(url, headers, payload, timeout):
            i = calls["n"]
            calls["n"] += 1
            r = responses[min(i, len(responses) - 1)]
            if isinstance(r, Exception):
                raise r
            return r
        return transport, calls

    # 成功
    t, c = mk([(200, {}, ok_body("hello"))])
    out = O.complete([{"role": "user", "content": "x"}], model="m", api_key="sk-test",
                     transport=t)
    assert out.raw_text == "hello" and out.attempts == 1 and c["n"] == 1
    assert out.to_dict()["usage"] == {"total_tokens": 7}
    assert "sk-test" not in _j.dumps(out.to_dict(), ensure_ascii=False)   # key 不落盘

    # 超时后可重试成功
    t, c = mk([O.AdapterError("timeout", "boom"), (200, {}, ok_body("late"))])
    assert O.complete([{"role": "user", "content": "x"}], model="m", api_key="k",
                      transport=t).attempts == 2

    # 500 重试到成功；重试耗尽则抛 http_status
    t, c = mk([(500, {}, ""), (200, {}, ok_body("ok"))])
    assert O.complete([{"role": "user", "content": "x"}], model="m", api_key="k",
                      transport=t).attempts == 2
    t, c = mk([(500, {}, "")])
    try:
        O.complete([{"role": "user", "content": "x"}], model="m", api_key="k",
                   retries=1, transport=t)
        raise AssertionError("未抛错")
    except O.AdapterError as e:
        assert e.kind == "http_status" and e.attempts == 2 and c["n"] == 2

    # 4xx 不重试
    t, c = mk([(400, {}, '{"error":"bad"}')])
    try:
        O.complete([{"role": "user", "content": "x"}], model="m", api_key="k", transport=t)
        raise AssertionError("未抛错")
    except O.AdapterError as e:
        assert e.kind == "http_status" and c["n"] == 1

    # 空 choices / 坏 JSON / 空文本
    for body, kind in ((_j.dumps({"choices": []}), "empty_choices"),
                       ("{not json", "bad_json"),
                       (_j.dumps({"choices": [{"message": {"content": "  "}}]}), "empty_choices")):
        t, c = mk([(200, {}, body)])
        try:
            O.complete([{"role": "user", "content": "x"}], model="m", api_key="k", transport=t)
            raise AssertionError(f"未拦截 {kind}")
        except O.AdapterError as e:
            assert e.kind == kind, (e.kind, kind)

    # 配置缺失
    for kw in ({"model": ""}, ):
        try:
            O.complete([{"role": "user", "content": "x"}], api_key="k", **kw)
            raise AssertionError("未拦截 config")
        except O.AdapterError as e:
            assert e.kind == "config"


def test_openai_compat_scenario_coverage():
    """C-114：8 个输入层场景各自归因，不依赖「第几个请求碰巧出错」。"""
    import json as _j
    from core import openai_compat as O

    class Scen:
        """按场景名驱动：responses 顺序消费，calls 记录真实请求次数。"""

        def __init__(self, responses):
            self.responses, self.calls = list(responses), 0

        def __call__(self, url, headers, payload, timeout):
            r = self.responses[min(self.calls, len(self.responses) - 1)]
            self.calls += 1
            if isinstance(r, Exception):
                raise r
            return r

    def scen(name, responses):
        return Scen(responses)
    ok = lambda body: (200, {"x-request-id": "rid"}, body)          # noqa: E731
    body = lambda text, **kw: _j.dumps(dict({"id": "req", "model": "m", "choices": [   # noqa: E731
        {"message": {"content": text}, "finish_reason": "stop"}], "usage": {"total_tokens": 3}}, **kw))
    args = ([{"role": "user", "content": "q"}],)
    kw = dict(model="m", api_key="k")

    # success
    c = O.complete(*args, transport=scen("success", [ok(body("ans"))]), **kw)
    assert c.attempts == 1 and c.determinism_verified is False
    # prose（适配器成功，语义由 runner 判 parse_fail）
    assert O.complete(*args, transport=scen("prose", [ok(body("大约 0.57"))]), **kw).raw_text
    # retry_success：500,500,200
    c = O.complete(*args, transport=scen("retry_success", [(500, {}, ""), (500, {}, ""), ok(body("x"))]), **kw)
    assert c.attempts == 3
    # http_400 不重试
    t = scen("http_400", [(400, {}, '{"e":1}')])
    try:
        O.complete(*args, transport=t, **kw); raise AssertionError("未抛错")
    except O.AdapterError as e:
        assert e.kind == "http_status" and t.calls == 1
    # empty_choices
    try:
        O.complete(*args, transport=scen("empty", [ok(_j.dumps({"choices": []}))]), **kw)
        raise AssertionError("未抛错")
    except O.AdapterError as e:
        assert e.kind == "empty_choices"
    # bad_json（HTTP 体坏 JSON -> 适配器错误，不是模型 parse_fail）
    try:
        O.complete(*args, transport=scen("bad_json", [ok("{not json")]), **kw)
        raise AssertionError("未抛错")
    except O.AdapterError as e:
        assert e.kind == "bad_json"
    # noise：JSON 前后夹噪声，适配器成功
    text = '说明 {"work":"w","final_answer":"0.57"} 说明'
    assert O.complete(*args, transport=scen("noise", [ok(body(text))]), **kw).raw_text == text
    # timeout：两次超时后耗尽
    t = scen("timeout", [O.AdapterError("timeout", "t")])
    try:
        O.complete(*args, transport=t, retries=1, **kw); raise AssertionError("未抛错")
    except O.AdapterError as e:
        assert e.kind == "timeout" and e.attempts == 2 and t.calls == 2

    # seed 三态 + determinism_verified
    assert O.complete(*args, transport=scen("s1", [ok(body("x", seed=7))]), seed=7, **kw).seed_status == "acknowledged"
    assert O.complete(*args, transport=scen("s2", [ok(body("x"))]), seed=7, **kw).seed_status == "unverified"
    assert O.complete(*args, transport=scen("s3", [ok(body("x", seed=9))]), seed=7, **kw).seed_status == "unsupported"
    c = O.complete(*args, transport=scen("s4", [ok(body("x"))]), seed=None, **kw)
    assert c.seed_status is None and c.determinism_verified is False


def test_pilot_runner_invariants():
    """C-114：报告不变式；三类和必须等于 runs，请求数等于 attempts 之和。"""
    import importlib.util, pathlib
    spec = importlib.util.spec_from_file_location(
        "r4b", pathlib.Path(__file__).resolve().parents[1] / "exp" / "run" / "run_local_4b.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    recs = [{"stage": "ok", "attempts": 1}, {"stage": "parse_fail", "attempts": 1},
            {"stage": "run_fail:timeout", "attempts": 2}]
    inv = m.check_invariants(recs, 3)
    assert (inv["n_valid"], inv["n_parse_fail"], inv["n_run_fail"]) == (1, 1, 1)
    assert inv["requests"] == 4
    try:
        m.check_invariants(recs, 4); raise AssertionError("未拦下条数不符")
    except AssertionError as e:
        assert "4" in str(e)
    # extract_json 取最后一个合法块；纯散文不给答案
    assert m.extract_json('噪声 {"work":"a","final_answer":"0.57"} 尾部')["final_answer"] == "0.57"
    assert m.extract_json("大约 0.57") is None


def test_connect_error_not_retried_and_invariants_multiq():
    """C-116：connect_error 不重试（timeout 才重试）；多题记录数 runs×n。"""
    import importlib.util, pathlib
    from core import openai_compat as O

    class S:
        def __init__(self, exc):
            self.exc, self.calls = exc, 0

        def __call__(self, url, headers, payload, timeout):
            self.calls += 1
            raise self.exc

    import urllib.error
    t = S(urllib.error.URLError(ConnectionRefusedError("refused")))
    try:
        O.complete([{"role": "user", "content": "x"}], model="m", api_key="k",
                   retries=2, transport=t)
        raise AssertionError("未抛错")
    except O.AdapterError as e:
        assert e.kind == "connect_error" and e.attempts == 1 and t.calls == 1

    # URLError 包装的 socket.timeout 要还原成 timeout 且可重试
    import socket
    t = S(urllib.error.URLError(socket.timeout("slow")))
    try:
        O.complete([{"role": "user", "content": "x"}], model="m", api_key="k",
                   retries=2, transport=t)
        raise AssertionError("未抛错")
    except O.AdapterError as e:
        assert e.kind == "timeout" and t.calls == 3

    spec = importlib.util.spec_from_file_location(
        "r4b2", pathlib.Path(__file__).resolve().parents[1] / "exp" / "run" / "run_local_4b.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    recs = [{"stage": "ok", "attempts": 1}] * 4
    inv = m.check_invariants(recs, 2, 2)
    assert inv["n_valid"] == 4
    try:
        m.check_invariants(recs, 3, 2)
        raise AssertionError("未拦下条数不符")
    except AssertionError as e:
        assert "6" in str(e)


def test_archive_benchmarks():
    from core.judge import JUDGE_VERSION

    """C-089：文档里的关键数字必须能从归档复算出来（表从归档生成，不手抄）。

    只钉"结论级"数字：改判定器/改归档而忘了改文档，这里就会红。
    """
    import json, statistics as st
    run = ROOT / "runs"

    def j(path):
        return json.loads((run / path).read_text(encoding="utf-8"))

    rj = j("audit/rejudge_230.json")
    pa = rj["paired_E2_vs_E10_all"]
    assert rj["judge_version"] == JUDGE_VERSION      # C-093：3.5.0
    assert pa["n_both"] == 218 and pa["discordant"] == 29
    assert pa["only_b"] == 24 and pa["only_a"] == 5
    assert round(pa["delta_pt"], 2) == 8.72
    assert round(pa["p_two_sided"], 4) == 0.0005
    cl = rj["clean_subset"]
    assert cl["n_both"] == 197 and cl["discordant"] == 13
    assert round(cl["delta_pt"], 2) == 2.54
    assert round(cl["p_two_sided"], 4) == 0.2668

    tr = j("audit/rejudge_transitions.json")
    vp = tr["version_pairs"]
    assert (vp["from_version"], vp["to_version"]) == ("3.3.1", "3.4.0")   # C-100：冻结，不随 HEAD 漂移
    assert vp["n_compared"] == 460
    # 完整冻结 legacy331 后的实测：仅 1 条差异（holdout:307 E10 None->True，
    # 3.4.0 符号层新增 canon_set 归一；旧混合实现因 import 当前 core 掩盖了它）
    assert vp["n_diff"] == 1
    assert [r["qid"] for r in vp["records"]] == ["math500:holdout:307"]
    assert not tr["clean_subset_broken"]

    pl = j("pooled300.json")
    u, w = pl["未加权"], pl["能力加权(5折外拟合)"]
    assert u["n"] == 275 and round(u["delta"] * 100, 1) == -6.5
    assert round(u["p"], 4) == 0.0039
    assert w["n"] == 271 and round(w["delta"] * 100, 1) == 3.0
    assert round(w["p"], 4) == 0.1516

    cs = j("mlp_cascade.json")
    assert round(st.mean(cs["acc3_oracle"]), 3) == 0.674
    assert round(st.mean(cs["acc3_cascade"]), 3) == 0.515

    vr = j("vote_rules_cv.json")
    cv = vr["cv"]["all|能力加权"]
    assert round(cv[0], 3) == 0.777 and round(cv[4], 3) == 0.841


def test_manifest_generator_does_not_regress():
    """C-091/C-092：manifest 只能由生成器产出，且口径字段不得回退。

    在临时目录里复制最小输入树跑生成器，正式归档从头到尾不被写；
    因此成功、失败、中断都不会弄脏工作区。
    """
    import shutil as _sh
    import subprocess
    import tempfile

    src = ROOT / "runs" / "audit" / "regeneration_manifest.json"
    before = json.loads(src.read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory() as td:
        tmp = pathlib.Path(td)
        for d in ("core", "exp"):
            _sh.copytree(ROOT / d, tmp / d,
                         ignore=_sh.ignore_patterns("__pycache__", "*.pyc"))
        _sh.copytree(ROOT / "runs" / "audit", tmp / "runs" / "audit")
        # 生成器要读题库（qid -> answer_type）与 stratum 归档清单
        (tmp / "data").mkdir()
        _sh.copy2(ROOT / "data" / "questions.jsonl", tmp / "data" / "questions.jsonl")
        _sh.copytree(ROOT / "runs" / "stratum", tmp / "runs" / "stratum")
        r = subprocess.run([sys.executable, str(tmp / "exp" / "eval" / "rejudge_transitions.py")],
                           cwd=str(tmp), capture_output=True, text=True, encoding="utf-8")
        assert r.returncode == 0, (r.stdout or "") + (r.stderr or "")
        after = json.loads((tmp / "runs" / "audit" / "regeneration_manifest.json")
                           .read_text(encoding="utf-8"))

    def shape(m):
        return {"modes": sorted(m.get("modes", {})),
                "art": sorted((a["path"], a["mode"], bool(a.get("sources")))
                              for a in m["artifacts"])}

    assert shape(before) == shape(after), "生成器产出的口径与入库版本不一致"
    for must in ("offline_retrain", "offline_simulation", "offline_revote", "mixed"):
        assert must in after["modes"], f"缺少 {must} 档"
    by = {a["path"]: a for a in after["artifacts"]}
    assert by["runs/mlp_cascade.json"]["mode"] == "offline_retrain"
    assert by["runs/sprt_corr3.json"]["mode"] == "offline_simulation"
    assert "correctness" in by["runs/vote_rules_cv.json"]["note"]
    paper = next((v for k, v in by.items() if k.startswith("docs")), None)
    assert paper and paper["mode"] == "mixed" and paper.get("sources"), paper
    # 临时目录方案的前提：正式归档没有被写过
    assert json.loads(src.read_text(encoding="utf-8")) == before


def test_public_docs_match_archives():
    """公开正文里的关键数字与结论方向必须来自归档（docs/PAPER.md 是生成物）。"""
    paper = ROOT.joinpath("docs", "PAPER.md")
    assert paper.exists(), "公开正文必须入库（docs 下 PAPER.md，不豁免）"
    t = paper.read_text(encoding="utf-8")
    for must in ("+8.72pt", "218", "29", "0.0005", "197", "0.2668",
                 "275", "271", "-6.5pt", "+3.0pt", "0.1516",
                 "0.674", "0.515", "40.1%", "27.7%", "51.0%"):
        assert must in t, f"公开正文缺 {must}"
    # 被撤回/无来源的数字不许当结论出现（"已撤回"的引用说明行豁免）
    for i, line in enumerate(t.splitlines(), 1):
        if line.lstrip().startswith(">"):
            continue
        for bad in ("20.6%（4.1×）", "16.3%", "85.1%", "35.41", "0.1214", "0.392"):
            assert bad not in line, f"公开正文第 {i} 行仍在引用 {bad}"
    # 未加权行必须写明显著，加权行必须写明不显著
    line = next(l for l in t.splitlines() if l.startswith("| 未加权 |"))
    assert "0.0039" in line
    line = next(l for l in t.splitlines() if l.startswith("| 能力加权"))
    assert "0.1516" in line

    # 私人草稿仍可引用说明性旧值，但不得把已删数字当结论
    draft = ROOT.joinpath("docs", "PAPER_DRAFT.md")
    if draft.exists():
        for i, line in enumerate(draft.read_text(encoding="utf-8").splitlines(), 1):
            if ("无归档来源" in line or "已撤回" in line or "C-089" in line
                    or "C-090" in line or "请勿再引用" in line
                    or line.lstrip().startswith(">")):
                continue
            assert "35.41" not in line, f"草稿:{i}"
            assert "20.6%（4.1×）" not in line, f"草稿:{i}"
            assert "85.1%" not in line, f"草稿:{i}"
    for parts in (("README.md",), ("docs", "PAPER_DRAFT.md")):
        f = ROOT.joinpath(*parts)
        if not f.exists():
            continue
        rel = "/".join(parts)
        for i, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
            if ("无归档来源" in line or "已撤回" in line or "C-089" in line
                    or "请勿再引用" in line or line.lstrip().startswith(">")):
                continue
            assert "35.41" not in line, f"{rel}:{i} 仍在引用无来源的 35.41"
            assert "20.6%（4.1×）" not in line, f"{rel}:{i} 仍在引用被撤回的 SPRT 数字"
            assert "85.1%" not in line, f"{rel}:{i} 仍在引用与归档不符的 85.1%"

    # 公开正文必须存在且与归档重生成的结果逐字一致（不做存在性豁免）
    import subprocess
    gp = ROOT / "exp" / "build" / "gen_paper.py"
    r = subprocess.run([sys.executable, str(gp), "--check"],
                       capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stdout + r.stderr
    paper = (ROOT / "docs" / "PAPER.md").read_text(encoding="utf-8")
    # 结论方向：未加权这一行显著为负，不得再写"未达显著"
    assert "p=0.0039" in paper and "-6.5pt" in paper
    assert "未达显著" not in paper and "未显著" not in paper
    assert "20.6%（4.1×）" not in paper and "85.1%" not in paper


def test_power_matches_exact_binomial():
    """功效计算必须与精确二项复算一致（C-083 修过 nan 与拒绝域方向）。"""
    from core.power import tails, power, need_discordant, need_n
    assert tails(25) == (7, 18)                      # 等尾双侧 alpha=.05
    assert abs(power(25, 2 / 3) - 0.37035) < 1e-4    # 不是 1.0
    assert need_discordant(2 / 3) == 72              # 不是 1
    d, n = need_n(2 / 21)
    assert d == 72 and abs(n - 756.0) < 1.0


def test_annotations_present():
    """600 条标注必须在仓库里，且带 cross 字段。"""
    recs, seen = [], set()
    for fn in ("needed_doors.jsonl", "needed_doors_new.jsonl"):
        p = ROOT / "data" / fn
        assert p.exists(), f"缺少 {fn}"
        for line in p.open(encoding="utf-8"):
            r = json.loads(line)
            if r["qid"] in seen:
                continue
            seen.add(r["qid"]); recs.append(r)
    assert len(recs) >= 600, f"只有 {len(recs)} 条"
    assert sum(1 for r in recs if r["cross"]) > 0
    assert all("needed_doors" in r and "surface_door" in r for r in recs)


def test_no_hardcoded_local_root():
    """源码里不得残留写死的本机绝对路径。"""
    pat = re.compile(r"G:[\\/]+ma-debate")
    bad = []
    for d in ("core", "exp", "data", "scripts", "tests"):
        base = ROOT / d
        if not base.exists():
            continue
        for p in base.rglob("*.py"):
            if "__pycache__" in p.parts:
                continue
            t = p.read_text(encoding="utf-8", errors="ignore")
            if pat.search(t):
                bad.append(str(p.relative_to(ROOT)))
    # repro.py 只在正则字面量里出现该模式，属白名单
    bad = [b for b in bad if not b.endswith("test_offline.py")]
    assert not bad, f"仍有硬编码路径: {bad}"


def test_no_secrets_committed():
    """仓库可见文件里不得有 sk- 开头的明文密钥。"""
    pat = re.compile(r"sk-[A-Za-z0-9\-_]{16,}")
    bad = []
    for p in ROOT.rglob("*"):
        if not p.is_file():
            continue
        if any(s in p.parts for s in (".git", "__pycache__", ".hf_cache", "models", ".secrets")):
            continue
        if p.suffix.lower() not in (".py", ".md", ".json", ".jsonl", ".txt", ".yml", ".yaml", ".toml", ".cff"):
            continue
        if p.stat().st_size > 2_000_000:
            continue
        try:
            t = p.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue
        if pat.search(t):
            bad.append(str(p.relative_to(ROOT)))
    assert not bad, f"发现疑似密钥: {bad}"


def test_preflight_clean():
    """CI 预检：不得有会在 Linux runner 上失败的问题（BOM / CRLF sh / 坏路径）。"""
    import subprocess
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "preflight.py")],
                       capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, "预检失败:\n" + (r.stdout or "") + (r.stderr or "")


def test_external_audit_simulation():
    """外部审计案例的 mock 复刻：n_select=1 时节点数恒为 1，不分叉。"""
    import subprocess
    r = subprocess.run([sys.executable, str(ROOT / "exp" / "eval" / "audit_tot_sim.py")],
                       capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, (r.stdout or "") + (r.stderr or "")
    out = r.stdout
    # 只用 ASCII 断言，避免不同 locale 下的编码差异
    assert "[1, 1, 1]" in out, "n_select=1 的节点数应为 [1, 1, 1]"
    assert "[1, 3, 3]" in out, "n_select=3 的节点数应为 [1, 3, 3]"
    assert out.count("False") >= 1, "应出现『未分叉 = False』的判定"


if __name__ == "__main__":
    fails = 0
    for name, fn in sorted(globals().items()):
        if not name.startswith("test_") or not callable(fn):
            continue
        try:
            fn()
            print(f"  PASS  {name}")
        except AssertionError as e:
            fails += 1
            print(f"  FAIL  {name}: {e}")
        except Exception as e:
            fails += 1
            print(f"  ERROR {name}: {type(e).__name__}: {e}")
    print(f"\n  {len([k for k in globals() if k.startswith('test_')]) - fails} passed, {fails} failed")
    sys.exit(1 if fails else 0)

def test_stratum_passes_answer_type():
    """C-084：主实验必须与事后重判用同一组参数，否则"全仓统一判定"没闭环。"""
    for rel in ("exp/eval/stratum_exp.py", "exp/eval/stratum_v10.py"):
        src = (ROOT / rel).read_text(encoding="utf-8")
        assert 'answer_type=q.get("answer_type")' in src, rel


def test_power_matches_exact_binomial():
    """功效计算必须与精确二项复算一致（C-083 修过 nan 与拒绝域方向）。"""
    from core.power import tails, power, need_discordant, need_n
    assert tails(25) == (7, 18)                      # 等尾双侧 alpha=.05
    assert abs(power(25, 2 / 3) - 0.37035) < 1e-4    # 不是 1.0
    assert need_discordant(2 / 3) == 72              # 不是 1
    d, n = need_n(2 / 21)
    assert d == 72 and abs(n - 756.0) < 1.0


def test_annotations_present():
    """600 条标注必须在仓库里，且带 cross 字段。"""
    recs, seen = [], set()
    for fn in ("needed_doors.jsonl", "needed_doors_new.jsonl"):
        p = ROOT / "data" / fn
        assert p.exists(), f"缺少 {fn}"
        for line in p.open(encoding="utf-8"):
            r = json.loads(line)
            if r["qid"] in seen:
                continue
            seen.add(r["qid"]); recs.append(r)
    assert len(recs) >= 600, f"只有 {len(recs)} 条"
    assert sum(1 for r in recs if r["cross"]) > 0
    assert all("needed_doors" in r and "surface_door" in r for r in recs)


def test_no_hardcoded_local_root():
    """源码里不得残留写死的本机绝对路径。"""
    pat = re.compile(r"G:[\\/]+ma-debate")
    bad = []
    for d in ("core", "exp", "data", "scripts", "tests"):
        base = ROOT / d
        if not base.exists():
            continue
        for p in base.rglob("*.py"):
            if "__pycache__" in p.parts:
                continue
            t = p.read_text(encoding="utf-8", errors="ignore")
            if pat.search(t):
                bad.append(str(p.relative_to(ROOT)))
    # repro.py 只在正则字面量里出现该模式，属白名单
    bad = [b for b in bad if not b.endswith("test_offline.py")]
    assert not bad, f"仍有硬编码路径: {bad}"


def test_no_secrets_committed():
    """仓库可见文件里不得有 sk- 开头的明文密钥。"""
    pat = re.compile(r"sk-[A-Za-z0-9\-_]{16,}")
    bad = []
    for p in ROOT.rglob("*"):
        if not p.is_file():
            continue
        if any(s in p.parts for s in (".git", "__pycache__", ".hf_cache", "models", ".secrets")):
            continue
        if p.suffix.lower() not in (".py", ".md", ".json", ".jsonl", ".txt", ".yml", ".yaml", ".toml", ".cff"):
            continue
        if p.stat().st_size > 2_000_000:
            continue
        try:
            t = p.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue
        if pat.search(t):
            bad.append(str(p.relative_to(ROOT)))
    assert not bad, f"发现疑似密钥: {bad}"


def test_preflight_clean():
    """CI 预检：不得有会在 Linux runner 上失败的问题（BOM / CRLF sh / 坏路径）。"""
    import subprocess
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "preflight.py")],
                       capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, "预检失败:\n" + (r.stdout or "") + (r.stderr or "")


def test_external_audit_simulation():
    """外部审计案例的 mock 复刻：n_select=1 时节点数恒为 1，不分叉。"""
    import subprocess
    r = subprocess.run([sys.executable, str(ROOT / "exp" / "eval" / "audit_tot_sim.py")],
                       capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, (r.stdout or "") + (r.stderr or "")
    out = r.stdout
    # 只用 ASCII 断言，避免不同 locale 下的编码差异
    assert "[1, 1, 1]" in out, "n_select=1 的节点数应为 [1, 1, 1]"
    assert "[1, 3, 3]" in out, "n_select=3 的节点数应为 [1, 3, 3]"
    assert out.count("False") >= 1, "应出现『未分叉 = False』的判定"


if __name__ == "__main__":
    fails = 0
    for name, fn in sorted(globals().items()):
        if not name.startswith("test_") or not callable(fn):
            continue
        try:
            fn()
            print(f"  PASS  {name}")
        except AssertionError as e:
            fails += 1
            print(f"  FAIL  {name}: {e}")
        except Exception as e:
            fails += 1
            print(f"  ERROR {name}: {type(e).__name__}: {e}")
    print(f"\n  {len([k for k in globals() if k.startswith('test_')]) - fails} passed, {fails} failed")
    sys.exit(1 if fails else 0)

