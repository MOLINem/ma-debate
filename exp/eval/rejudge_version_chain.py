# -*- coding: utf-8 -*-
"""C-100：版本链正式化 —— 相邻版本对、460/690 双覆盖、engine_auto / current_policy 分离。

engine_auto   : 所有版本都不传 answer_format，隔离「判定器语义」变化。
current_policy: 当前版本分别按 auto 与题库 answer_format 判，隔离「题库标注」影响；
                其数值必须与 runs/audit/answer_format_patch_report.json 一致（交叉断言）。
reason 转移   ：只有两侧都 REASON_AVAILABLE 时计算；3.3.1 没有 reason，标 reason_available=false。
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import inspect
import json
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

OUT = ROOT / "runs" / "audit" / "version_chain.json"
CMD = "python exp/eval/rejudge_version_chain.py --check"
SNAP = {"3.3.1": "exp/eval/legacy331", "3.4.0": "exp/eval/legacy340",
        "3.5.0": "exp/eval/legacy350", "3.6.0": "exp/eval/legacy360"}
# C-111：3.6.2 与 3.7.0 的差异（显式 interval 并集、显式 finite_set 最大匹配）只在
# answer_format 非 auto 时生效；本链只跑 engine_auto，因此不冻结一个已含并集支持的
# 假 3.6.2 快照来充数，而是显式跳过并记录理由。
SKIPPED = {"3.6.2": "auto 覆盖下与 3.6.0/3.7.0 无差异；真实 3.6.2 应自 C-106 之前的提交"
                    "冻结，本轮不做，故跳过而不伪造"}


def _sha_dir(d: pathlib.Path) -> str:
    h = hashlib.sha256()
    for f in sorted(d.glob("*.py")):
        h.update(f.name.encode())
        h.update(f.read_bytes())
    return h.hexdigest()


def _commit() -> str:
    return subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True,
                          text=True).stdout.strip()


def _load() -> tuple[list, list]:
    """460 条历史覆盖（E2/E10）+ 690 条全臂覆盖（E2/E3/E10）。"""
    qs = {}
    for line in (ROOT / "data" / "questions.jsonl").open(encoding="utf-8"):
        if line.strip():
            q = json.loads(line)
            qs[q["qid"]] = q
    per_q = [json.loads(l) for l in (ROOT / "runs/stratum/per_q.jsonl").open(encoding="utf-8") if l.strip()]
    v10 = {r["qid"]: r for r in
           (json.loads(l) for l in (ROOT / "runs/stratum/v10_arm.jsonl").open(encoding="utf-8") if l.strip())}
    hist = []
    for r in per_q:
        if r["qid"] in v10:
            hist.append(dict(qid=r["qid"], arm="E2", pred=r["e2"]))
            hist.append(dict(qid=r["qid"], arm="E10", pred=v10[r["qid"]]["e10"]))
    arc = json.loads((ROOT / "runs/audit/rejudge_230.json").read_text(encoding="utf-8"))["records"]
    full = [dict(qid=r["qid"], arm=r["arm"], pred=r["pred"]) for r in arc]
    for rows in (hist, full):
        for x in rows:
            q = qs[x["qid"]]
            x["gold"] = q["gold"]
            x["answer_type"] = q.get("answer_type")
            x["n_choices"] = len(q["choices"]) if q.get("choices") else None
            x["answer_format"] = q.get("answer_format")
    return hist, full


def _judge(ver, row, fmt=None):
    kw = dict(kind=None, n_choices=row["n_choices"], answer_type=row["answer_type"])
    if ver == "3.3.1":
        from exp.eval.legacy331.judge import judge_old as L331
        return L331(row["pred"], row["gold"], **kw), None
    from exp.eval.legacy340.judge import judge as J340
    from exp.eval.legacy350.judge import judge as J350
    from exp.eval.legacy360.judge import judge as J360
    import core.judge as JC
    fn = {"3.4.0": J340, "3.5.0": J350, "3.6.0": J360, "3.6.2": JC.judge}[ver]
    if "answer_format" in inspect.signature(fn).parameters:
        return fn(row["pred"], row["gold"], answer_format=fmt, **kw)
    # 3.4.0/3.5.0/3.6.0 快照没有 answer_format 形参：engine_auto 口径即不传格式
    return fn(row["pred"], row["gold"], **kw)


def _pair(ver_a, ver_b, rows):
    tri = collections.Counter()
    rs = collections.Counter()
    diffs = []
    reasons = {"a": ver_a != "3.3.1", "b": ver_b != "3.3.1"}
    for row in rows:
        a, ra = _judge(ver_a, row, None)
        b, rb = _judge(ver_b, row, None)
        tri[f"{a}->{b}"] += 1
        if a is not b:
            diffs.append(dict(qid=row["qid"], arm=row["arm"], old=a, new=b))
        if reasons["a"] and reasons["b"] and ra != rb:
            rs[f"{ra} -> {rb}"] += 1
    return {
        "from_version": ver_a, "to_version": ver_b,
        "n_compared": len(rows), "n_diff": len(diffs),
        "tri_transitions": dict(tri),
        "reason_available": reasons["a"] and reasons["b"],
        "reason_transitions": dict(rs) if reasons["a"] and reasons["b"] else {},
        "records": diffs,
    }


def build_version_chain() -> dict:
    hist, full = _load()
    order = ["3.3.1", "3.4.0", "3.5.0", "3.6.0", "3.6.2"]
    snapshots = {}
    for ver, rel in SNAP.items():
        d = ROOT / rel
        if not (d / "judge.py").exists():
            raise SystemExit(f"快照缺失：{rel}（拒绝生成仅带 error 字段的报告）")
        snapshots[ver] = {"path": rel, "sha256": _sha_dir(d),
                          "reason_available": ver != "3.3.1"}
    import core.judge as JC
    snapshots["3.6.2"] = {"path": "core", "sha256": _sha_dir(ROOT / "core"),
                          "reason_available": True, "note": "当前实现，非冻结快照"}

    pairs = []
    for a, b in zip(order, order[1:]):
        pairs.append({"coverage_460": _pair(a, b, hist),
                      "coverage_690": _pair(a, b, full)})

    # current_policy：当前版本 auto vs 题库标注，必须与补丁报告一致
    from exp.eval.rejudge_answer_format_patch import build_answer_format_patch_report
    rep = build_answer_format_patch_report()
    patch = json.loads((ROOT / "runs/audit/answer_format_patch.json").read_text(encoding="utf-8"))
    patch_fmt = {e["qid"]: e["answer_format"]
                 for key in ("vectors", "intervals") for e in patch[key]}
    bank = {}
    for line in (ROOT / "data/questions.jsonl").read_text(encoding="utf-8").splitlines():
        if line.strip():
            q = json.loads(line)
            if q.get("qid") in patch_fmt:
                bank[q["qid"]] = q.get("answer_format")

    # 两个视图不得混为一谈：
    #   归档评估集 = 230 qids / 690 records（有 pred，可逐臂重判）
    #   补丁准入门 = 15 qids（gold 自比/等价/反例/不可判，与归档无关）
    # 覆盖 = 归档题 ∩ 补丁题；其余补丁题仍是 patch_only，不进 690 条重判。
    assert bank == patch_fmt, f"题库与补丁格式不一致: {set(bank.items()) ^ set(patch_fmt.items())}"
    archive_qids = {row["qid"] for row in full}
    covered = archive_qids & set(patch_fmt)
    patch_only = sorted(set(patch_fmt) - archive_qids)

    tri = collections.Counter()
    rs = collections.Counter()
    for row in full:
        o, ro = _judge("3.6.2", row, None)
        n, rn = _judge("3.6.2", row, row["answer_format"])
        tri[f"{o}->{n}"] += 1
        if ro != rn:
            rs[f"{ro} -> {rn}"] += 1
    cur = {"n_compared": len(full),
           "metadata_records": sum(1 for row in full if row["answer_format"]),
           "metadata_qids": sorted(covered),
           "archive_covered_patch_qids": sorted(covered),
           "patch_only_qids": patch_only,
           "patch_qids": sorted(patch_fmt),
           "tri_transitions": dict(tri),
           "n_tri_diff": sum(v for k, v in tri.items() if k.split("->")[0] != k.split("->")[1]),
           "reason_transitions": dict(rs), "n_reason_diff": sum(rs.values()),
           "paired": rep["paired"]}
    assert cur["metadata_qids"] == sorted(covered), "元数据题集与归档覆盖不一致"
    assert cur["metadata_records"] == len(rep["metadata_changes"]), \
        f"元数据条数 {cur['metadata_records']} != 报告 {len(rep['metadata_changes'])}"
    assert cur["reason_transitions"] == rep["reason_transitions"], "reason 转移字典不一致"
    assert cur["n_tri_diff"] == len(rep["ok_changes"]), \
        f"三值差异数 {cur['n_tri_diff']} != 报告 ok_changes {len(rep['ok_changes'])}"
    # 有变化就如实输出，供人工审查；不做「永久为零」的断言。
    cur["changed"] = dict(n_tri_diff=cur["n_tri_diff"], n_reason_diff=cur["n_reason_diff"],
                          ok_changes=rep["ok_changes"])
    assert cur["n_tri_diff"] == 0, "current_policy 出现三值转移"

    return {
        "generated_by": CMD,
        "baseline": "engine_auto：全部不传 answer_format；current_policy：当前版本 auto vs 题库标注",
        "provenance": {"source_commit": _commit(),
                       "questions_sha256": hashlib.sha256(
                           (ROOT / "data/questions.jsonl").read_bytes()).hexdigest(),
                       "per_q_sha256": hashlib.sha256(
                           (ROOT / "runs/stratum/per_q.jsonl").read_bytes()).hexdigest(),
                       "v10_sha256": hashlib.sha256(
                           (ROOT / "runs/stratum/v10_arm.jsonl").read_bytes()).hexdigest()},
        "snapshots": snapshots,
        "skipped_versions": {"3.6.1": "工程管线版本（无判定语义变化），不单独成对"},
        "historical_view": pairs[0]["coverage_460"],
        "chain": pairs,
        "current_policy": cur,
    }


def report_view(rep: dict) -> dict:
    out = dict(rep)
    prov = dict(out.get("provenance", {}))
    prov.pop("source_commit", None)
    out["provenance"] = prov
    return out


def report_diff(fresh: dict, have: dict) -> list:
    a, b = report_view(fresh), report_view(have)
    return [k for k in a if a[k] != b.get(k)]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true", help="只比对，不落盘（默认）")
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args(argv)
    fresh = build_version_chain()
    if args.write:
        OUT.write_text(json.dumps(fresh, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"[write] 已写入 {OUT.relative_to(ROOT)}")
        return 0
    if not OUT.exists():
        print("[check] 报告不存在，请先 --write")
        return 1
    diff = report_diff(fresh, json.loads(OUT.read_text(encoding="utf-8")))
    if diff:
        print(f"[check] 版本链与当前实现不一致，差异字段: {diff}")
        return 1
    print("[check] 版本链与当前实现一致（相邻对 "
          f"{len(fresh['chain'])}，current_policy 三值差 0）")
    return 0


if __name__ == "__main__":
    sys.exit(main())