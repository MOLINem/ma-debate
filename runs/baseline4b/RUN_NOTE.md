# baseline4b —— 4b solo 基准（600 题，cond=solo，本地 ollama）

- 模型：qwen3-vl:4b-instruct-q4_K_M @ http://127.0.0.1:11434；num_ctx=30720，max_tokens=512，temp=0
- 跑完时间：2026-12-28T10:52Z；总耗时 10.8 min（avg 1.08s / 中位 0.58s / max 10.9s）
- 产物：results.jsonl（600 行）、results.rejudged.jsonl（重判版）、summary.json

## 原始（sympy 缺失时判的，作废）

- accuracy 0.3383；status ok 588 / parse_fail 12；judge None 136
- choice 327 → 0.523；numeric 183 → 0.148；symbolic 90 → 0.056
- 12 条 parse_fail = 输出撞 max_tokens=512 截断（eval_count=512，JSON 没闭合）
- 40 条走了 attempt 2（JSON 第一次没解出来）

## 重判（pip install sympy 之后，scripts/rejudge_offline.py）

- accuracy 0.3567（+0.0184）；choice 0.523 / numeric 0.153 / symbolic 0.167
- 转移：None→True 11，None→False 35，None→None 90
- 仍 None 的 90：symbolic_parse_fail 33（gold 带 \circ / \mbox / 矩阵 / 区间 / 逗号列表）、
  choice|gold_parse_fail 27（theoremqa 布尔 gold True/False 且 n_choices=None）、
  pred_missing 12（就是那 12 条 parse_fail）、prose_ambiguous 6 等
- 同一改动对 C1 的影响：0.6783 → 0.6883（questions.rejudged.jsonl）

## 已知噪声 / 待办

1. 12 条 parse_fail 可用 --max-tokens 1024 重跑（本地、零成本、约 1 分钟）
2. 27 条 theoremqa 布尔题判不了：answer_type=choice 但 choices 为空、gold 是 True/False
3. 33 条 symbolic gold 带单位/区间/矩阵，sympy 解析不了
4. confidence 完全没校准：high n=560 acc 0.379，medium n=25 acc 0.080，low n=3 acc 0
5. 原始 results.jsonl 的 ok 是 sympy 缺失时算的，下游请用 results.rejudged.jsonl