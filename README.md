# ma-debate

[![ci](https://github.com/USER/ma-debate/actions/workflows/ci.yml/badge.svg)](https://github.com/USER/ma-debate/actions/workflows/ci.yml)
[![license: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![python](https://img.shields.io/badge/python-3.10%2B-blue.svg)](requirements.txt)

> 徽章里的 `USER` 换成你的 GitHub 用户名。

五个版本的多智能体推理系统。**结论是否定的**，但我把它测清楚了，还顺手做出了一套审计方法。

---

## 三种结构，三种结果

```mermaid
flowchart LR
    subgraph A["多判据 → 分工 + 代码汇总"]
        A1["主控分解"] --> A2["四门独立判定<br/>每门 3 次自洽"] --> A3["代码求和"] --> A4["S = 3 ✓"]
    end
    subgraph B["长算术链 → 规则直编"]
        B1["LLM 出结构化算式"] --> B2["代码 eval"] --> B3["V = 31 ✓"]
    end
    subgraph C["串行派生 → 草稿 + 分域校验"]
        C1["草稿"] --> C2["各域专家只审自己那段"] --> C3["合并修正"] --> C4["35.41 → 5.11 ✓"]
    end
    subgraph D["全员解整题 + 投票"]
        D1["每人解整题"] --> D2["多数投票"] --> D3["19 ✗ 正确答案 17"]
    end
```

## 结论先行

![results overview](docs/figs/results_overview.png)


| 结构 | 适用题型 | 实测 |
|---|---|---|
| 分解 → 分域校验 → 合并 | 串行派生链（每步依赖上步） | 抓出遗漏项，偏差从 35.4 修正到 **5.11** |
| 分工 + 代码合成 | N 个独立判据，各自比阈值 | 四判据题 **3/3 稳定正确** |
| 规则直编 + 代码执行 | 一条长算术链 | **3/3** |
| 全员解整题 + 投票 | —— | **失败**。同一道题输出错误 |

等成本口径下（加权 token 相等），多学科覆盖相对单模型：

```
n = 230，Δ = +2.6pt
同邻域层  162 题  0.7407 → 0.7654   12 个不一致对   符号检验 p = 0.194
跨领域层   68 题  0.9412 → 0.9706    2 个不一致对   p = 0.250
```

**都不显著。** 统计功效不够：要 611 题才有 80% 功效，我跑到了 230 题，花了 ¥21.34。

---

## 为什么值得看

**1. 69 条实验记录，含 5 次自我推翻**

`docs/CHANGELOG.md` 里记着每一次发现自己错了。比如 C-043：15 项设计规格逐条核对代码，发现其中 **8 项从未进入执行路径**——包括"辩论轮数恒为 1"，也就是辩论根本没发生过。在修好它之前，所有关于辩论的结论都建立在一个错误前提上。

**2. 一次公平性修正把效应砍掉了 90%**

同一批数据，只改评测口径：

| 设定 | 单模型 | 多智能体 | 差距 |
|---|---|---|---|
| 单模型限 12 token，两臂抽取规则还不一致 | 0.550 | 0.850 | **30pt** |
| 统一抽取规则 | 0.650 | 0.850 | 20pt |
| 给单模型同等推理预算 | 0.750 | 0.850 | 10pt |
| 正式口径（n=230） | 0.800 | 0.826 | **+2.6pt** |

每修一处不公平，差距掉一半。我把这个写进了 C-072。

**3. 600 条人工标注**

`data/needed_doors*.jsonl`：每道题标了「表面属于哪个学科」和「实际需要哪些学科」，188 条两者不一致。这是判断覆盖机制有没有工作对象的唯一依据，我在别的仓库里没见过。

**4. 一套审计方法，和智能体数量无关**

承重判据只有一条：**去掉它，终值变不变**。配套五类分栏和三类强制校验。`python demo.py` 就是它的 10 条不变式自检，纯离线，秒级。

---

## 快速开始

**离线（不需要 API，不需要 GPU）**

```bash
pip install -r requirements.txt
python demo.py
```

预期输出：

```
  PASS  ① 步骤解析
  ...
  结果: 10/10 通过
```

**重建论文里的全部表格（离线，读仓库内的归档结果）**

```bash
python exp/repro.py tables
```

七张表（分层主实验、公平性衰减、消融、级联、SPRT、需求分布、门控）全部由 `runs/` 和 `data/` 里的归档文件重建，**不调用任何模型**。

**在线（四判据题端到端）**

```bash
export MA_KEY_DEEPSEEK=sk-...     # Windows: set MA_KEY_DEEPSEEK=sk-...
python exp/repro.py gates4
```

预期输出：

```
G1 [传热学]     三次=[True,  True,  True]  -> True
G2 [分析化学]   三次=[True,  True,  True]  -> True
G3 [数理统计]   三次=[False, False, False] -> False
G4 [生物制品稳定性] 三次=[True, True, True] -> True
S = sum(true) = 3
```

四个判据里三个成立，t 检验那个不成立。

**这个 demo 只是流水线的判定层。** 它做了两件事：每门 3 次独立采样取多数，算术与汇总交给代码。它**没有**复刻主控分解、学科路由、依赖闭合——那部分在 `exp/eval/v9_conductor.py`，需要额外下载嵌入模型才能跑。

说清楚为什么它稳：**不是模型不出错，是我先要求它分步列出中间量，再让它判**。第一版我把"分步"删了，四门里 G4 直接答 false（T* 实际是 283.28 K ≥ 278.15）。加上分步要求后才对。这条经验来自论文第 6 章。

**下载外部数据**

```bash
python scripts/download_data.py --list
python scripts/download_data.py --all          # 或 --only supergpqa bge-small-zh
```

默认走 hf-mirror。C-Eval 与 MATH-500 需自行获取，本仓库只提交了 600 条标注。

---

## 什么时候该用哪种结构

这是整个项目最有用的一张表。

| 题型特征 | 用这个 | 为什么 |
|---|---|---|
| N 个独立判据，各自比阈值后汇总 | 分解 + 分工 + 代码合成 | 判据互不依赖，可以并行判定，汇总交给代码 |
| 一条长算术链 | 规则直编 + 代码执行 | 拆成多门反而增加出错面。实测：分解版得 6，直编得 31 |
| 串行派生，每步依赖上一步 | 草稿 → 分域校验 → 合并 | 先出连贯草稿，各域专家只审自己那段。实测把 35.41 救回 5.11 |
| 全员解整题再投票 | **别用** | 三人会犯同向的错，投票救不回来 |

---

## 一个定量判据

覆盖是否值得，取决于三个可测的量：

```
N_eff(n, φ) = n / (1 + (n-1)φ)

覆盖有效 ⟺ k/(1+(k-1)φ_cross) > B/(1+(B-1)φ_same)
```

代入实测（B=3.8, k=3, φ_cross=0.38, φ_same=0.60）：

```
自洽采样 = 3.8/(1+2.8×0.60) = 1.418
覆盖     = 3  /(1+2  ×0.38) = 1.705      优势 1.202×
```

临界点 **φ_same* = 0.439**。模型自身的错误相关性一旦降到 0.44 以下，覆盖就失效。这解释了为什么"模型越强，多智能体越没用"。

---

## 仓库结构

```
core/               18 个模块：路由、池、代价、判定、SPRT、路径解析
exp/run/            v7 / v8 / v9 / v10 / v9d 五个版本
exp/eval/           分层实验、门控训练、级联分解
exp/test/           架构不变式自检
exp/repro.py        统一复现入口（tables / selftest / gates4）
data/               600 条 needed_doors 标注
runs/               真实运行日志 + 归档结果（论文表格的数据源）
docs/CHANGELOG.md   72 条实验记录（含 5 次自我推翻）
docs/thesis/        论文初稿（docx + pdf）
docs/figs/          配图与生成脚本
tests/              离线测试 6 项
scripts/            repro.sh / repro.ps1 / download_data.py
demo.py             离线自检 + 四判据端到端
```

---

## 方法在别人代码上的验证

我不只在自己做过的题上用了这套审计。用它审了 **ToT 官方实现**的一个配置：

`scripts/text/bfs.sh` 用的是 `--n_select_sample 1`。按 `bfs.py::solve()` 的循环，
每步展开 5 个候选、5 票排序、只留 1 个 —— **节点数序列是 [1, 1, 1]，树从未分叉**。

也就是说这个配置下，ToT 等价于「两步 best-of-5」，与 CoT 的差别在候选数和评分，不在搜索。

这条可复现：`python exp/eval/audit_tot_sim.py`

> 这是**配置后果**，不是方法错误。`n_select_sample>1` 就分叉了。
> 完整审计（含两条其他发现与限制说明）见 [docs/AUDIT_external_tot.md](docs/AUDIT_external_tot.md)。

---

## 局限

- **统计功效不足**：需 611 题，实做 230 题。所有差异都应视为探索性证据。
- **学科池只有 85 个一级学科**："热力学"这类细粒度学科不在池中，属于目录缺口，扩候选池补不了。
- **跨源泛化差**：门控从 math500 迁到 ceval，top-3 召回从 0.967 掉到 0.574。
- **分解依赖单次 LLM 调用**：同一道题两次分解可能不同。我用了冻结机制缓解，但这意味着结论部分依赖于某一次特定分解。

---

## 需要自己下载的数据

以下不进仓库（体积原因）：

| 数据 | 大小 | 来源 |
|---|---|---|
| C-Eval | 自行下载 | `ceval` |
| MATH-500 | 自行下载 | `HuggingFaceH4/MATH-500` |
| SuperGPQA | 24 MB | `m-a-p/SuperGPQA` |
| 嵌入模型 BGE-small-zh | ~100 MB | `BAAI/bge-small-zh-v1.5` |

---

## 许可

MIT。见 [LICENSE](LICENSE)。

## 引用

```bibtex
@misc{ma_debate_2025,
  title  = {Boundary Conditions of Multi-Discipline Coverage in Multi-Agent Reasoning},
  author = {<your name>},
  year   = {2025},
  note   = {Undergraduate thesis, source code and experiment logs}
}
```





