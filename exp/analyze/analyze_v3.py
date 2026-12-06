import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
"""v3-003 分析：E2 vs E3 配对、按题型拆解、缺口触发效果、成本。"""
import json, pathlib, sys, collections
from math import comb
sys.path.insert(0, _ROOT_S)

RUN = pathlib.Path(_R(r"runs\v3-full-003"))
qmap = {}
for line in open(_R(r"data\questions.jsonl"), encoding="utf-8"):
    q = json.loads(line); qmap[q["qid"]] = q

lab = [json.loads(l) for l in (RUN / "labels.jsonl").open(encoding="utf-8")]
e3 = {x["qid"]: x for x in lab if not x["qid"].endswith("#e2")}
e2 = {x["qid"].replace("#e2", ""): x for x in lab if x["qid"].endswith("#e2")}
rout = {json.loads(l)["qid"]: json.loads(l) for l in (RUN / "routing.jsonl").open(encoding="utf-8")}
calls = [json.loads(l) for l in (RUN / "calls.jsonl").open(encoding="utf-8")]

print(f"E3 记录 {len(e3)}  E2 记录 {len(e2)}  路由 {len(rout)}  调用 {len(calls)}")

print("\n" + "=" * 74)
print("1. 边际准确率")
print("=" * 74)
def acc(d):
    v = [x["correct"] for x in d.values() if x["correct"] is not None]
    return (sum(1 for x in v if x) / len(v) if v else float("nan")), len(v), len(d)
a2, j2, n2 = acc(e2); a3, j3, n3 = acc(e3)
print(f"  E2 自一致性 N=3 : {a2:.1%}  可判定 {j2}/{n2}")
print(f"  E3 架构 M=3     : {a3:.1%}  可判定 {j3}/{n3}")

print("\n" + "=" * 74)
print("2. 配对 McNemar")
print("=" * 74)
both = [(q, e2[q], e3[q]) for q in e2 if q in e3 and e2[q]["correct"] is not None
        and e3[q]["correct"] is not None]
b2 = sum(1 for _, x, y in both if x["correct"])
b3 = sum(1 for _, x, y in both if y["correct"])
only2 = sum(1 for _, x, y in both if x["correct"] and not y["correct"])
only3 = sum(1 for _, x, y in both if y["correct"] and not x["correct"])
nd = only2 + only3
p = 1.0 if nd == 0 else min(1.0, 2 * sum(comb(nd, i) for i in range(0, min(only2, only3) + 1)) / 2 ** nd)
print(f"  n={len(both)}  E2 {b2} ({b2/len(both):.1%})  E3 {b3} ({b3/len(both):.1%})")
print(f"  E2独对 {only2}  E3独对 {only3}  McNemar p = {p:.4f}")
print(f"  Δ = {100*(b3-b2)/len(both):+.1f}pt")

print("\n" + "=" * 74)
print("3. 按题型拆解（配对）")
print("=" * 74)
for at in ("numeric", "choice"):
    sub = [(q, x, y) for q, x, y in both if qmap.get(q, {}).get("answer_type") == at]
    if not sub:
        continue
    o2 = sum(1 for _, x, y in sub if x["correct"]); o3 = sum(1 for _, x, y in sub if y["correct"])
    print(f"  {at:8s} n={len(sub):3d}  E2 {o2/len(sub):.1%}  E3 {o3/len(sub):.1%}  "
          f"Δ={100*(o3-o2)/len(sub):+.1f}pt")

print("\n" + "=" * 74)
print("4. 缺口检测真实触发")
print("=" * 74)
fired = [q for q, r in rout.items() if r["gap_pulled"]]
modes = collections.Counter()
for q, r in rout.items():
    fl = r["gap_flags"]
    modes["strict" if fl.get("gate_strict") else ("loose" if fl.get("gate_loose") else "none")] += 1
print(f"  触发 {len(fired)}/{len(rout)}  闸门模式分布: {dict(modes)}")
if fired:
    sub = [(q, e3[q]) for q in fired if q in e3 and e3[q]["correct"] is not None]
    nf = [(q, e3[q]) for q in rout if q not in fired and q in e3 and e3[q]["correct"] is not None]
    af = sum(1 for _, x in sub if x["correct"]) / max(len(sub), 1)
    an = sum(1 for _, x in nf if x["correct"]) / max(len(nf), 1)
    print(f"  触发题准确率 {af:.1%} (n={len(sub)})   未触发 {an:.1%} (n={len(nf)})  "
          f"Δ={100*(af-an):+.1f}pt")
    print("  注意：触发与否由题目内容决定，非随机分组，此对比仅作描述")

print("\n" + "=" * 74)
print("5. 成本（加权 token = 输入 + 2×输出）")
print("=" * 74)
def wtok(rs):
    return sum(c["in_tokens"] + 2 * c["out_tokens"] for c in rs)
e2c = [c for c in calls if c["call_id"].split(":")[1] == "e2"]
e3c = [c for c in calls if c["call_id"].split(":")[1] == "agent"]
print(f"  E2 调用 {len(e2c)}  加权 token {wtok(e2c)}  每题 {wtok(e2c)/max(len(e2),1):.0f}")
print(f"  E3 调用 {len(e3c)}  加权 token {wtok(e3c)}  每题 {wtok(e3c)/max(len(e3),1):.0f}")
print(f"  成本比 E3/E2 = {wtok(e3c)/max(wtok(e2c),1):.2f}")
by_m = collections.Counter()
for c in calls:
    by_m[c["model_key"]] += c["in_tokens"] + 2 * c["out_tokens"]
print(f"  按模型加权 token: {dict(by_m)}")
print(f"  失败的调用: {sum(1 for c in calls if not c['ok'])}")

out = pathlib.Path(_R(r"runs\v3_analysis.json"))
out.write_text(json.dumps({"e2": {"acc": a2, "judged": j2}, "e3": {"acc": a3, "judged": j3},
                           "paired": {"n": len(both), "e2": b2, "e3": b3,
                                      "only2": only2, "only3": only3, "p": p},
                           "gap": {"fired": len(fired), "modes": dict(modes)},
                           "wtok": {"e2": wtok(e2c), "e3": wtok(e3c)}},
                          ensure_ascii=False, indent=2), encoding="utf-8")
print("\nsaved ->", out)
