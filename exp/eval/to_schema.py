import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
"""把 v2/kimi 的实验产物回溯成冻结 schema 的 jsonl，并做校验。

C-024 里记录的缺口：真实 run 未走 core/schema.py。本脚本把可重建的部分补上，
并**明确列出无法重建的字段**（不伪造）。
"""
import json, pathlib, sys
sys.path.insert(0, _ROOT_S)
from core import schema, verdict

OUT = pathlib.Path(_R(r"runs\v2\schema"))
OUT.mkdir(parents=True, exist_ok=True)
for f in OUT.glob("*.jsonl"):
    f.unlink()

V2E3 = pathlib.Path(_R(r"runs\v2\e3"))
V2E2 = pathlib.Path(_R(r"runs\v2\e2"))
KIMI = pathlib.Path(_R(r"runs\kimi120"))
qmap = {}
for line in open(_R(r"data\questions.jsonl"), encoding="utf-8"):
    r = json.loads(line); qmap[r["qid"]] = r

n_q = n_l = 0
recon = {"calls": 0, "routing": 0, "rounds": 0}

# ---- E3 -> questions.jsonl / labels.jsonl（规范化投票）----
for f in sorted(V2E3.glob("*.json")):
    j = json.loads(f.read_text(encoding="utf-8"))
    qid, gold = j["qid"], j["gold"]
    vals = [d.get("val") for d in (j.get("per_agent") or {}).values() if d.get("val")]
    rep, key, dist = verdict.majority_vote(vals)
    if rep is None:
        continue
    c, reason, tier, strat = verdict.judge_from_text("numeric", "答案：" + str(rep), gold)
    schema.append_jsonl(OUT / "labels.jsonl", schema.LabelRec(
        run_id="v2-reconstructed", qid=qid, pred=str(rep), gold=str(gold),
        tier="t1", correct=c, reason=f"{reason}|{strat}",
        adjudicators=[], stable=None))
    clusters = sorted({("local:qwen3" if a in ("a_cs", "a_stat") else "deepseek:flash")
                       for a in (j.get("per_agent") or {})})
    schema.append_jsonl(OUT / "questions.jsonl", schema.QuestionResult(
        run_id="v2-reconstructed", qid=qid, final_answer=str(rep),
        verdict={"correct": c, "tier": tier, "reason": reason},
        cost_usd_total=0.0,          # 无法重建：见下方 missing 列表
        calls_n=len(vals), rounds_n=1,
        stopped_by="round_cap",
        latency_ms=0,
        agents_used=list((j.get("per_agent") or {}).keys()),
        clusters_used=clusters))
    n_q += 1; n_l += 1

# ---- Kimi 单成员 -> labels.jsonl（作为独立成员记录，qid 加后缀避免与 E3 冲突）----
for f in sorted(KIMI.glob("*.json")):
    j = json.loads(f.read_text(encoding="utf-8"))
    schema.append_jsonl(OUT / "labels.jsonl", schema.LabelRec(
        run_id="kimi-pilot", qid=j["qid"] + "#kimi", pred=str(j.get("val")), gold=str(j["gold"]),
        tier="t1", correct=j.get("correct"), reason="member_single"))

print(f"写入 questions={n_q}  labels={n_q + len(list(KIMI.glob('*.json')))}")

print("\n=== schema 校验 ===")
for kind, fn in [("questions", "questions.jsonl"), ("labels", "labels.jsonl")]:
    r = schema.validate_file(OUT / fn, kind)
    print(f"  {fn:16s} ok={r['ok']} n={r['n']} err={r['errors'][:2]}")

print("\n=== 无法重建的字段（不伪造，如实记录）===")
for f, why in [
    ("calls.jsonl", "v2 只存了每题加权 token 总量，未存逐次调用的 in/out/cache token"),
    ("routing.jsonl", "v2 未落盘路由中间态（selected/M/coverage 未记录）"),
    ("rounds.jsonl", "v2 只跑了 R=1 且未存每轮 positions"),
    ("deps.jsonl", "v2 未产出 depends_on"),
]:
    print(f"  {f:16s} 缺失原因：{why}")
print("\n结论：schema 在真实 run 中**未被使用**，本次仅能回溯 2/7 类。"
      "下一版 runner 必须在跑的同时落 schema。")
