import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
import sys, json, pathlib, time
sys.path.insert(0, _ROOT_S)
from core import kimi, verdict, extract

CONTRACT = "\n\n第一行只写：答案：<你的答案>\n然后再写推理过程。"
PERSONA = "你是严谨的跨学科专家，先给结论再补简要推导。"
OUT = pathlib.Path(_R(r"runs\kimi120"))
OUT.mkdir(parents=True, exist_ok=True)

qmap = {}
for line in open(_R(r"data\questions.jsonl"), encoding="utf-8"):
    r = json.loads(line)
    qmap[r["qid"]] = r
qids = [f.stem.replace("_", ":", 1) for f in sorted(pathlib.Path(_R(r"runs\v2\e3")).glob("*.json"))]
# 还原 qid（文件名把 ':' 换成了 '_'，只替换了首个，需按源修正）
qids = []
for f in sorted(pathlib.Path(_R(r"runs\v2\e3")).glob("*.json")):
    j = json.loads(f.read_text(encoding="utf-8"))
    qids.append(j["qid"])
print(f"目标 {len(qids)} 题")

cli = kimi.KimiClient(min_interval_s=2.0, max_retry=8)
done = 0
for qid in qids:
    f = OUT / (qid.replace(":", "_") + ".json")
    if f.exists():
        continue
    q = qmap.get(qid)
    if q is None:
        continue
    try:
        txt, us = cli.chat([{"role": "user", "content": PERSONA + "\n\n题目：" + q["question"] + CONTRACT}], 1500)
    except Exception as e:
        print(f"  FAIL {qid}: {str(e)[:80]}", flush=True)
        continue
    v, strat = extract.extract_answer(txt, "numeric")
    c = None
    if v is not None:
        c, _, _, _ = verdict.judge_from_text("numeric", "答案：" + str(v), q["gold"])
    f.write_text(json.dumps({"qid": qid, "gold": q["gold"], "val": v, "correct": c,
                             "raw": txt[:1200], "p_tok": us.prompt_tokens,
                             "c_tok": us.completion_tokens}, ensure_ascii=False), encoding="utf-8")
    done += 1
    if done % 10 == 0:
        print(f"  [{done}] used_tokens={cli.used_tokens} retries={cli.retries}", flush=True)
print(f"\n完成 {done} 次调用  累计 tokens={cli.used_tokens}  重试={cli.retries}  预算剩余={cli.remaining_tokens()}")
cli.close()
