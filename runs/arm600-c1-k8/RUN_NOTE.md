# arm600-c1-k8 —— 已完成，可用

- 范围：arm600 全集 600 题 × 8 槽位（claude/chatgpt/gemini/qwen/llama/mistral/deepseek/grok），1 轮，
  每次调用都是全新上下文（ctx=fresh）。模型：deepseek-flash（全槽同源，非异质）。
- 完整度：questions 600 / rounds 600 / samples 4800 / chains 4800 / per_q 600 目录，ties 67。
  qid 无重复、无缺题。
- 时间：2026-12-28T06:59Z ~ 10:24Z（本地 14:59–18:24，约 3.4 小时）。

## 结果（C1 单独，未与 C2 配对）

| 口径 | 数 |
|---|---|
| overall acc | 0.6783 |
| choice n=327 | acc 0.7095，平票 0.064 |
| numeric n=183 | acc 0.7322，平票 0.148 |
| symbolic n=90 | acc 0.4556，平票 0.211 |
| 平票率 | 0.112 |
| first_round_agreement | 0.645 |

## 费用（实付口径）

- 表内 cost_usd_total = .4230（¥3.05），PRICE 表 price_status=UNVERIFIED，beta 为占位比例 → **少报约 3.3×**。
- 用实付 ≈ ¥10 反推：output 真实约 ¥7.2/M。
- tokens：prompt 519,632 / completion 1,250,753；均摊 in 108 / out 261 每次。
- 81% 花费来自 numeric+symbolic（273 题 / 92.5% output tokens）；378 次调用撞 max_tokens=1024（finish_reason=length）。

## 已知缺陷（使用前必读）

1. **等预算匹配失败**：B=3520 wtok，实测均值 5035；quality 分布 exact 9 / approximate 14 /
   **out_of_tolerance 577**，rel_gap 中位数 0.78。按 PREREG §2，out_of_tolerance 不入主分析。
   要么按偏离登记，要么只把 C1 当作「单臂基线」用。
2. 5 条早期记录的 questions.jsonl 缺 cost_usd_total 字段（schema 升级前写入），其余字段完整。
3. 成本字段全部基于未验证单价，不得写进论文；需要用实价重算。