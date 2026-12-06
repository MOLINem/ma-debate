import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
import json, pathlib, collections
R=pathlib.Path(_R(r"runs\stratum"))
e2={json.loads(l)["qid"]: json.loads(l) for l in (R/"per_q.jsonl").open(encoding="utf-8")}
e10=[json.loads(l) for l in (R/"v10_arm.jsonl").open(encoding="utf-8")]
pairs=[(e2[r["qid"]], r) for r in e10 if r["qid"] in e2]
print(f"配对数 {len(pairs)}  (cross={sum(1 for a,b in pairs if a['cross'])})")
print(f"E2   准确率 {sum(a['e2_ok'] for a,_ in pairs)/len(pairs):.3f}")
print(f"v10  准确率 {sum(b['e10_ok'] for _,b in pairs)/len(pairs):.3f}")
print(f"草稿步数中位数 {sorted(b['nsteps'] for _,b in pairs)[len(pairs)//2]}  平均修正 {sum(b['nfix'] for _,b in pairs)/len(pairs):.2f} 条")
print()
dis=[(a,b) for a,b in pairs if a["e2_ok"]!=b["e10_ok"]]
print(f"不一致对 {len(dis)}")
for a,b in dis:
    print(f"  cross={a['cross']!s:5s} E2={a['e2']} ok={a['e2_ok']!s:5s} v10={b['e10']} ok={b['e10_ok']!s:5s} nfix={b['nfix']}  {a['qid'][:36]}")
