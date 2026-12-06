import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
import sys, json, pathlib
sys.path.insert(0, _ROOT_S)
from core import verdict

print("=== 规范化前后投票对比 ===")
cases = [
    ["72°", "72", "72"],
    [r"\(83\)。", "83", "83"],
    ["1.", "1", "2"],
    ["11760", "11760", "117600"],
    ["3。", "3", "3"],
]
for vals in cases:
    from collections import Counter
    old = Counter(vals).most_common(1)[0]
    rep, key, dist = verdict.majority_vote(vals)
    print(f"  {str(vals):40s} 旧={old[0]!r}(x{old[1]})  新={key!r} 分布={dist}")

# 重算 v2 的 E3 投票，量化影响
V2 = pathlib.Path(_R(r"runs\v2\e3"))
old_ok = new_ok = judged_old = judged_new = 0
changed = []
for f in V2.glob("*.json"):
    j = json.loads(f.read_text(encoding="utf-8"))
    gold = j["gold"]
    vals = [d.get("val") for d in (j.get("per_agent") or {}).values() if d.get("val")]
    if not vals:
        continue
    from collections import Counter
    old_pick = Counter(vals).most_common(1)[0][0]
    rep, key, dist = verdict.majority_vote(vals)
    co, _, _, _ = verdict.judge_from_text("numeric", "答案：" + str(old_pick), gold)
    cn, _, _, _ = verdict.judge_from_text("numeric", "答案：" + str(rep), gold)
    if co is not None: judged_old += 1; old_ok += (co is True)
    if cn is not None: judged_new += 1; new_ok += (cn is True)
    if co != cn:
        changed.append((j["qid"], old_pick, rep, co, cn))
print(f"\nE3 投票重算（120 题）:")
print(f"  旧: 可判定 {judged_old}  正确 {old_ok} = {old_ok/max(judged_old,1):.1%}")
print(f"  新: 可判定 {judged_new}  正确 {new_ok} = {new_ok/max(judged_new,1):.1%}")
print(f"  判定改变 {len(changed)} 题")
for c in changed[:12]:
    print(f"    {c[0][:26]:28s} {str(c[1])[:12]!r} -> {str(c[2])[:12]!r}  {c[3]} -> {c[4]}")
