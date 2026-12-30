# 数据来源与引用（Data Sources）

本仓库使用两类题目：**旧池 600**（`data/sets/arm600.json`）与 **新池 5,630**（`data/sets/new_pool_5600.jsonl`）。
题目文本与 gold 来自下列公开数据集，**请按其原始许可引用**；本仓库只保留评测所需的题面/选项/答案字段。

## 新池（10 源）

| 源（`source`） | 数据集 | 出处（引用） | 规模 | 本仓库用量 |
|---|---|---|---|---|
| `mmlupro` | MMLU-Pro | Wang et al. 2024, *MMLU-Pro: A More Robust and Challenging Multi-Task Language Understanding Benchmark*; HuggingFace `TIGER-Lab/MMLU-Pro` | 12,032 test | 11,943（去重后） |
| `cmmlu` | CMMLU | Li et al. 2023, *CMMLU: Measuring massive multitask language understanding in Chinese*; HuggingFace `haonan-li/cmmlu` | 11,582 test + 335 dev | 11,874 |
| `bbh` | BIG-Bench Hard | Suzgun et al. 2022, *Challenging BIG-Bench Tasks and Whether Chain-of-Thought Can Solve Them*; HuggingFace `lukaemon/bbh` | 6,511 | 6,507 |
| `agieval` | AGIEval | Zhong et al. 2023, *AGIEval: A Human-Centric Benchmark for Evaluating Foundation Models*; HuggingFace `BAAI/AGIEval` | 8,269 | 4,346 choice + 2,033 multi + 116 text |
| `math` | MATH (test) | Hendrycks et al. 2021, *Measuring Mathematical Problem Solving With the MATH Dataset*; HuggingFace `hendrycks/competition_math` | 5,000 test | 5,000（与旧池去重后 3,598） |
| `olympiadbench` | OlympiadBench | He et al. 2024, *OlympiadBench: A Challenging Benchmark for Promoting AGI with Olympiad-Level Bilingual Multimodal Scientific Problems*; HuggingFace `Hothan/OlympiadBench` | 2,673 | 2,672 |
| `logiqa-en` / `logiqa-zh` | LogiQA | Liu et al. 2020, *LogiQA: A Challenge Dataset for Machine Reading Comprehension with Logical Reasoning* | 651 + 651 | 651 + 651 |
| `gsm8k` | GSM8K (test) | Cobbe et al. 2021, *Training Verifiers to Solve Math Word Problems*; HuggingFace `openai/gsm8k` | 1,319 test | 1,319 |
| `gpqa` | GPQA (main) | Rein et al. 2023, *GPQA: A Graduate-Level Google-Proof Q&A Benchmark*; HuggingFace `Idavidrein/gpqa` | 448 main | 448 |
| `aime` | AIME | American Invitational Mathematics Examination（AoPS 归档） | 30 | 30 |

## 旧池（4 源，`data/questions.jsonl`，2,947 题）

| 源（`source`） | 数据集 | 出处 | 
|---|---|---|
| `ceval` | C-Eval（val） | Huang et al. 2023, *C-Eval: A Multi-Level Multi-Discipline Chinese Evaluation Suite for Foundation Models*；HuggingFace `ceval/ceval-exam` |
| `mmlupro` | MMLU-Pro | 同上 |
| `math500` | MATH-500 | HuggingFace `HuggingFaceH4/MATH-500`（MATH 的子集） |
| `theoremqa` | TheoremQA | Chen et al. 2023, *TheoremQA: A Theorem-driven Question Answering Dataset*；HuggingFace `TIGER-Lab/TheoremQA` |

## 引用要求

- 若你在论文/报告中用到本仓库的评测结果，**请同时引用上表中的原始数据集论文**（与 `CITATION.cff` 一起）；
- 各数据集的**许可条款**以原仓库/数据集卡片为准（多数为 CC BY / MIT / Apache-2.0 / 研究用途）；本仓库不改变其许可；
- 复现步骤：`python scripts/ingest_new_pool.py` → `python scripts/make_new_pool_sets.py`（需要 `data/raw/` 下对应的原始文件，见 `data/raw/` 的 10 个目录）。

## 生成/改动记录

- 入库脚本 `scripts/ingest_new_pool.py`：10 源 → `data/new_pool.jsonl`（47,590 条）；
- 抽样 `scripts/make_new_pool_sets.py`：5,630（A 3378 / B 1126 / C 1126）；选项按 qid 哈希确定性打乱并重算 gold 字母；
- 与旧池去重 1,402 条（math 与 math500 重叠）。