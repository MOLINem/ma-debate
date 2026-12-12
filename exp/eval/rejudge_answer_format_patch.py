# -*- coding: utf-8 -*-
"""C-097：answer_format 补丁的可重生成报告（--check / --write）。

输入只有三样：题库、原始重判归档、补丁文件。不写题库，不改正式归档。
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
REPORT = ROOT / "runs" / "audit" / "answer_format_patch_report.json"
PATCH = ROOT / "runs" / "audit" / "answer_format_patch.json"
ARCFILE = ROOT / "runs" / "audit" / "rejudge_230.json"
QBANK = ROOT / "data" / "questions.jsonl"
CMD = "python exp/eval/rejudge_answer_format_patch.py --check"


def _sha(p: pathlib.Path) -> str:
    from core.hashing import sha256_file
    return sha256_file(p)


def _commit() -> str:
    try:
        return subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True,
                              text=True).stdout.strip()
    except Exception:
        return "unknown"


def build_answer_format_patch_report() -> dict:
    from core.judge import JUDGE_VERSION, judge

    patch = json.loads(PATCH.read_text(encoding="utf-8"))
    fmt = {q["qid"]: q["answer_format"] for q in patch["vectors"] + patch["intervals"]}
    recs = json.loads(ARCFILE.read_text(encoding="utf-8"))["records"]

    ok_t, rs_t = collections.Counter(), collections.Counter()
    meta, ok_changes, rs_changes, unexpected = [], [], [], []
    arms = {a: collections.Counter() for a in ("E2", "E3", "E10")}
    for r in recs:
        f = fmt.get(r["qid"])
        kw = dict(kind=r["kind"], answer_type=r["kind"],
                  n_choices=(4 if r["kind"] == "choice" else None))
        # 基线必须现场按 auto 重算：题库一旦标注，归档记录本身已带格式，
        # 直接比较 record.ok 会退化成自己比自己（转移恒为 0）。
        old_ok, old_rs = judge(r["pred"], r["gold"], answer_format=None, **kw)
        new_ok, new_rs = judge(r["pred"], r["gold"], answer_format=f, **kw)
        if f:
            meta.append(dict(qid=r["qid"], arm=r["arm"], old_format="auto", new_format=f))
        if new_ok != old_ok:
            ok_t[f"{old_ok}->{new_ok}"] += 1
            ok_changes.append(dict(qid=r["qid"], arm=r["arm"], old=old_ok, new=new_ok,
                                   old_reason=old_rs, new_reason=new_rs,
                                   in_patch=bool(f)))
            if not f:
                unexpected.append(dict(qid=r["qid"], arm=r["arm"]))
        if new_rs != old_rs:
            key = f"{old_rs} -> {new_rs}"
            rs_t[key] += 1
            rs_changes.append(dict(qid=r["qid"], arm=r["arm"], old=old_rs,
                                   new=new_rs, in_patch=bool(f)))
        a = arms[r["arm"]]
        a["n"] += 1
        a[{True: "true", False: "false", None: "none"}[new_ok]] += 1

    by = collections.defaultdict(dict)
    for r in recs:
        by[r["qid"]][r["arm"]] = r
    only_e10 = only_e2 = n_paired = n_both = discordant = 0
    for qid, d in by.items():
        if "E2" not in d or "E10" not in d:
            continue
        n_paired += 1
        f = fmt.get(qid)
        o2 = judge(d["E2"]["pred"], d["E2"]["gold"], answer_type=d["E2"]["kind"],
                   answer_format=f)[0]
        o10 = judge(d["E10"]["pred"], d["E10"]["gold"], answer_type=d["E10"]["kind"],
                    answer_format=f)[0]
        if o2 is None or o10 is None:
            continue
        n_both += 1
        if o2 != o10:
            discordant += 1
        only_e10 += (o10 is True and o2 is not True)
        only_e2 += (o2 is True and o10 is not True)

    def acc(a):
        d = a["true"] + a["false"]
        return (a["true"] / d) if d else None

    return {
        "judge_version": JUDGE_VERSION,
        "generated_by": CMD,
        "baseline": "live re-judge with answer_format=None (auto)",
        "provenance": {
            "source_commit": _commit(),
            "questions_sha256": _sha(QBANK),
            "rejudge_230_sha256": _sha(ARCFILE),
            "patch_sha256": _sha(PATCH),
        },
        "patch_qids": sorted(fmt),
        "deferred_qids": sorted(q["qid"] for q in patch.get("deferred", [])),
        "union_ready_qids": sorted(q["qid"] for q in patch.get("union_ready", [])),
        "metadata_changes": meta,
        "ok_transitions": dict(ok_t),
        "ok_changes": ok_changes,
        "reason_transitions": dict(rs_t),
        "reason_changes": rs_changes,
        "arms": {a: dict(arms[a]) for a in arms},
        "arms_acc": {a: acc(arms[a]) for a in arms},
        "unexpected": unexpected,
        "paired": {"n_paired": n_paired, "n_both": n_both, "discordant": discordant,
                   "only_e10": only_e10, "only_e2": only_e2},
    }


def report_view(report: dict) -> dict:
    """新鲜度比较用的视图：剔除 source_commit。

    source_commit 只是「生成时的 HEAD」这一条溯源信息。把它纳入比较会形成自引用：
    报告随提交入库 -> HEAD 变化 -> --check 立刻变红 -> 再改报告再提交 -> 又变红。
    真正决定报告是否过期的是三份输入的内容（题库 / 原始重判 / 补丁）。
    """
    out = dict(report)
    prov = dict(out.get("provenance", {}))
    prov.pop("source_commit", None)
    out["provenance"] = prov
    return out


def report_diff(fresh: dict, have: dict) -> list:
    """CLI 与测试共用同一比较规则，避免两处分叉。"""
    a, b = report_view(fresh), report_view(have)
    return [k for k in a if a[k] != b.get(k)]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true",
                    help="只比对入库报告，不落盘（默认行为）")
    ap.add_argument("--write", action="store_true",
                    help="写入 runs/audit/answer_format_patch_report.json")
    args = ap.parse_args(argv)
    fresh = build_answer_format_patch_report()
    if args.write:
        REPORT.write_text(json.dumps(fresh, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"[write] 已写入 {REPORT.relative_to(ROOT)}；判定器 {fresh['judge_version']}")
        return 0
    if not REPORT.exists():
        print("[check] 报告不存在，请先 --write")
        return 1
    have = json.loads(REPORT.read_text(encoding="utf-8"))
    diff = report_diff(fresh, have)
    if diff:
        print(f"[check] 报告与当前实现不一致，差异字段: {diff}")
        return 1
    print(f"[check] 报告与当前实现一致（判定器 {fresh['judge_version']}，"
          f"补丁 {len(fresh['patch_qids'])} 题，配对 {fresh['paired']['n_both']}）")
    return 0


if __name__ == "__main__":
    sys.exit(main())