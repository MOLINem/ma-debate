# RUNBOOK —— 最短跑法

> 在 `G:\ma-debate` 下执行。云端两臂 + 本地 4b/35b/异质云AI **你跑**；分析全离线。

## 最简：一条命令（PowerShell）

```powershell
$env:MA_KEY_DEEPSEEK = "sk-..."
.\\scripts\\run_all.ps1
```

> 加 `-SkipProbe` 只跑云端两臂 + 离线分析；加 `-Limit 50` 冒烟；加 `-Tier2Endpoint http://<wsl>:11434` 才跑 35b。
> key 只放环境变量，不写进任何文件。

## 或者：5 条命令

```bash
# 1) 云端两臂（断了重跑同一条即可续跑）
python exp/run/run_arm.py --arm c1 --budget 8 --out runs/arm600-c1-k8
python exp/run/run_arm.py --arm c2 --budget 8 --out runs/arm600-c2-k8

# 2) 建 4b 队列（两个臂各一次，追加到同一文件）
python scripts/make_probe_queue.py --run runs/arm600-c1-k8 --out runs/_probe4b_queue.jsonl --arm c1
python scripts/make_probe_queue.py --run runs/arm600-c2-k8 --out runs/_probe4b_queue.jsonl --arm c2

# 3) 4b 旁路（可加 --limit 50 分批；断了重跑自动续）
python scripts/probe4b.py --queue runs/_probe4b_queue.jsonl --out runs/probe4b/results.jsonl \
  --model qwen3-vl:4b-instruct --endpoint http://127.0.0.1:11434

# 4) 一键分析（审计+判定+稳健性+旁路+敏感性；全离线）
python scripts/analyze_all.py --c1 runs/arm600-c1-k8 --c2 runs/arm600-c2-k8

# 5) 有离谱的题时，单题溯源
python exp/eval/trace_anomaly.py --qid "<qid>" --runs runs/arm600-c1-k8 runs/arm600-c2-k8
```

## 可选（需要时再跑）

```bash
# 4b 基准（solo 单跑，不依赖任何云端 run；给 q4b_solo_ok 用；本地、不花钱）
python scripts/run_4b_baseline.py --model qwen3-vl:4b-instruct-q4_K_M \
  --endpoint http://127.0.0.1:11434 --out runs/baseline4b/results.jsonl
# 分批 / 冒烟 / 不联网自检（查 prompt 与 30k 上下文守卫）
python scripts/run_4b_baseline.py --limit 50 --offset 0
python scripts/run_4b_baseline.py --dry-run --limit 30

# 35b：只跑 4b「solo 错 且 after 也错」的子集
python exp/eval/tier2_select.py --queue runs/_probe4b_queue.jsonl \
  --results runs/probe4b/results.jsonl --out runs/_tier2_queue.jsonl
python scripts/probe4b.py --queue runs/_tier2_queue.jsonl --out runs/probe4b/results.jsonl \
  --model qwen3-35b-a3b --endpoint http://<wsl地址>:11434

# 异质云AI（只记录，不上表；进 .gitignore）
python scripts/probe4b.py --queue runs/_probe4b_queue.jsonl --out runs/probe_tianxi/results.jsonl \
  --model tianxi --endpoint <入口>

# 冒烟（不花钱、不写正式目录）
python exp/run/run_arm.py --arm c1 --budget 8 --dry-run --limit 3 --out runs/_smoke
```

## 脚本一览（都在 `scripts/` 或 `exp/`）

| 脚本 | 一句话 |
|---|---|
| `exp/run/run_arm.py` | 跑 C1 / C2（`--arm c1|c2`，可 `--dry-run` / `--limit` / `--offset`） |
| `scripts/make_probe_queue.py` | 从 run 产物建旁路队列 + 300 字摘要 |
| `scripts/probe4b.py` | 旁路 worker（4b / 35b / 异质云AI共用；JSON 强制 + 断点续跑） |
| `scripts/run_4b_baseline.py` | 4b solo 基准（不依赖云端 run；显式 num_ctx + 上下文守卫 + 断点续跑） |
| `exp/eval/tier2_select.py` | 挑二级子集给 35b |
| `scripts/analyze_all.py` | **一键分析**，输出 `runs/analysis/*.json` |
| `exp/analyze/bootstrap_ci.py` | 主判定：Δ + bootstrap CI + McNemar + TOST |
| `exp/analyze/robustness.py` | 稳健性 R0–R7 + gate |
| `exp/analyze/probe_report.py` | 旁路汇总 `table.csv`（剔 tianxi）+ `metrics.json` |
| `exp/analyze/sensitivity.py` | 分层敏感性 |
| `exp/eval/audit_new_runs.py` | 体检（超支/轮数/M 分布/一致率） |
| `exp/eval/trace_anomaly.py` | 单题溯源卡片 |
| `exp/build/make_arm_set.py` | 抽 600/400/965（已跑完，不用再跑） |

## 三条不能碰

- `--budget 8` 是主检验；k=1/4 只画曲线。
- 别改 `core/personas.py` 槽位表、`core/budget.py` 的 440、`docs/PREREG.md`——改了就是换口径。
- 链条落 `runs/<run>/chains/`，丢了没法溯源。
## 产物长什么样（按题分开）

```
runs/arm600-c2-k8/
├─ per_q/<qid_冒号换下划线>/         ← 一题一个文件夹，点进去就是这个题的全部东西
│   ├─ question.json     题面/选项/gold/渲染后的完整 prompt
│   ├─ result.json       终答/判对错/tie/wtok
│   ├─ rounds.json       每轮各成员立场
│   ├─ samples.json      逐样本（slot/persona/temp/raw/extracted/ok）
│   ├─ tie.json          平票明细（仅平票题有）
│   └─ chains/<call_id>.json   每次调用的 prompt + text 全文（一调用一文件）
├─ rounds.jsonl / samples.jsonl / ties.jsonl / questions.jsonl   ← 聚合索引（脚本读这个）
└─ meta.json
```

一句话：**想人工看某题 → 进 `per_q/<qid>/`；脚本跑分析 → 用根下 `*.jsonl`。**