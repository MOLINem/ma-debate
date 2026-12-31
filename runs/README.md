# runs/ 数据索引（数据评审用）

主实验：`arm600-c1-k8` / `arm600-c2-k8`（各 600 题，配对）。
全部分析产出在 `runs/analysis/`，先看 `analysis/SUMMARY.md`、`analysis/RESULTS_TABLE.md`（本目录下）。

## 1. 主实验（600 题，四源各 150；seed 20261228）

| 目录 | 内容 | 关键数 |
|---|---|---|
| `arm600-c1-k8/` | C1 自洽 8 票。`questions.jsonl`（终答/对错/wtok）、`samples.jsonl`（4800 条）、`rounds.jsonl`、`ties.jsonl`、`per_q/<qid>/{question,result,rounds,samples,tie,chains/}` | acc .6967；none 101；tie 11.2% |
| `arm600-c2-k8/` | C2 轻辩论 M=4,R=2。同结构 | acc .6950；none 92；tie 10.7%；first_round_agreement 68.5% |

## 2. 分析产出（`analysis/`，全部由脚本可重算）

| 文件 | 说明 |
|---|---|
| `SUMMARY.md` | 结果总汇（主判定/稳健性/分层/四档/早停/门控/链长/异质云AI） |
| `RESULTS_TABLE.md` | 一页结果表（评审用） |
| `REVIEW.md` | 问题清单 / 多余清单 / 写作口径记录 |
| `THESIS_SKELETON.md` | 论文骨架（新章节 4.5 / 5.9–5.11 / 7.6–7.7 / 附录 D–F） |
| `bootstrap.json` | 主判定 Δ/CI/McNemar |
| `robustness.json` | 稳健性闸门 R0–R7 |
| `early_stop.json` | 早停曲线（C1 8 采样模拟） |
| `answer_type_fix.json` | C-130 27 条 answer_type 修正前后 |
| `gate_eval_behavior_c1wrong.json` | 行为特征门控 τ 表（含 CI） |
| `gate_eval_gate_text/charcnn/attn*.json` | 题面文本三后端门控 τ 表 |
| `probe4b_signals_eval.json` | 4b 三信号六类门控 |
| `probe_cloud_signals_eval.json` | 云 100 题三信号六类门控 |
| `probe_cloud_need_eval.json` | 云 need_debate 二值（true/false） |
| `probe_cloud_logprob_eval.json` | 云 logprob 信号（100 题，temp1.0） |
| `probe4b_perturb_eval.json` | 4b 选项打乱一致性 |
| `semantic_entropy_eval.json` | 语义熵（等价类聚类） |
| `selfcritique_text_eval.json` | self-critique 文本特征 |
| `recheck4b_eval.json` | 4b 全量 3 轮复检 + 稳定版难度四级 |
| `cascade_cloud_gate_eval.json` | 级联门控（4b 拦下 + 云自选择）100 题 |
| `*.txt` | 题单：`all600_qids.txt`、`4b_right_others_wrong_qids.txt`（57）、`ambiguous15_qids.txt`（15）、`arm600_qids.json` |

## 3. 外部/人工采集（异质云AI，手动；仓库内 gitignore 规则另有约束）

| 目录 | 内容 |
|---|---|
| `probe_tianxi/` | 第 1 次（普通模型）`results.jsonl` 600；第 2 次 `repeat_template_r1.csv`（600，强模型+多agent）；第 3 次 `repeat_template_r2.csv`；题包 `manual_pack*.md`、模板 |
| `probe_tianxi_chain/` | 跨厂商链迁移：`chainonly_1000_{pack.md,template.csv}` + `summary.json`（118/120=98.3%） |

## 4. 4b 本地（Qwen 4B，ollama，免费）

| 目录 | 内容 | 关键数 |
|---|---|---|
| `probe4b_baseline/` | solo 基准 600（temp 0） | acc .393 |
| `probe4b_recheck/` | 600×3 轮复检（temp .7，1800 条） | 稳定对 210 / 稳定错 379 / 浮动 11；acc .358 |
| `probe4b_signals/` | 4b 三信号 600：`consensus.jsonl`（×5，3000）、`confnum.jsonl`（conf100/debate100）、`reflect.jsonl`（自评+改口） | consensus 特征 AUC .568；confnum .607；reflect .487 |
| `probe4b_c1lead/` | “答案可见”版 after（100 条，采纳率 100%） | adopt 100% |
| `probe4b_c1lead_chainonly{,_300,_600,_1000,_2000,_4000}/` | 链长曲线（同一 120 题，无答案要点，6 档） | 21.7→25.0→34.2→59.2→88.3→97.5% |
| `probe4b_perturb/` | 选项打乱一致性（50 道选择题） | 一致率 .74；AUC .537 |
| `gate_probe4b/` | 4b 自报 need_debate（600，true/false） | 全 false（退化） |

## 5. 云模型小样本（deepseek-flash，100 题子集，`probe_cloud_signals/subset100.json`，分层 25/源）

| 目录 | 内容 | 关键数 |
|---|---|---|
| `probe_cloud_signals/` | consensus(×5)/confnum/reflect | AUC .661 / .647 / .550 |
| `probe_cloud_need/` | need_debate 二值（true/false） | 79% true；AUC .51 |
| `probe_cloud_logprob/` | 答案 token logprob（temp 1.0，100 题；另有 max_tokens 512） | mean logprob AUC .828（正）；策略 +2pt |

## 6. 门控训练

| 目录 | 内容 |
|---|---|
| `gate_features/` | 门控特征表：600 行 `padded_text`（题面 1024 字符 + `<pad>`）、`label`（难度四级） |
| `gate_text/` | tfidf_lr 门控（600） |
| `gate_text_attn/`、`gate_text_attn2/` | 均为 charcnn（历史误跑，结果相同） |
| `gate_text_attn4/` | 真 attn_transformer（GPU，d64/4 头/2 层） |
| `train_gate_c1_wrong/`、`train_gate_c2_fix|changes|harm/`、`train_trigger_c1/` | 行为特征门控的 OOF/report（21 维） |
| `_archive_early_gates/` | 早期重复/旧命名的 train_gate_*（c2 / c2chg / c2harm / pilot / 4b / tianxi） |

## 7. 队列 / 中间件（`runs/*.jsonl` 及子目录）

- `_probe4b_queue.jsonl`（重建：c1 600 + c2 600 = 1200 行）
- `_queue_c1_4bwrong.jsonl`（194，答案可见版）、`_queue_c1_4bwrong_chainonly.jsonl`（120，120 字）
- `_queue_c1_chainonly_{300,600,1000,2000,4000}.jsonl`
- `_real_queue_c2.jsonl`（首题试跑）

## 8. 归档 / 前作（不参与新结论，只留档）

- `_real_c1_1/`、`_real_c2_1/`：首题真跑试点
- `v2/ v3-full-*/ v4-250/ v4b-50/ v6-r2/ v7-*/ v9_conductor/ v10/`：早期版本实验（前作/旧结构）
- `stratum/`、`kimi120/`、`icc-probe/`、`local4b/`、`baseline4b/`、`p0-smoke-*/`、`real-*` 等：早期探针
- `runs/*.json`（v3_analysis、v7_analysis、sprt_sim…）：早期分析小件

## 9. 可复现入口（脚本在 `scripts/`、`exp/`）

- 主实验：`exp/run/run_arm.py`
- 主分析：`scripts/analyze_all.py`（bootstrap + robustness + 汇总）
- 策略/门控评估：`exp/analyze/gate_eval.py`
- 数据修正：`exp/eval/rejudge_answer_type.py`
- 门控特征：`scripts/make_gate_features.py`
- 4b/云探针：`scripts/probe4b_*.py`、`scripts/probe_cloud_*.py`
- 链长/跨厂商：`scripts/make_chainonly_queues.py`、`scripts/ingest_tianxi_chain.py`
- 测试：`tests/run_all_offline.py`（90 个 test_*，当前 failed=0）
## 10. 版权与引用（做题记录）

- 本目录下的运行记录（`runs/`）里的**题目文本、选项与 gold 来自各公开数据集**，版权与许可归原数据集所有：出处、论文引用与用量见 [`data/SOURCES.md`](../data/SOURCES.md)。
- 本仓库只保留评测所需的题面/选项/答案字段与运行记录，**不改变原数据集的许可**；再分发或引用这些题面时，请遵守原数据集许可条款并引用原论文（并与 `CITATION.cff` 一并引用）。
- 外部大件（`data/raw/`、`models/`、`data/hiddenpathqa/`、`data/ext/`、`data/bank_index.json`）不入库，按 `data/SOURCES.md` 自行下载。