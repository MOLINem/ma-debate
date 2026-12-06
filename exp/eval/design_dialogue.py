import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
import asyncio, json, sys, pathlib
sys.path.insert(0, _ROOT_S)
from core import deepseek

OUT = pathlib.Path(_R(r"runs\design_dialogue.jsonl"))
if OUT.exists(): OUT.unlink()

BRIEF = """我在设计一类"跨学科推理"测试题，请作为设计合作者一起打磨（不是出题给我做）。

【目标】让"答对"等价于"所有中间量自洽"：最终数值对每个中间量的误差都敏感。

【已有经验】
1) 只要求定性结论（升/沉）的题会失效：一句"H₂ 比空气轻"就绕过全部学科。改要求精确数值后捷径失效。
2) 但精确数值有陷阱：若正确解卡在临界点（如 −0.007 gf，精度 0.01），则漏掉水蒸气的解与正确解不可分辨。
   故要求错误路径与正确解的差异 ≥ 报告精度 3 倍。
3) 实测失败模式：模型能抓"定义/单位/物理结构"错误，抓不到"学科内部一个数算错"（如化学限量判断）。

【想加的维度】信息论做承重（非装饰），横跨：语文/读法条/化学/物理/生物/工程/数学/经济 + 信息论。

第一步先别出题：**指出我这套设计原则里哪些是错的、会失效的**。"""

def ask(prompt, mt=2400):
    t, us, _ = cli.chat([{"role":"user","content":prompt}], max_tokens=mt)
    return t

def save(turn, text, tag):
    with OUT.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"turn": turn, "tag": tag, "text": text}, ensure_ascii=False) + "\n")
    print(f"[saved turn {turn}] {tag}  chars={len(text)}", flush=True)

async def main():
    global cli
    cli = deepseek.DeepSeekClient()
    r1 = await asyncio.to_thread(ask, BRIEF, 2400)
    save(1, r1, "挑错")

    r2 = await asyncio.to_thread(ask,
        BRIEF + "\n\n【你上一轮的批评】\n" + r1 +
        "\n\n现在出具体题：信息论必须承重（去掉它答案就错）；最终答案单一数值、精度明确；"
        "至少 5 条错误路径且差异 ≥ 3×精度；正确答案不得落在两个报告值中点附近。"
        "给出：题目、已知量、假设、你的参考答案、5 条错误路径数值。", 3000)
    save(2, r2, "出题")

    r3 = await asyncio.to_thread(ask,
        "这是你刚出的题：\n" + r2 +
        "\n\n请严格攻击你这道题：至少 4 处缺陷。特别检查："
        "(a) 有无绕过全部学科的捷径？(b) 参考答案算术有没有错——请重新独立核算；"
        "(c) 有无未声明假设会让严谨解答者得到不同数值？(d) 信息论那步能否被更简单方式绕过？"
        "若发现参考答案算错，直接给正确值。", 2600)
    save(3, r3, "自攻击")
    cli.close()
    print("DONE")

asyncio.run(main())
