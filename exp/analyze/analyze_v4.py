import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
"""v4 分析：n≈250 的等成本对照 + 能力加权重算 + 功效诊断。"""
import sys, json, pathlib, collections
from math import comb
sys.path.insert(0, _ROOT_S)
import numpy as np
from core import verdict

RUN = pathlib.Path(_R(r"runs\v4-250"))
qmap = {}
for line in open(_R(r"data\questions.jsonl"), encoding="utf-8"):
    q = json.loads(line); qmap[q["qid"]] = q

labels = [json.loads(l) for l in (RUN / "labels.jsonl").open(encoding="utf-8")]
e2 = {x["qid"].replace("#e2", ""): x for x in labels if x["qid"].endswith("#e2")}
e3 = {x["qid"]: x for x in labels if not x["qid"].endswith("#e2")}
rout = {json.loads(l)["qid"]: json.loads(l) for l in (RUN / "routing.jsonl").open(encoding="utf-8")}
rounds = {json.loads(l)["qid"]: json.loads(l) for l in (RUN / "rounds.jsonl").open(encoding="utf-8")}
calls = ([json.loads(l) for l in (RUN / "calls.jsonl").open(encoding="utf-8")]
         if (RUN / "calls.jsonl").exists() else [])

def acc(d):
    v = [x["correct"] for x in d.values() if x["correct"] is not None]
    return (sum(1 for x in v if x) / len(v) if v else float("nan")), len(v), len(d)

a2, j2, n2 = acc(e2); a3, j3, n3 = acc(e3)
print(f"题量 {len(qmap and e3)}   E2 记录 {len(e2)}  E3 记录 {len(e3)}")
print(f"E2 {a2:.1%} (可判定 {j2})   E3 {a3:.1%} (可判定 {j3})")

# ---- 能力加权重算 ----
recs = []
memacc = collections.defaultdict(lambda: [0, 0])
for qid, rd in rounds.items():
    q = qmap.get(qid)
    if not q: continue
    at = q["answer_type"]; nch = len(q["choices"]) if q.get("choices") else None
    mem = []
    for p in rd["positions"]:
        v = p["stance_label"] or None
        c = None
        if v:
            c, _, _, _ = verdict.judge_from_text(at, "答案：" + str(v), q["gold"], n_choices=nch)
        if c is not None:
            memacc[p["agent_id"]][1] += 1; memacc[p["agent_id"]][0] += (c is True)
        mem.append({"a": p["agent_id"], "v": v, "ok": c})
    recs.append({"qid": qid, "at": at, "gold": q["gold"], "nch": nch, "mem": mem})

W = {a: (v[0] / max(v[1], 1), v[1]) for a, v in memacc.items()}
print("\n成员准确率（v4 实测）:")
for a, (v, k) in sorted(W.items(), key=lambda x: -x[1][0]):
    print(f"  {a:8s} {v:.1%} (n={k})")

def wvote(mem, use_w):
    vals = [(m["v"], m) for m in mem if m["v"]]
    if not vals: return None
    if not use_w:
        rep, _, _ = verdict.majority_vote([v for v, _ in vals], "numeric")
        return rep
    sc, rep = collections.defaultdict(float), {}
    for v, m in vals:
        a = min(max(W[m["a"]][0], 0.05), 0.95)
        k = verdict.normalize_answer(v, "numeric")
        sc[k] += float(np.log(a / (1 - a))); rep.setdefault(k, v)
    return rep[max(sc, key=sc.get)]

def eval_vote(use_w):
    ok = j = 0
    per = collections.defaultdict(lambda: [0, 0])
    detail = {}
    for r in recs:
        pick = wvote(r["mem"], use_w)
        if pick is None: continue
        c, _, _, _ = verdict.judge_from_text(r["at"], "答案：" + str(pick), r["gold"],
                                             n_choices=r["nch"])
        if c is None: continue
        detail[r["qid"]] = c
        j += 1; ok += (c is True)
        per[r["at"]][1] += 1; per[r["at"]][0] += (c is True)
    return ok, j, detail, per

for tag, uw in (("未加权", False), ("能力加权", True)):
    ok, j, _, per = eval_vote(uw)
    s = "  ".join(f"{k}={v[0]/max(v[1],1):.1%}(n={v[1]})" for k, v in sorted(per.items()))
    print(f"\nE3 {tag}: {ok}/{j} = {ok/max(j,1):.1%}   {s}")

print("\n" + "=" * 70)
print("配对 McNemar")
print("=" * 70)
for tag, uw in (("未加权", False), ("能力加权", True)):
    _, _, det, _ = eval_vote(uw)
    pairs = [(e2[q]["correct"], det[q]) for q in det
             if q in e2 and e2[q]["correct"] is not None]
    b2 = sum(1 for a, b in pairs if a); b3 = sum(1 for a, b in pairs if b)
    o2 = sum(1 for a, b in pairs if a and not b); o3 = sum(1 for a, b in pairs if b and not a)
    nd = o2 + o3
    p = 1.0 if nd == 0 else min(1.0, 2 * sum(comb(nd, i) for i in range(min(o2, o3) + 1)) / 2 ** nd)
    print(f"  {tag:6s} n={len(pairs)}  E2={b2/len(pairs):.1%}  E3={b3/len(pairs):.1%}  "
          f"Δ={100*(b3-b2)/len(pairs):+.1f}pt  不一致 {nd} (E2独对{o2}/E3独对{o3})  p={p:.4f}")

# ---- 功效诊断 ----
_, _, det_w, _ = eval_vote(True)
pairs = [(e2[q]["correct"], det_w[q]) for q in det_w if q in e2 and e2[q]["correct"] is not None]
nd = sum(1 for a, b in pairs if a != b)
disc = nd / len(pairs)
print(f"\n功效诊断：不一致率 {disc:.1%}，不一致对数 {nd}/{len(pairs)}")
# C-083：原来硬编码 need_nd=25，与 check_recall_power、README 的 611 三处互相矛盾。
# 现统一走 core/power.py 的精确二项口径。
from core.power import need_n as _need_n
_d2, _n2 = _need_n(disc)
_d1, _n1 = _need_n(disc, sided=1)
print(f"  等尾双侧 80% 功效、α=0.05、真比例 2:1：需 {_d2} 个不一致对，按当前不一致率 ≈ {_n2:.0f} 题")
print(f"  右尾单侧同条件：需 {_d1} 个不一致对 ≈ {_n1:.0f} 题")

# ---- 成本 ----
def wtok(rs): return sum(c["in_tokens"] + 2 * c["out_tokens"] for c in rs)
if not calls:
    print("\n（calls.jsonl 尚未生成，成本部分跳过）")
def role(c): return "e2" if c["call_id"].endswith(":e2:ds") else "agent"
if calls:
    e2c = [c for c in calls if role(c) == "e2"]
    agc = [c for c in calls if role(c) != "e2"]
    print(f"\n成本：E2 {len(e2c)} 调用 / {wtok(e2c)} 加权token；E3 {len(agc)} 调用 / {wtok(agc)}")
    print(f"  每题加权 token：E2 {wtok(e2c)/max(len(e3),1):.0f}  E3 {wtok(agc)/max(len(e3),1):.0f}  "
          f"比值 {wtok(agc)/max(wtok(e2c),1):.2f}")
else:
    e2c, agc = [], []

out = pathlib.Path(_R(r"runs\v4_analysis.json"))
out.write_text(json.dumps({"n": len(e3), "e2": [a2, j2], "e3": [a3, j3],
                           "memacc": {k: v[0] for k, v in W.items()},
                           "wtok": {"e2": wtok(e2c), "e3": wtok(agc)} if calls else None,
                           "discordance": disc},
                          ensure_ascii=False, indent=1), encoding="utf-8")
print("\nsaved ->", out)
