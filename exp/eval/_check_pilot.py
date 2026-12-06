import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
import json, pathlib
recs=[json.loads(l) for l in pathlib.Path(_R(r"runs\stratum\per_q.jsonl")).open(encoding="utf-8")]
n=len(recs)
print(f"n={n}  cross={sum(r['cross'] for r in recs)}")
print(f"E2 抽取 {sum(1 for r in recs if r['e2'])}/{n}  准确率 {sum(r['e2_ok'] for r in recs)/n:.3f}")
print(f"E3 抽取 {sum(1 for r in recs if r['e3'])}/{n}  准确率 {sum(r['e3_ok'] for r in recs)/n:.3f}")
print(f"tokens E2={sum(r['tok2'] for r in recs)}  E3={sum(r['tok3'] for r in recs)}")
print()
print("=== 不一致对 ===")
k=0
for r in recs:
    if r["e2_ok"] != r["e3_ok"]:
        k+=1
        print(f"  cross={str(r['cross']):5s} e2={r['e2']} ok={r['e2_ok']!s:5s} e3={r['e3']} ok={r['e3_ok']!s:5s}  {r['qid'][:40]}")
print(f"  共 {k} 对")
