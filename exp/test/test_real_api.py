import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
import json, sys, pathlib
sys.path.insert(0, _ROOT_S)
from core import deepseek, verdict

Q = [
 ("n1","把 3/8 化成小数","0.375","numeric"),
 ("n2","计算 -7 + 2","-5","numeric"),
 ("n3","12 的 25% 是多少","3","numeric"),
 ("n4","1/3 保留三位小数是多少","0.333","numeric"),
 ("n5","17 乘 23 等于多少","391","numeric"),
 ("c1","下列哪个是质数？A) 9  B) 15  C) 17  D) 21","C","choice"),
 ("c2","sin(90°) 等于？A) 0  B) 0.5  C) 1  D) 根号2","C","choice"),
 ("c3","标准大气压下水的沸点是？A) 90℃  B) 100℃  C) 110℃  D) 120℃","B","choice"),
]
STYLES = {
 "A_自然作答":   lambda q: q,
 "B_答案行末":   lambda q: q + "\n\n先在末行单独写一行：答案：<你的答案>",
 "C_答案先行":   lambda q: q + "\n\n第一行只写：答案：<你的答案>，然后再解释。",
}

cli = deepseek.DeepSeekClient()
rows = []
tot_p = tot_c = tot_r = tot_h = 0
for style, mk in STYLES.items():
    for qid, q, gold, at in Q:
        try:
            txt, us, cost = cli.chat([{"role":"user","content":mk(q)}], max_tokens=700)
        except Exception as e:
            print(f"!! {qid} {style}: {e}"); continue
        c, reason, tier, strat = verdict.judge_from_text(
            at, txt, gold, n_choices=4 if at == "choice" else None)
        trunc = (cli.last_finish_reason == "length")
        rows.append(dict(qid=qid, style=style, type=at, gold=gold, raw=txt,
                         correct=c, reason=reason, strategy=strat, truncated=trunc,
                         prompt_tokens=us.prompt_tokens, completion_tokens=us.completion_tokens,
                         cost_usd=cost, latency_ms=cli.last_latency_ms))
        tot_p += us.prompt_tokens; tot_c += us.completion_tokens
        tot_r += us.reasoning_tokens; tot_h += us.cache_hit_tokens
        print(f"[{style:10s}] {qid} gold={gold:6s} -> {str(c):5s} strat={strat:16s} "
              f"reason={reason:22s} trunc={trunc}")

out = pathlib.Path(_R(r"runs\real-api-002")); out.mkdir(parents=True, exist_ok=True)
(out/"probe.jsonl").write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows), encoding="utf-8")

print("\n" + "="*78)
print(f"{'style':14s}{'n':>4s}{'对':>5s}{'错':>5s}{'None':>6s}{'抽取成功':>9s}{'截断':>7s}{'准确率(可判定)':>16s}")
print("="*78)
for style in STYLES:
    rs = [r for r in rows if r["style"] == style]
    if not rs: continue
    ok = sum(1 for r in rs if r["correct"] is True)
    bad = sum(1 for r in rs if r["correct"] is False)
    non = sum(1 for r in rs if r["correct"] is None)
    ext = sum(1 for r in rs if r["strategy"] != "no_answer_line")
    tr = sum(1 for r in rs if r["truncated"])
    acc = ok / (ok + bad) if (ok + bad) else float("nan")
    print(f"{style:14s}{len(rs):>4d}{ok:>5d}{bad:>5d}{non:>6d}{ext:>9d}{tr:>7d}{acc:>16.1%}")
print("="*78)
print(f"tokens: prompt={tot_p} completion={tot_c} reasoning={tot_r} cache_hit={tot_h}")
print(f"成本 = {cli.total_cost:.8f} USD (UNVERIFIED) | 调用 {cli.calls} 次")
cli.close()
