import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
import json, pathlib, collections, math
R=pathlib.Path(_R(r"runs\stratum"))
e2={json.loads(l)["qid"]: json.loads(l) for l in (R/"per_q.jsonl").open(encoding="utf-8")}
v10=[json.loads(l) for l in (R/"v10_arm.jsonl").open(encoding="utf-8")]
pairs=[(e2[r["qid"]], r) for r in v10 if r["qid"] in e2]
n=len(pairs)
print(f"配对数 {n}   (cross={sum(1 for a,b in pairs if a['cross'])})")
acc2=sum(a["e2_ok"] for a,_ in pairs)/n
acc10=sum(b["e10_ok"] for _,b in pairs)/n
tok2=sum(a["tok2"] for a,_ in pairs); tok10=None
print(f"E2   准确率 {acc2:.4f}")
print(f"v10  准确率 {acc10:.4f}   delta {100*(acc10-acc2):+.1f}pt")
print()

def binom_p(k, n):
    if n==0: return 1.0
    p=sum(math.comb(n,i) for i in range(k,n+1))/2**n
    return p

print("="*70); print("按 cross 分层"); print("="*70)
for lab, want in (("同邻域 cross=False", False), ("跨领域 cross=True", True)):
    sub=[(a,b) for a,b in pairs if a["cross"]==want]
    m=len(sub)
    if m==0: continue
    a2=sum(a["e2_ok"] for a,_ in sub)/m
    a10=sum(b["e10_ok"] for _,b in sub)/m
    d=[(a,b) for a,b in sub if a["e2_ok"]!=b["e10_ok"]]
    w10=sum(1 for a,b in d if b["e10_ok"] and not a["e2_ok"])
    w2 =len(d)-w10
    p = binom_p(w10, len(d)) if len(d)>0 else 1.0
    print(f"\n{lab}: n={m}")
    print(f"  E2 {a2:.4f}   v10 {a10:.4f}   delta {100*(a10-a2):+.1f}pt")
    print(f"  不一致对 {len(d)}：v10 胜 {w10} / E2 胜 {w2}   胜率 p={w10/len(d) if d else float('nan'):.3f}")
    print(f"  单侧符号检验 p 值 = {p:.4f}")
    exp = "> 0.5" if want else "< 0.5"
    got = (w10/len(d) if d else float('nan'))
    ok = (got>0.5) if want else (got<0.5)
    print(f"  你的预测 p {exp} -> 实际 {got:.3f} -> {'方向符合' if ok else '方向不符'}")

print()
print("="*70); print("成本"); print("="*70)
print(f"  E2 总 completion tokens: {tok2}")
print(f"  v10 题数 {n}，平均每題约 5 次调用（草稿+分域校验+合并）")
