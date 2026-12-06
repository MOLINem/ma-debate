# 日志 Schema（冻结 v1.0.0）

> `schema_version = "1.0.0"`。**每一行 jsonl 都必须自带该字段。**
> 写入即冻结：**append-only，禁止改写**。修正写 `*.fix{N}.jsonl`，由分析层按版本号合并。
> 目录：`$MA_ROOT\runs\{run_id}\`

---

## 0. 命名纪律（违反即视为 schema 破坏）

1. snake_case；**单位写进字段名**：`_tokens` / `_usd` / `_ms` / `_n`
2. 时间一律 ISO-8601 UTC，带 `Z`：`2026-05-01T03:14:15Z`
3. 枚举一律小写
4. 嵌套最多 2 层；列表内部对象最多 1 层
5. 每行必含：`schema_version`、`run_id`（题库除外）、`ts`
6. 金额保留 8 位小数（`$1e-8` 量级也要能记账，用于 embedding）
7. 缺失值一律 `null`，禁止用 `-1` / `""` / `"NA"` 表示缺失

---

## 1. `data/questions.jsonl`（题库，不可变）

| 字段 | 类型 | 说明 |
|---|---|---|
| `schema_version` | str | `"1.0.0"` |
| `qid` | str | 全局唯一，格式 `{source}:{split}:{idx}` |
| `source` | str | `ceval` / `theoremqa` / `math500` / `gaokao` / `hidden` |
| `split` | str | `train` / `val` / `test` / `seed` |
| `question` | str | 题面原文（不改写） |
| `choices` | list[str] \| null | 选择题选项；非选择题为 null |
| `gold` | str | 标准答案（规范化前原样） |
| `answer_type` | enum | `numeric` / `choice` / `symbolic` / `code` / `open` |
| `surface_domain` | str | **题面表面**学科（路由可读到的信号） |
| `necessary_domains` | list[str] | **答对该题真正需要**的学科（人工标注；未标为 `[]`） |
| `is_hidden` | bool \| null | `necessary_domains \ {surface_domain} ≠ ∅`；未标为 null |
| `annot` | object \| null | `{annotator_a, annotator_b, kappa, agree}` |
| `meta` | object | `{orig_id, difficulty, subject_label, ...}` |

---

## 2. `runs/{run_id}/meta.json`（单文件，run 级冻结配置）

```json
{
  "schema_version": "1.0.0",
  "run_id": "e3-20260501-a7f3",
  "created_at": "...",
  "system": {"name": "e3_full", "params": {"K": 12, "M_window_n": 30, "G_max": 2, "round_cap": 3}},
  "models": {
    "PLACEHOLDER_PRIMARY": {"vendor":"placeholder","model_family":"primary","params_b":70,"cluster_id":"placeholder:primary","alpha_usd_per_mtok":0.55,"beta_usd_per_mtok":2.19,"is_local":false},
    "PLACEHOLDER_SECOND":  {"vendor":"placeholder","model_family":"second","params_b":32,"cluster_id":"placeholder:second","alpha_usd_per_mtok":0.14,"beta_usd_per_mtok":0.28,"is_local":false},
    "PLACEHOLDER_LOCAL7B": {"vendor":"local","model_family":"qwen7b","params_b":7,"cluster_id":"local:qwen7b","alpha_usd_per_mtok":0.14,"beta_usd_per_mtok":0.28,"is_local":true}
  },
  "cost_model_version": "cm-2026-01",
  "verdict_version": "1.0.0",
  "corr_version": "1.0.0",
  "dataset": {"source":"...", "n": 150, "qids_sha256": "..."},
  "rng_seed": 20260501,
  "code_sha": "nogit-or-hash",
  "notes": ""
}
```

---

## 3. `runs/{run_id}/calls.jsonl`（每次 LLM 调用一行 —— **成本可完全重算的唯一来源**）

| 字段 | 类型 | 说明 |
|---|---|---|
| `schema_version` | str | |
| `run_id` | str | |
| `call_id` | str | `{qid}:{role}:{round}:{seq}` |
| `qid` | str | |
| `round` | int | `-1` = 路由/预检阶段，`0` = 独立立场，`1..` = 辩论轮 |
| `role` | enum | `router` / `agent` / `distractor` / `judge` / `adjudicator` / `gap` / `embed` |
| `model_key` | str | 指向 meta.models 的键 |
| `cluster_id` | str | 冗余存储，便于事后按簇聚合 |
| `is_local` | bool | |
| `in_tokens` | int | |
| `out_tokens` | int | |
| `cost_usd` | float | `alpha·in/1e6 + beta·out/1e6`；本地按影子价格，**不是 0** |
| `latency_ms` | int | |
| `ok` | bool | |
| `error` | str \| null | |
| `attempt` | int | 从 1 开始 |
| `ts` | str | |

> **重算不变式**：`questions.jsonl.cost_usd_total` 必须严格等于该 `qid` 的所有 `calls.jsonl.cost_usd` 之和。P0-3 的判据就是这个。

---

## 4. `runs/{run_id}/routing.jsonl`（每题一行，路由决策全部中间态）

| 字段 | 类型 | 说明 |
|---|---|---|
| `K` | int | 候选池上限（硬阈值） |
| `cand_ids` | list[str] | 进入候选池的 Agent 标识 |
| `cand_scores` | list[float] | 与 cand_ids 对齐 |
| `M` | int | 动态截断点 |
| `M_window_n` | int | 滑动窗口长度 |
| `M_median` | float | 窗口内"有效 Agent 数"中位数 |
| `selected` | list[str] | 最终入选（长度 = M） |
| `distractors` | list[str] | 取自 `(M, K]`，结论不投票 |
| `gap_pulled` | list[str] | 缺口检测定向拉入 |
| `gap_flags` | object | `{two_source: bool, dist_gate: bool, gmax_ok: bool}` |
| `coverage_misses` | list[str] | 分类法上邻近但无人覆盖的概念标签 |
| `coverage_hit` | float | 覆盖率，`∈[0,1]` |

---

## 5. `runs/{run_id}/rounds.jsonl`（每辩论轮一行）

| 字段 | 类型 | 说明 |
|---|---|---|
| `round` | int | `0` = 独立立场阶段 |
| `positions` | list[object] | 每项 `{agent_id, cluster_id, stance_label, answer, text_sha, out_tokens}` |
| `judge_scores` | list[float] | 各 Judge 的共识分 |
| `consensus_score` | float | 聚合后的共识分 |
| `llr_delta` | float | 本轮对数似然比增量 |
| `llr_cum` | float | 累积 LLR |
| `A_prime` | float | 膨胀后接受边界 |
| `B_prime` | float | 膨胀后拒绝边界 |
| `k_inf` | float | 膨胀因子（用 ICC 上界） |
| `decision` | enum | `continue` / `accept` / `reject` / `round_cap` |
| `timeout_ids` | list[str] | 本轮超时被标记为缺口的 Agent |
| `gap_pulled_new` | list[str] | 本轮新拉入 |

---

## 6. `runs/{run_id}/labels.jsonl`（答错判定，可与 run 解耦后补）

| 字段 | 类型 | 说明 |
|---|---|---|
| `pred` | str | 被判定系统的最终答案 |
| `gold` | str | |
| `tier` | enum | `t1` / `t2` / `t3` |
| `correct` | bool \| **null** | **null = 未判定，不是 false** |
| `reason` | str | 判定理由码：`exact` / `tol` / `sympy` / `syntax_partial` / `judge_agree` / `judge_disagree` / `parse_fail` |
| `adjudicators` | list[str] | T3 用到的裁决 model_key（**必须与被测系统无交集**） |
| `stable` | object \| null | `{n, correct_count, none_count, class}`，`class ∈ stable_wrong/unstable/stable_correct/discard` |
| `human_spotcheck` | bool \| null | 是否被抽中复核 |
| `human_agree` | bool \| null | 复核是否与自动判定一致 |

---

## 7. `runs/{run_id}/questions.jsonl`（每题最终汇总，分析层主入口）

| 字段 | 类型 | 说明 |
|---|---|---|
| `final_answer` | str | |
| `verdict` | object | `{correct, tier, reason}`（同 labels） |
| `cost_usd_total` | float | 必须 = Σ calls.cost_usd |
| `calls_n` | int | |
| `rounds_n` | int | |
| `stopped_by` | enum | `sprt_accept` / `sprt_reject` / `round_cap` / `timeout` / `error` |
| `latency_ms` | int | 墙钟，非累加 |
| `agents_used` | list[str] | |
| `clusters_used` | list[str] | 去重后的簇，**ρ 的分母来源** |
| `equal_cost_quality` | enum \| null | `exact` / `approximate` |

---

## 8. 校验入口

```python
from core.schema import validate_file
validate_file("$MA_ROOT/runs/<run_id>/calls.jsonl", "calls")
# 返回 {"ok": bool, "n": int, "errors": [{"line": n, "field": ..., "msg": ...}]}
```

`IMPL: core/schema.py`
