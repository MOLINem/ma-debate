import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
import sys
sys.path.insert(0, _ROOT_S)
from core import verdict
from core.verdict import canon_number, extract_choice, dispatch

print("=== 数值（修复后）===")
num = [("1/4","0.25",True), ("\\frac{1}{4}","0.25",True), ("\u22125","-5",True),
       ("25%","25",True), ("$1,234.5","1234.5",True), ("1e-3","0.001",True),
       ("5 or 6","5",None), ("3 apples","3",True), ("0.25","25%",False),
       ("\\frac{3}{4}","0.75",True), ("(3)","3",True), ("abc","5",None)]
bad = 0
for p,g,e in num:
    got = verdict.judge_numeric(p,g)
    ok = (got[0] == e)
    bad += (not ok)
    print(f"  [{'OK ' if ok else 'FAIL'}] {p!r:18s} vs {g!r:10s} -> {got}  期望 {e}")

print("\n=== 选项（修复后）===")
ch = [("B","B",True), ("答案：B","B",True), ("A/B/C 中选 C","C",True),
      ("THE ANSWER IS D","D",True), ("選項 b","B",True), ("C","B",False),
      ("Because A is larger","B",None), ("AB","A",None), ("①②③","A",None), ("","A",None)]
for p,g,e in ch:
    got = verdict.judge_choice(p,g)
    ok = (got[0] == e)
    bad += (not ok)
    print(f"  [{'OK ' if ok else 'FAIL'}] pred={p!r:22s} gold={g!r:4s} -> {got}  期望 {e}")

print("\n=== T2 symbolic ===")
for p,g,e in [("2+2","4",True), ("x+x","2*x",True), ("3/4","0.75",None), ("sqrt(4)","2",True)]:
    got = verdict.judge_symbolic(p,g)
    print(f"  {p!r:10s} vs {g!r:8s} -> {got}")

print("\n=== T3 open ===")
print("  两厂商均对 :", verdict.judge_open("a","a",["v1","v2"],[True,True]))
print("  两厂商均错 :", verdict.judge_open("a","a",["v1","v2"],[False,False]))
print("  不一致->None:", verdict.judge_open("a","a",["v1","v2"],[True,False]))
try:
    verdict.judge_open("a","a",["v1","v1"],[True,True]); print("  同厂商: 未拦截 FAIL")
except ValueError: print("  同厂商: 拦截 OK")

print(f"\n失败项数: {bad}")

