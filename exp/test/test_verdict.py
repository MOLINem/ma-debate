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
       # C-083：25% 就是 0.25，不是 25。旧期望把百分号语义写反了。
       ("25%","0.25",True), ("0.25","25%",True), ("25%","25",False),
       ("$1,234.5","1234.5",True), ("1e-3","0.001",True),
       ("5 or 6","5",None), ("3 apples","3",True),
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
# C-083：这里原来只打印不断言，参数化改了也发现不了。
for p_, g_, e_ in [("2+2","4",True), ("x+x","2*x",True), ("sqrt(4)","2",True),
                   # C-083：3/4 与 0.75 在 sympy 里可精确比较，True 才是对的；
                   # 旧期望 None 只是当年"比不了"的历史快照。
                   ("3/4","0.75",True), (r"f\circ g","fg",None), ("X","x",None)]:
    got = verdict.judge_symbolic(p_, g_)
    ok = (got[0] == e_)
    bad += (not ok)
    print(f"  [{'OK ' if ok else 'FAIL'}] {p_!r:12s} vs {g_!r:8s} -> {got}  期望 {e_}")

print("\n=== T3 open ===")
print("  两厂商均对 :", verdict.judge_open("a","a",["v1","v2"],[True,True]))
print("  两厂商均错 :", verdict.judge_open("a","a",["v1","v2"],[False,False]))
print("  不一致->None:", verdict.judge_open("a","a",["v1","v2"],[True,False]))
try:
    verdict.judge_open("a","a",["v1","v1"],[True,True]); print("  同厂商: 未拦截 FAIL")
except ValueError: print("  同厂商: 拦截 OK")

print(f"\n失败项数: {bad}")
# C-083：原来只打印不退出，CI 上永远绿。
sys.exit(1 if bad else 0)

