# -*- coding: utf-8 -*-
"""230 题配对重判（口径三 v3.4.0）—— 可审计产物。

默认 `--check`（只比对不落盘），本地显式 `--write` 才更新归档。

**定位**：这是「字符串级重判」，不是「重新抽取」。
归档里只存了各臂**被抽取之后**的答案，原始模型输出未入库，
因此本脚本只能回答「已抽取的答案是否等价」，不能回答「模型原本答了什么」。

两个臂的抽取器不同（E2 只留答案行里的首个数字，E10 留整段最多 40 字），
这一点无法通过任何重判修复。脚本会把「疑似被抽取器截断」的题单独列出，
并把它们计入 `suspect_truncation`，供人工盲复时优先看。

用法
    python exp/eval/rejudge_230.py
产物
    runs/audit/rejudge_230.json
"""
import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
import json, math, re, sys, collections, datetime, subprocess

sys.path.insert(0, _ROOT_S)
from core import judge as J
from core import verdict as V

RUNS = _ROOT / "runs"
OUT = RUNS / "audit"
ARTIFACT = OUT / "rejudge_230.json"
# C-089：默认 --check，只比对不落盘；本地显式 --write 才更新归档。
MODE = "write" if "--write" in sys.argv else "check"


def _git(*a):
    try:
        return subprocess.run(["git", "-c", "safe.directory=*"] + list(a), cwd=str(_ROOT),
                              capture_output=True, text=True).stdout.strip()
    except Exception:
        return ""


def _provenance():
    """C-089：每份产物都要能回答"这是哪次运行、哪个判定器、怎么再生成的"。"""
    prev = {}
    if ARTIFACT.exists():
        try:
            prev = json.loads(ARTIFACT.read_text(encoding="utf-8"))
        except Exception:
            prev = {}
    return {
        "source_run": ["runs/stratum/per_q.jsonl", "runs/stratum/v10_arm.jsonl"],
        "source_commit": _git("rev-parse", "--short", "HEAD") or "unknown",
        "source_judge_version": prev.get("judge_version", "unknown"),
        "current_judge_version": J.JUDGE_VERSION,
        "regeneration_mode": "string_level_rejudge",
        "numeric_policy": "3.4.0: strict literal parse + symmetric rel-tol (ATOL=0, RTOL=1e-3)",
        "generated_at": datetime.datetime.now().isoformat(timespec="seconds"),
    }

# C-083：题库自带 answer_type（choice/numeric/symbolic，2947 条全覆盖）。
# 之前靠 gold 字符串猜题型，230 题里有 14 题猜错——2k / p-q / (a+5)(b+2) / x=5
# 被判成 text，36^\circ 被判成 numeric。
AT = {}
_qp = _ROOT / "data" / "questions.jsonl"
if _qp.exists():
    for _l in _qp.open(encoding="utf-8"):
        if _l.strip():
            _r = json.loads(_l)
            AT[_r["qid"]] = _r.get("answer_type")

# C-095：answer_format 也从题库读（缺省 auto）。目前题库尚未标注，映射为空，
# 因此重判行为与 3.6.0 完全一致；补标后重判会自动跟随，无需再改脚本。
AF = {}
if _qp.exists():
    for _l in _qp.open(encoding="utf-8"):
        if _l.strip():
            _r = json.loads(_l)
            if _r.get("answer_format"):
                AF[_r["qid"]] = _r["answer_format"]


def jl(p):
    p = _pl.Path(p)
    if not p.exists():
        return []
    return [json.loads(l) for l in p.open(encoding="utf-8") if l.strip()]


def binom_two_sided(w, l):
    d = w + l
    if d == 0:
        return float("nan")
    k = min(w, l)
    return min(1.0, 2 * sum(math.comb(d, i) for i in range(k + 1)) / 2 ** d)


def binom_one_sided(w, d):
    if d == 0:
        return float("nan")
    return sum(math.comb(d, i) for i in range(w, d + 1)) / 2 ** d


perq = {r["qid"]: r for r in jl(RUNS / "stratum" / "per_q.jsonl")}
v10 = jl(RUNS / "stratum" / "v10_arm.jsonl")
paired = [r for r in v10 if r["qid"] in perq]
if not paired:
    print("缺 runs/stratum/{per_q,v10_arm}.jsonl")
    sys.exit(1)


def truncation_suspect(gold, pred):
    """E2 的答案是否恰好是 gold 表达式的首个数字（抽取器截断的指纹）。"""
    if pred is None or gold is None:
        return False
    g = str(gold)
    if re.fullmatch(r"-?\d+(?:\.\d+)?", g):
        return False
    m = re.search(r"-?\d+(?:\.\d+)?", g)
    return bool(m) and str(pred).strip() == m.group(0)


ARMS = [
    ("E2", lambda r: perq[r["qid"]].get("e2"), lambda r: perq[r["qid"]].get("e2_ok")),
    ("E3", lambda r: perq[r["qid"]].get("e3"), lambda r: perq[r["qid"]].get("e3_ok")),
    ("E10", lambda r: r.get("e10"), lambda r: r.get("e10_ok")),
]

records = []
res = {}
for name, pred_of, archived_of in ARMS:
    t = f = n = 0
    tr = 0
    reasons = collections.Counter()
    for r in paired:
        g = r.get("gold")
        p = pred_of(r)
        at = AT.get(r["qid"])
        if at is None:
            at = "choice" if perq[r["qid"]].get("has_choice") else None
        c, why = J.judge(p, g, n_choices=(4 if at == "choice" else None), answer_type=at,
                         answer_format=AF.get(r["qid"]))
        # C-083：pred_missing / gold_missing 里没有 "|"，旧式 split("|")[1] 会 IndexError。
        reasons[why.partition("|")[2] or why] += 1
        if c is True:
            t += 1
        elif c is False:
            f += 1
        else:
            n += 1
        if truncation_suspect(g, p):
            tr += 1
        records.append({"qid": r["qid"], "cross": bool(r["cross"]), "arm": name,
                        "gold": g, "pred": p, "ok": c, "reason": why,
                        "kind": why.partition("|")[0],
                        "archived_ok": archived_of(r),
                        "suspect_truncation": bool(truncation_suspect(g, p))})
    m = len(paired)
    res[name] = {"n": m, "true": t, "false": f, "none": n,
                 "acc_decidable": (t / (t + f)) if (t + f) else float("nan"),
                 "acc_lower": t / m,
                 "archived_true": sum(1 for r in paired if archived_of(r) is True),
                 "suspect_truncation": tr,
                 "reasons": dict(reasons)}

# ---------------- 配对分析：交集口径 ----------------
by_q = collections.defaultdict(dict)
for rec in records:
    by_q[rec["qid"]][rec["arm"]] = rec
for qid, d in by_q.items():
    d["_cross"] = bool(d["E2"]["cross"])


def pair_stats(a, b, rows):
    both = [r for r in rows if r[a]["ok"] is not None and r[b]["ok"] is not None]
    w = sum(1 for r in both if r[b]["ok"] and not r[a]["ok"])   # 仅 b 对
    l = sum(1 for r in both if r[a]["ok"] and not r[b]["ok"])   # 仅 a 对
    d = w + l
    acc_a = sum(1 for r in both if r[a]["ok"]) / len(both) if both else float("nan")
    acc_b = sum(1 for r in both if r[b]["ok"]) / len(both) if both else float("nan")
    return {"n_both": len(both), "only_b": w, "only_a": l, "discordant": d,
            "acc_a": acc_a, "acc_b": acc_b, "delta_pt": 100 * (acc_b - acc_a),
            "p_two_sided": binom_two_sided(w, l), "p_one_sided": binom_one_sided(w, d)}


rows = list(by_q.values())
paired_stats = pair_stats("E2", "E10", rows)
paired_stats_e3 = pair_stats("E3", "E10", rows)
e3_e2 = pair_stats("E2", "E3", rows)

strata = {}
for lab, want in (("同邻域", False), ("跨领域", True)):
    sub = [r for r in rows if r["_cross"] == want]
    strata[lab] = pair_stats("E2", "E10", sub)

# ---------------- 缺失敏感性：None 的四种极端指派 ----------------
def _val(rec, none_as):
    return none_as if rec["ok"] is None else (1.0 if rec["ok"] else 0.0)


def delta_under(rows, a_none, b_none, a="E2", b="E10"):
    """把每臂的 None 分别指派为 0 或 1，得到 Δ 的四个角。

    C-083：旧实现只收一个 none_as 并同时赋给两臂，后两项名字虽写着
    "E2=False/E10=True"，实际仍传同一个值，等于把前两种算了两遍。
    """
    sa = sum(_val(r[a], a_none) for r in rows) / len(rows)
    sb = sum(_val(r[b], b_none) for r in rows) / len(rows)
    return 100 * (sb - sa)


sens = {
    "none_as_false_both": delta_under(rows, 0.0, 0.0),
    "none_as_true_both": delta_under(rows, 1.0, 1.0),
    "E2_none_false_E10_none_true": delta_under(rows, 0.0, 1.0),
    "E2_none_true_E10_none_false": delta_under(rows, 1.0, 0.0),
}

# ---------------- 不一致对的构成：这是「效应是不是抽取产物」的判据 ----------------
disc_by_kind = collections.Counter()
for r in rows:
    a, b = r["E2"], r["E10"]
    if a["ok"] is None or b["ok"] is None or a["ok"] == b["ok"]:
        continue
    disc_by_kind[f"{a['kind']}|{'E10_only' if b['ok'] else 'E2_only'}"] += 1

# 「干净子集」：gold 非符号题，且两臂答案都不是截断指纹
clean = [r for r in rows
         if r["E2"]["kind"] not in ("symbolic",)
         and not r["E2"]["suspect_truncation"]
         and not r["E10"]["suspect_truncation"]]
clean_stats = pair_stats("E2", "E10", clean) if clean else {}

# 归档口径（作为对照，避免"重判=权威"的误读）
arch = {
    "E2": sum(1 for r in paired if perq[r["qid"]]["e2_ok"] is True) / len(paired),
    "E3": sum(1 for r in paired if perq[r["qid"]]["e3_ok"] is True) / len(paired),
    "E10": sum(1 for r in paired if r["e10_ok"] is True) / len(paired),
}

payload = {
    "judge_version": J.JUDGE_VERSION,
    "n_paired": len(paired),
    "caveat": (
        "字符串级重判：只比较归档中已抽取的答案，不重跑抽取。"
        "E2 的抽取器只保留答案行里首个数字（见 exp/eval/stratum_exp.py 的 letter()），"
        "E10 保留整段最多 40 字；两个抽取器不同，本产物无法消除该不对称。"
        "suspect_truncation 标出 E2 侧疑似被截断的题，人工盲复应优先看这些。"
    ),
    "arms": res,
    "archived_booleans": arch,
    "paired_E2_vs_E10_all": paired_stats,
    "paired_E2_vs_E10_strata": strata,
    "paired_E3_vs_E10_all": paired_stats_e3,
    "paired_E3_vs_E2_all": e3_e2,
    "missingness_sensitivity_pt": sens,
    "discordant_by_kind": dict(disc_by_kind),
    "clean_subset": clean_stats,
    "records": records,
}
payload["_provenance"] = _provenance()
if MODE == "write":
    OUT.mkdir(parents=True, exist_ok=True)
    ARTIFACT.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    _wrote = f"已写入 {ARTIFACT}"
else:
    _wrote = None
    if not ARTIFACT.exists():
        print(f"[check] 缺归档 {ARTIFACT}；先用 --write 生成")
        sys.exit(2)
    _old = json.loads(ARTIFACT.read_text(encoding="utf-8"))
    _skip = {"_provenance", "generated_at"}

    def _view(d):
        return {k: v for k, v in d.items() if k not in _skip}

    if _view(_old) != _view(payload):
        _keys = [k for k in set(_view(_old)) | set(_view(payload))
                 if _view(_old).get(k) != _view(payload).get(k)]
        print(f"[check] 归档与当前代码不一致，差异字段: {sorted(_keys)}")
        print("[check] 本地用 --write 更新后提交；CI 只验证不落盘。")
        sys.exit(1)
    print(f"[check] 归档与当前判定器 {J.JUDGE_VERSION} 一致")

# ---------------- 打印 ----------------
print("=" * 86)
print(f"230 题配对重判（判定器 {J.JUDGE_VERSION}）")
print("=" * 86)
print(f"{'臂':<5}{'对':>5}{'错':>5}{'不可判':>8}{'可判准确率':>12}{'全量下界':>11}"
      f"{'归档布尔':>10}{'疑似截断':>10}")
for name in ("E2", "E3", "E10"):
    a = res[name]
    print(f"{name:<5}{a['true']:>5}{a['false']:>5}{a['none']:>8}"
          f"{a['acc_decidable']:>12.4f}{a['acc_lower']:>11.4f}"
          f"{arch[name]:>10.4f}{a['suspect_truncation']:>10}")

print("\n配对（E2 vs E10，只用两臂都可判的题）：")
print(f"  可判 {paired_stats['n_both']} 题，不一致 {paired_stats['discordant']} 对"
      f"（仅 E10 对 {paired_stats['only_b']} / 仅 E2 对 {paired_stats['only_a']}）")
print(f"  E2 {paired_stats['acc_a']:.4f}  E10 {paired_stats['acc_b']:.4f}"
      f"  Δ = {paired_stats['delta_pt']:+.2f}pt（分母 = 可判题数）")
print(f"  双侧精确 p = {paired_stats['p_two_sided']:.4f}；单侧 p = {paired_stats['p_one_sided']:.4f}")

print("\n缺失敏感性（Δ 的四个极端指派，pt）：")
for k, v in sens.items():
    print(f"  {k:<38}{v:+.2f}")

print("\n不一致对的构成（<gold题型>|<谁对>）：")
for k, v in sorted(disc_by_kind.items(), key=lambda x: -x[1]):
    print(f"  {k:<26}{v:>4}")

if clean_stats:
    print(f"\n干净子集（gold 非符号 且 两臂答案都不是截断指纹）：可判 {clean_stats['n_both']}"
          f"  不一致 {clean_stats['discordant']}（{clean_stats['only_b']}:{clean_stats['only_a']}）"
          f"  Δ={clean_stats['delta_pt']:+.2f}pt  双侧 p={clean_stats['p_two_sided']:.4f}")

print("\n分层（同口径）：")
for lab, st in strata.items():
    print(f"  {lab:<5} 可判 {st['n_both']:>3}  不一致 {st['discordant']:>2}"
          f"（{st['only_b']}:{st['only_a']}）  Δ={st['delta_pt']:+.2f}pt"
          f"  双侧 p={st['p_two_sided']:.4f}")

print("\n" + "-" * 86)
print("  这不是主结论。它只证明「归档字符串在更严的判定器下如何重判」，")
print("  不证明模型原本答了什么。要形成主结论需要：共同抽取器 + 原始输出归档 +")
print("  共同三值判定器 + 同口径 token/成本记录，然后重跑。")
print(f"  产物：{ARTIFACT}" + (f"（{_wrote}）" if _wrote else "（--check 未落盘）"))
print("=" * 86)