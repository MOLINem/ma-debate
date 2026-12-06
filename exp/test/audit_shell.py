import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
import sys, re, pathlib
sys.path.insert(0, _ROOT_S)
from core import verdict
from core.verdict import _to_float, extract_choice, dispatch

print("=== A. 数值解析边界 ===")
cases = [("1/4","0.25"), ("1/4","1/4"), ("\\frac{1}{4}","0.25"), ("25%","25"),
         ("$1,234.5","1234.5"), ("1e-3","0.001"), ("-3","-3"), ("\u22125","-5"),
         ("(3)","3"), ("3 apples","3"), ("x=5","5"), ("5 or 6","5"), ("0.25","25%")]
for pred, gold in cases:
    print(f"  pred={pred!r:16s} gold={gold!r:8s} -> _to_float={_to_float(pred)!r:8} "
          f"gold_f={_to_float(gold)!r:8} judge={verdict.judge_numeric(pred,gold)}")

print("\n=== B. 选项提取边界 ===")
for s in ["B", "Because A is larger", "答案：B", "A/B/C 中选 C", "AB", "THE ANSWER IS D",
          "①②③", "選項 b", ""]:
    print(f"  {s!r:26s} -> {extract_choice(s)!r}")

print("\n=== C. T2 / T3 是否真的跑过 ===")
try:
    print("  symbolic (2+2 vs 4):", verdict.judge_symbolic("2+2", "4"))
except Exception as e:
    print("  symbolic EXC:", type(e).__name__, e)
print("  sympy installed:", end=" ")
try:
    import sympy; print(sympy.__version__)
except ImportError:
    print("NO -> judge_symbolic 永远走 fallback，T2 实际未验证")
print("  open/no votes:", verdict.judge_open("x", "y", ["a","b"], [True, False]))
try:
    verdict.judge_open("x", "y", ["a","a"], [True, True])
    print("  同厂商双裁决：未拦截 <-- 违反口径三 3.4")
except ValueError as e:
    print("  同厂商双裁决：已拦截 OK")

print("\n=== D. 规格关键词在代码里的覆盖 ===")
root = pathlib.Path(_ROOT_S)
src = "\n".join(p.read_text(encoding="utf-8", errors="ignore") for p in root.glob("core/*.py"))
src += (root/"exp/test/smoke_p0.py").read_text(encoding="utf-8", errors="ignore")
kw = {
 "同步屏障(独立立场并发)": ["gather","asyncio","Semaphore","sync_barrier"],
 "超时降级": ["timeout","P90","P95","asyncio.wait_for"],
 "发言权最低配额": ["quota","min_turns","speaking"],
 "M滑窗中位数": ["median","deque","window"],
 "干扰项(历史有效率+近期未分发)": ["recency","effectiveness","last_seen"],
 "概念覆盖表": ["coverage_table","concept"],
 "缺口检测双源触发": ["two_source","gap_detect"],
 "分类法投影": ["project","embed","taxonomy"],
 "SPRT似然模型": ["sprt","loglik","beta_fit","wald"],
 "校准曲线": ["calibration","ece","isotonic","reliab"],
 "依赖声明": ["depends_on","premise"],
 "输出路由/合规": ["compliance","output_route"],
 "重试退避": ["retry","backoff","tenacity"],
 "断点续跑": ["resume","checkpoint"],
 "异步并发": ["aiohttp","httpx.AsyncClient"],
 "准确率聚合": ["accuracy","aggregate"],
}
for name, keys in kw.items():
    hits = [k for k in keys if k in src]
    print(f"  {'OK  ' if hits else 'MISS'} {name:28s} {hits}")

print("\n=== E. schema 是否含依赖声明字段 ===")
from core import schema
names = set()
for k, cls in schema.KINDS.items():
    names |= set(cls.model_fields.keys())
print("  depends_on present:", "depends_on" in names)
print("  premise present   :", any("premise" in n for n in names))
print("  equal_cost_quality 位置:", "questions.jsonl(每题)" if "equal_cost_quality" in schema.QuestionResult.model_fields else "?")
