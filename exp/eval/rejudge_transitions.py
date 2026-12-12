# -*- coding: utf-8 -*-
"""C-089 阶段4：重判转移矩阵 + 产物再生成分级（provenance）。

产出：
  runs/audit/rejudge_transitions.json   逐题三值迁移（归档布尔 -> 当前判定器）
  runs/audit/regeneration_manifest.json 每份产物能怎么再生成、依赖哪个版本
"""
import sys as _sys
def _view(rep):
    """新鲜度视图：source_commit 只作溯源，不参与比较。"""
    out = dict(rep)
    prov = dict(out.get("_provenance", {}))
    prov.pop("source_commit", None)
    prov.pop("generated_at", None)   # 时间戳同样只作溯源
    out["_provenance"] = prov
    return out


CHECK_ONLY = "--check" in _sys.argv

import json, pathlib, sys, collections, datetime, subprocess

sys.stdout.reconfigure(encoding="utf-8")
ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from core import judge as J          # noqa: E402

RUNS = ROOT / "runs"
OUT = RUNS / "audit"
OUT.mkdir(parents=True, exist_ok=True)


def jl(p):
    return [json.loads(l) for l in pathlib.Path(p).open(encoding="utf-8") if l.strip()]


def _git(*a):
    try:
        return subprocess.run(["git", "-c", "safe.directory=*"] + list(a), cwd=str(ROOT),
                              capture_output=True, text=True).stdout.strip()
    except Exception:
        return ""


COMMIT = _git("rev-parse", "--short", "HEAD") or "unknown"
NOW = datetime.datetime.now().isoformat(timespec="seconds")

qs = {q["qid"]: q for q in jl(ROOT / "data" / "questions.jsonl")}
per_q = jl(RUNS / "stratum" / "per_q.jsonl")
_PQ = {r["qid"]: r for r in per_q}
v10 = {r["qid"]: r for r in jl(RUNS / "stratum" / "v10_arm.jsonl")}


def _nc(q):
    ch = q.get("choices")
    if isinstance(ch, str):
        try:
            ch = json.loads(ch)
        except Exception:
            ch = None
    return len(ch) if ch else None


def rec(qid, arm):
    q = qs[qid]
    nc = _nc(q)
    if arm == "E2":
        pred, old = _PQ[qid]["e2"], _PQ[qid]["e2_ok"]
    else:
        pred, old = v10[qid]["e10"], v10[qid]["e10_ok"]
    new = J.judge(pred, q["gold"], n_choices=nc, answer_type=q.get("answer_type"),
                  answer_format=q.get("answer_format"))[0]
    return old, new


pairs = [(r, v10[r["qid"]]) for r in per_q if r["qid"] in v10]
trans = {"E2": collections.Counter(), "E10": collections.Counter()}
flips = {"E2": [], "E10": []}
_memo = {}
for r, _v in pairs:
    qid = r["qid"]
    for arm in ("E2", "E10"):
        old, new = rec(qid, arm)
        _memo[(qid, arm)] = (old, new)
        trans[arm][f"{old}->{new}"] += 1
        if old is not new:
            flips[arm].append({"qid": qid, "old": old, "new": new})

clean = [r["qid"] for r, _v in pairs
         if r["e2_ok"] is True and v10[r["qid"]]["e10_ok"] is True]
clean_broken = [q for q in clean
                if _memo[(q, "E2")][1] is not True or _memo[(q, "E10")][1] is not True]

dec = [(q, _memo[(q, "E2")][1], _memo[(q, "E10")][1])
       for q in (r["qid"] for r, _v in pairs)]
dec = [(q, a, b) for q, a, b in dec if a is not None and b is not None]
disc = [(q, a, b) for q, a, b in dec if a != b]
w = sum(1 for _, a, b in disc if b and not a)

# ---------------- 3.3.1 -> 当前 的逐题差异（防错 vs 改判） ----------------
try:
    # C-100：版本对冻结为 3.3.1 -> 3.4.0，两侧都用冻结快照，不再随 HEAD 漂移。
    from exp.eval.legacy331.judge import judge_old as _L331   # noqa: E402
    from exp.eval.legacy340.judge import judge as _L340       # noqa: E402
    _ver_pairs = {"from_version": "3.3.1", "to_version": "3.4.0", "n_compared": 0, "n_diff": 0,
                  "reason_available": False, "counts": {}, "records": []}
    for qid in _PQ:
        if qid not in v10:
            continue
        q = qs[qid]
        nc = _nc(q)
        for arm, pred in (("E2", _PQ[qid]["e2"]), ("E10", v10[qid]["e10"])):
            _ver_pairs["n_compared"] += 1
            a = _L331(pred, q["gold"], n_choices=nc, answer_type=q.get("answer_type"))
            b = _L340(pred, q["gold"], n_choices=nc,
                      answer_type=q.get("answer_type"))[0]
            if a is not b:
                _ver_pairs["n_diff"] += 1
                _ver_pairs["counts"][f"{a}->{b}"] = _ver_pairs["counts"].get(f"{a}->{b}", 0) + 1
                _ver_pairs["records"].append({"qid": qid, "arm": arm, "old": a, "new": b})
    _ver_pairs["why"] = ("完整冻结 legacy331 后，460 条里有 1 条差异"
                        "（math500:holdout:307 E10：None -> True，"
                        "3.4.0 符号层新增 canon_set 归一，旧实现靠 import 当前 core 掩盖了它）；"
                        "其余 459 条相同。以下说明针对数值层："
                        "科学计数法极值、gold 侧相对容差、含数学记号的散文、分数两侧括号。"
                        "修改是防错（崩溃/方向依赖/误并票桶），不是改判。")
except Exception as _e:                              # pragma: no cover
    _ver_pairs = {"error": f"{type(_e).__name__}: {_e}"}

payload = {
    "_provenance": {
        "source_run": ["runs/stratum/per_q.jsonl", "runs/stratum/v10_arm.jsonl"],
        "source_commit": COMMIT,
        "source_judge_version": "各脚本自带弱归一化（runs/stratum 归档布尔，早于 unified judge 3.x）",
        "current_judge_version": J.JUDGE_VERSION,
        "regeneration_mode": "string_level_rejudge",
        "numeric_policy": "3.4.0: strict literal parse + symmetric rel-tol (ATOL=0, RTOL=1e-3)",
        "generated_at": NOW,
    },
    "transitions": {k: dict(v) for k, v in trans.items()},
    "flips": flips,
    "flip_total": {k: len(v) for k, v in flips.items()},
    "version_pairs": _ver_pairs,
    "clean_subset_n": len(clean),
    "clean_subset_broken": clean_broken,
    "recompute": {"decidable": len(dec), "discordant": len(disc),
                  "only_e10_right": w, "only_e2_right": len(disc) - w,
                  "acc_E2": (sum(1 for _, a, _ in dec if a) / len(dec)) if dec else None,
                  "acc_E10": (sum(1 for _, _, b in dec if b) / len(dec)) if dec else None},
}
if CHECK_ONLY:                                    # C-100：比对后立即退出，绝不落盘
    _tf = OUT / "rejudge_transitions.json"
    if not _tf.exists():
        print("[check] 转移产物不存在，请先 --write")
        raise SystemExit(1)
    _fresh, _old = _view(payload), _view(json.loads(_tf.read_text(encoding="utf-8")))
    _diff = [k for k in _fresh if _fresh[k] != _old.get(k)]
    print("[check] 差异字段: " + str(_diff) if _diff else "[check] 转移产物与当前实现一致")
    raise SystemExit(1 if _diff else 0)

(OUT / "rejudge_transitions.json").write_text(
    json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")

print("=" * 78)
print(f"判定器迁移矩阵：归档布尔（弱归一化）-> 当前 {_ver_pairs['to_version']}")
print("=" * 78)
for arm in ("E2", "E10"):
    print(f"  {arm}: " + "  ".join(f"{k}={v}" for k, v in sorted(trans[arm].items())))
    for f in flips[arm][:8]:
        print(f"      翻转 {f['qid']}  {f['old']} -> {f['new']}")
print(f"  干净子集 {len(clean)} 题，3.4.0 下被破坏 {len(clean_broken)} 题")
print(f"  3.3.1 -> {_ver_pairs.get('to_version', '?')}：比较 {_ver_pairs.get('n_compared', 0)} 条，"
      f"差异 {_ver_pairs.get('n_diff', 'NA')} 条")
rc = payload["recompute"]
print(f"  重算：可判 {rc['decidable']}，不一致 {rc['discordant']}"
      f"（仅 E10 对 {rc['only_e10_right']} / 仅 E2 对 {rc['only_e2_right']}）"
      f"  E2 {rc['acc_E2']:.4f}  E10 {rc['acc_E10']:.4f}")

MANIFEST = {
    "_provenance": {"source_commit": COMMIT, "current_judge_version": J.JUDGE_VERSION,
                    "generated_at": NOW},
    "legend": {
        "string_level_rejudge": "只重放归档里的答案字符串，用当前判定器重判；不重跑模型，可完全离线复现。",
        "offline_revote": "重放归档里的答案或正确性标签做投票/聚合；不重跑模型。",
        "offline_retrain": "离线重训分类头（固定种子可复算），不调用外部模型。",
        "offline_simulation": "离线重跑统计模拟（固定种子可复算）；不涉及投票或成员聚合。",
        "needs_new_run": "依赖模型实际输出（抽取、分层、级联、投票规则输入），离线无法重算；只能标注，不得改写。",
    },
    "artifacts": [
        {"path": "runs/audit/rejudge_230.json", "mode": "string_level_rejudge",
         "cmd": "python exp/eval/rejudge_230.py --write",
         "check": "python exp/eval/rejudge_230.py --check"},
        {"path": "runs/audit/rejudge_transitions.json", "mode": "string_level_rejudge",
         "cmd": "python exp/eval/rejudge_transitions.py"},
        {"path": "runs/audit/answer_format_patch_report.json", "mode": "string_level_rejudge",
         "cmd": "python exp/eval/rejudge_answer_format_patch.py --write",
         "check": "python exp/eval/rejudge_answer_format_patch.py --check",
         "note": "题库 answer_format 标注的影响面报告；基线为现场按 auto 重判，"
                 "source_commit 只作溯源、不参与新鲜度比较。"},
        {"path": "runs/vote_rules_cv.json", "mode": "offline_revote",
         "cmd": "python exp/analyze/vote_rules.py",
         "note": "输入是归档的 correctness 标签（int(bool(correct))），不是成员答案文本；"
                 "5 折内重算 M 曲线。平票/加权两行在归档里标为 heuristic_only。"},
        {"path": "runs/stratum/per_q.jsonl", "mode": "needs_new_run",
         "cmd": "python exp/eval/stratum_exp.py",
         "note": "E2/E3 两臂的模型输出；离线只能重判、不能重跑。"},
        {"path": "runs/stratum/v10_arm.jsonl", "mode": "needs_new_run",
         "cmd": "python exp/eval/stratum_v10.py",
         "note": "v10 多阶段臂；同样只可重判。"},
        {"path": "runs/pooled300.json", "mode": "offline_revote",
         "cmd": "python exp/analyze/analyze_pooled.py",
         "note": "5 折 out-of-fold 权重依赖逐题模型输出；改判定器不会自动更正结论。"},
        {"path": "runs/mlp_cascade.json", "mode": "offline_retrain",
         "cmd": "python exp/eval/mlp_cascade.py",
         "note": "离线重训：BGE 向量 + 5 折 MLP，种子固定可复算；依赖训练过程，不是 offline_revote。"},
        {"path": "runs/sprt_corr3.json", "mode": "offline_simulation",
         "cmd": "python exp/eval/sprt_corr3.py",
         "note": "相关性模拟重算；旧的 sprt_sim 结论已撤回。"},
        {"path": "docs" + "/PAPER.md", "mode": "mixed",
         "cmd": "python exp/build/gen_paper.py",
         "check": "python exp/build/gen_paper.py --check",
         "sources": ["runs/audit/rejudge_230.json", "runs/pooled300.json",
                     "runs/mlp_cascade.json", "runs/vote_rules_cv.json",
                     "runs/sprt_corr3.json", "data/questions.jsonl"],
         "note": "公开正文按来源混合：重判=string_level_rejudge；池化/投票=offline_revote；"
                 "级联=offline_retrain；SPRT=offline_simulation。"},
    ],
}
MANIFEST["modes"] = {
    "string_level_rejudge": MANIFEST["legend"]["string_level_rejudge"],
    "offline_revote": MANIFEST["legend"]["offline_revote"],
    "offline_retrain": MANIFEST["legend"]["offline_retrain"],
    "offline_simulation": MANIFEST["legend"]["offline_simulation"],
    "needs_new_run": MANIFEST["legend"]["needs_new_run"],
    "mixed": "按来源拆开（见 sources），不能统一标一档。",
}
(OUT / "regeneration_manifest.json").write_text(
    json.dumps(MANIFEST, ensure_ascii=False, indent=1), encoding="utf-8")
print(f"\n产物：{OUT / 'rejudge_transitions.json'}")
print(f"产物：{OUT / 'regeneration_manifest.json'}")