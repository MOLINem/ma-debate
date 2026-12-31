# ma-debate

[![ci](https://github.com/MOLINem/ma-debate/actions/workflows/ci.yml/badge.svg)](https://github.com/MOLINem/ma-debate/actions/workflows/ci.yml)
[![license: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![python](https://img.shields.io/badge/python-3.10%2B-blue.svg)](requirements.txt)

同源、同题预算口径的**多智能体辩论（MAD）**评测套件：600 题配对 + 预注册 TOST 判定 + 门控信号全表 + 4b 错误三分 + 跨厂商链迁移。

> **一句话结论**：同源、同题预算、一次互看（M=4, R=2）相对 8 次自洽采样，
> Δ = −0.17pt，95% CI [−2.67, +2.33]，**TOST 判定等效**（δ=3pt）：
> 辩论改变了 32.5% 的答案，却只改变了 9.5% 的正确性；全量辩论（C2）每题 wtok 反而**少 23.6%**（3847 vs 5035），换 0 收益。

## 结果速查

**A. 主判定（600 题配对，四源各 150；seed 20261228）**

| | C1 自洽 8 票 | C2 M=4, R=2 |
|---|---|---|
| acc | .6967 | .6950 |
| none | 101 | 92 |
| tie | 11.2% | 10.7% |
| 平均 wtok/题 | 5035 | 3847 |

Δ = −0.17pt，bootstrap 95% CI [−2.67, +2.33]，McNemar p=1 → **等效**（CI 全落 ±3pt 内）。
等预算判据 `|cost 差| × 7.2 ≤ ¥0.05`：595/600 有记账成本字段（最大差 ¥0.0106）、缺 5 条按 0 计入 → 600/600 **判据通过**。**注意该判据阈值（¥0.05）相对单题记账成本（约 ¥0.001）很松，不等于两臂实际用量相等**：实际 wtok 均 **5035（C1）vs 3847（C2）**，C2 少 23.6%。不一致对 57（29/28）。

**B. 边界（值不值得辩）**

| 量 | 值 |
|---|---|
| oracle（C1 错→C2） | +4.67pt（上限） |
| 打平线 precision | ≥ 31% |
| 行为门控（21 维，OOF AUC .82） | τ=.4 → **+2.17pt** CI[0.33,4.17] p=.035 |
| 早停（一致度 .5 停，2.5 票） | acc .7033，省 64.7% token |
| 条件性 | C1 错 182 题→救回 15.4%；C1 对 418 题→带偏 6.9% |

**C. 门控信号（全部 OOF，对 y = C1 错）**

| 信号 | AUC |
|---|---|
| 云 logprob（T=1.0，100 题） | **.828** |
| C1 采样行为（21 维） | **.82**（7 维 .787） |
| 语义熵 / maxshare | .703 / .734 |
| 题面文本 tfidf / charcnn / attn | .618 / .607 / .555 |
| 4b 三信号 consensus / confnum / reflect | .568 / .607 / .487 |
| 云 need_debate 二值 | .512 |

→ 题面看不出来、模型自报也问不出来；只有**模型自己的采样行为**有信号。

**D. 新池：4b 在 3,378 题上的准确率与错误成因**

- 新池 5,630（A 3378 / B 1126 / C 1126，10 个公开数据集）；4b 全量 **44.5%**、可判 **48.8%**
- 错题人工三分（268 题）：**不会 91.4%**｜topk 6.3%｜判分 2.2%
- 高温 pass@k（T=0.9, k=8，725 道数值错题）：**5.9%**；温度阶梯后**可复现 3.9%、强 1.9%**
- 给中间值的 step-hint：4.0% vs 对照 4.0%（无差别）
- kNN 题面距离 AUC .738 / 同源 .752 / Mantel .127（p=.002）；文本聚类退化（sil .029）

**E. 同源盲区与跨厂商**

- C1 错时 C2 也错 **85%**（154/182）；15 题单模型 5 次复检 **11/15 五次全错**（厂商盲区）
- 链长曲线（120 题）：120 字 21.7% → 1000 字 59.2% → 4000 字 97.5%；答案可见 100%
- 同一 1000 字要点换厂商：4b **59.2%** vs 异质云 AI **98.3%**（其 solo 95.0%）

完整表在 [`runs/analysis/RESULTS_TABLE.md`](runs/analysis/RESULTS_TABLE.md)、[`runs/analysis/SUMMARY.md`](runs/analysis/SUMMARY.md)；
数据目录索引在 [`runs/README.md`](runs/README.md)。

## 仓库结构

```
core/        判定口径与公共件：judge/verdict/budget/probe/personas/boolean …
exp/         实验：run/run_arm.py（主实验）、build/（造集/门控）、analyze/（评估）、eval/（重判）
scripts/     采集与评估脚本：probe4b_*、probe_cloud_*、make_*、screen_*、preflight、analyze_all …
data/        questions.jsonl（2947 题）、sets/（arm600/rep400/sealed、new_pool_5600）、raw/（需下载）
runs/        全部运行归档：arm600-c1-k8 / arm600-c2-k8（主实验）、probe4b_*、gate_*、analysis/ …
docs/        PREREG.md（预注册 §1–§18）、CURRENT_SPEC.md、METRICS.md、CHANGELOG.md（C-130 等）
tests/       离线测试：run_all_offline.py（90 个 test_*，无需 API/GPU）
```

## 快速开始

**离线（不需要 API、不需要 GPU）**

```bash
pip install -r requirements.txt
python tests/run_all_offline.py      # 95 个离线测试
python scripts/preflight.py           # CI 预检（BOM/CRLF/悬空路径）
```

**看结果**（不调模型）

```bash
python scripts/analyze_all.py --c1 runs/arm600-c1-k8 --c2 runs/arm600-c2-k8   # 主判定/稳健性/汇总
python exp/analyze/gate_eval.py       # 门控阈值表（跑过的话产物在 runs/analysis/）
python exp/analyze/rejudge_newpool.py # 4b 新池结果：text 放宽重判 + 全量/可判 acc
```

**跑主实验（需要 `MA_KEY_DEEPSEEK`）**

```bash
python exp/run/run_arm.py --arm c1 --set data/sets/arm600.json --k 8
python exp/run/run_arm.py --arm c2 --set data/sets/arm600.json --m 4 --rounds 2
```

**4b 本地**（Ollama，`qwen3-vl:4b-instruct-q4_K_M`，免费）

```bash
python scripts/probe4b_newpool.py --split a           # 新池 A 的准确率
python scripts/probe4b_topk_sampling.py               # 高温 pass@k（② 检验）
python scripts/probe4b_temp_ladder.py                 # 温度阶梯
python scripts/probe4b_step_hint.py                   # 给中间值（带 --control）
python exp/analyze/train_type_mlp.py                  # 类型 MLP（17 条 topk → 同类候选）
```

## 口径要点（详见 `docs/PREREG.md`）

- `wtok = in_tokens + 2 × out_tokens`；等预算判据按题配对，`|cost(C1)−cost(C2)| × 7.2 ≤ ¥0.05`（**判据通过 ≠ 实际 wtok 相等**：实测 C1 3,021,138 / C2 2,308,393 → C2 少 23.6%）
- **主判定**：δ = 3pt 两侧对称；CI 全在 +δ 上 → C2 胜；全在 −δ 下 → C1 胜；全在 ±δ 内 → **TOST 等效**
- 不可判（None）按 ITT 记 0；平票按出现顺序归并取最早者
- 思考条件：`answer_mode` / `max_tokens` / `thinking` 三个旋钮一致才可比（§18）
- 数据修正 C-130：27 条 theoremqa 布尔题 answer_type 改 text + 布尔归一，离线重判

## 局限

- 单模型（deepseek-flash）、单语言、单模板、单结构（M=4, R=2），600 题，MDE 3.53 > δ=3
- 门控 +2.17pt 是 in-sample OOF（无独立复验）；rep400 未跑
- 异质辩论只有旧框架小样本（E3 n=120、φ 跨厂商 n=23）；等强异质辩论未做
- 4b 的 ② 只做了数值题（choice 未做 pass@k）；step-hint 的中间值抽取质量参差
- 「等预算」口径：判据通过但阈值过松（单题成本 ~¥0.001），两臂实际 wtok 不等（C2 少 23.6%）；旧 `gate_eval.py` 的 token 公式是加法（all-C2 算成 +76.4%），应为替换口径（−23.6%）——见 `docs/CALIBRATION_2026-12-31.md`

## 数据来源与引用

题目来自 10 个公开数据集（mmlupro / cmmlu / bbh / agieval / math / olympiadbench / logiqa / gsm8k / gpqa / aime）与旧池 4 源
（ceval / mmlupro / math500 / theoremqa）。**出处、论文引用与用量见 [`data/SOURCES.md`](data/SOURCES.md)**；
请与 `CITATION.cff` 一并引用原数据集。

## 许可 / 引用

MIT（见 `LICENSE`）。第三方数据集版权与引用见 [`NOTICE`](NOTICE) 与 [`data/SOURCES.md`](data/SOURCES.md)；引用格式见 `CITATION.cff`。