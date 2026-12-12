# 承重环节审计 · 外部案例

**对象**：`princeton-nlp/tree-of-thought-llm`（ToT 官方实现，ICLR 2023）
**审的对象**：`scripts/text/bfs.sh` 对应的文本生成链路
**方法**：承重判据（去掉它，终值变不变）+ 五类分栏 + 成对不可分检查
**限制**：**纯静态审计，未运行其代码**。结论基于源码与脚本参数，未经实验验证。

---

## 一、被审链路（源码事实）

`src/tot/tasks/text.py`：`self.steps = 2`，`self.stops = ['\nPassage:\n', None]`

`scripts/text/bfs.sh`：
```
--method_generate sample  --n_generate_sample 5
--method_evaluate vote    --n_evaluate_sample 5
--method_select   greedy  --n_select_sample   1
--prompt_sample   cot
```

`src/tot/methods/bfs.py::solve()` 每步做三件事：

```
generate : 对 ys 中每个 y，调 gpt(n=5) 得 5 个续写     → 候选
evaluate : get_votes(...) 调 gpt(n=5) 得 5 票，聚合成 values
select   : greedy 取 values 最大的 n_select_sample 个
```

---

## 二、五类分栏

| 环节 | 去掉后 | 类型 | 判定依据 |
|---|---|---|---|
| **generate（n=5）** | 只有 1 个候选 → 退化为单次 CoT | **承重型** | 候选数 5→1 |
| **evaluate（vote，n=5）** | `values` 未定义；若令其全等，greedy 在 ties 下取 id 最小 | **承重型** | 决定 5 选 1 的排序 |
| **select（greedy，n_select=1）** | 与 evaluate **成对不可分**：没有 select 无法定义输出，没有 evaluate 则 select 无排序 | **成对承重** | 需合并为一个自由度 |
| **steps=2 外层循环** | 只剩第 0 步（只出 plan，不写 passage） | **承重型** | 输出从"完整 passage"变成"只有 plan" |
| **树搜索结构（BFS/DFS）** | **无变化** | **不承重型** | 见下 |
| `n_evaluate_sample=5` 的"5 票" | 降到 1 票 | **降噪型** | 只改投票方差，不改链路结构 |

---

## 三、核心发现 1：`n_select_sample=1` 使树搜索不承重

第 0 步后 `ys` 只剩 **1 个**元素。第 1 步对这 1 个元素再展开 5 个、再选 1 个。

**所以每两步之间节点数恒为 1，"树"从未分叉。**

BFS 在 `n_select_sample=1` 下的行为等价于一条线性链（最新快照 `src/tot/methods/` 只剩 `bfs.py`，
DFS 只存在于 crosswords 的 notebook `scripts/crosswords/search_crosswords-dfs.ipynb`，
因此“DFS 同样退化”这一说法对最新版没有可执行代码路径，只能算旧版推断）：

```
y0=[] → 5 候选 → 5 票 → 取 1 → 5 候选 → 5 票 → 取 1 → 输出
```

即 **两步 best-of-5，每步用 5 票评分**，而不是树搜索。

**这条不是"实现错了"，是配置决定的**：`scripts/text/bfs.sh` 就是 `n_select_sample 1`。
所以在这个脚本下，**ToT 相对 CoT 的全部增益只能来自"多候选 + 评分选择"，与"搜索"无关。**

> 这对我的项目直接相关：我的 C-039 结论是"覆盖的负价值主要是投票规则的产物"。
> 这里是同一类现象——**宣称的机制（树搜索）不承重，真正的机制（best-of-N + 评分）承重**。

---

## 四、核心发现 2：一条静默降级路径

`text.py::vote_outputs_unwrap()`：

```python
pattern = r".*best choice is .*(\d+).*"
match = re.match(pattern, vote_output, re.DOTALL)
if match:
    vote = int(match.groups()[0]) - 1
    if vote in range(n_candidates):
        vote_results[vote] += 1
else:
    print(f'vote no match: {[vote_output]}')   # 只打印，不计数
```

**解析失败时该票被直接丢弃，不报错、不重试。**

若 5 票全部解析失败，`vote_results` 全为 0。此时 `greedy` 的 `sorted(ids, key=lambda x: values[x], reverse=True)` 在**全相等时按 id 升序**，于是**永远选第一个候选**。

**后果**：评分环节静默退化为"取第一个样本"，而日志里只有一行 `vote no match`。
这类降级无法从最终准确率上分辨——**它会让 evaluate 这个承重环在某些题上实际不起作用，但统计上被平均掉。**

---

## 五、核心发现 3：生成与评分用的不是同一个模型

`text.py::test_output()`：
```python
score_outputs = gpt(prompt, n=5, model='gpt-4')   # 硬编码
```
`bfs.py::solve()`：
```python
gpt = partial(gpt, model=args.backend, ...)       # 跟随命令行
```

**生成用 `args.backend`，最终连贯性评分硬编码 `gpt-4`。**

这不是 bug（用更强模型打分是常见做法），但它意味着：
- **报告里的 "coherence" 分数不能归因于被评测模型自身**
- 若 args.backend 也是 gpt-4，则评分器与生成器同源，**存在自我偏好**

---

## 六、一处潜在 bug（在主脚本下不触发）

`bfs.py::get_values()`：
```python
if y in local_value_cache:   # avoid duplicate candidates
    value = 0
```
**重复候选被赋 0，而不是复用缓存值。** 于是"重复出现的好候选"会被压到最低分。

但主脚本用 `--method_evaluate vote`，走的是 `get_votes()`，不经过这里。
**该 bug 只在 `--method_evaluate value` 分支触发**——即 24 点游戏那类任务。属未验证分支。

---

## 七、成本结构

| 环节 | 每步 API 调用 | 每步 completion 数 |
|---|---|---|
| generate（n=5） | 1 | 5 |
| evaluate（n=5） | 1 | 5 |
| **合计** | **2** | **10** |

`steps=2` ⇒ 每题 **4 次调用 / 20 个 completion**。
对比单次 CoT（1 次调用 / 1 个 completion）：**20 倍 completion 成本**。
其脚本注释自述 `$0.3 per line → $30 for 100 lines`，与量级一致。

---

## 八、审计结论

| 项 | 结果 |
|---|---|
| 承重环数 | **2 个**（generate 的候选数、evaluate 的排序） |
| 成对不可分 | **1 对**（evaluate + select） |
| **宣称承重但实际不承重** | **树搜索结构**（被 `n_select_sample=1` 消解） |
| 静默降级路径 | **1 条**（vote 解析失败 → 全 0 → 取第一个） |
| 模型不一致 | **1 处**（评分硬编码 gpt-4） |
| 潜在 bug（未触发分支） | **1 处**（重复候选置 0） |

**方法可用性判断**：这套审计**不需要运行代码**就能给出结构性结论，且结论是可被源码复核的。它在别人的仓库上确实产出了非平凡发现（发现 1 与 2）。

**但必须承认**：发现 3、6 可能已被原作者知晓或在论文附录说明；发现 1 的"树不承重"是配置后果，不代表 ToT 方法本身无价值——**换 `n_select_sample>1` 就分叉了**。这一点必须写清楚，否则就是我在做同样的事：用配置的特殊性去否定方法。

---

## 九、对本次开源决策的意义

**支持开源**：审计方法在外部代码上跑通了，产出可复核，不是自用工具。

**但不能吹**：单案例、静态审计、未跑实验、可能复现已知事实。

---

## 十、发现 1 的验证（mock 复刻，未调 API）

`exp/eval/audit_tot_sim.py` 直接复刻 `bfs.py::solve()` 的循环结构，用 mock 模型跑：

| 配置 | 各步后节点数 | 最大同时存活 | 分叉？ | completions |
|---|---|---|---|---|
| **`n_select_sample=1`（`bfs.sh` 实际值）** | **[1, 1, 1]** | **1** | **否** | 20 |
| `n_select_sample=3`（对照） | [1, 3, 3] | 3 | 是 | 30 |

**结论：在官方 `bfs.sh` 的参数下，BFS 的节点数恒为 1，树从未分叉。**
等价形式是「两步 best-of-5，每步用 5 票排序」，与 CoT 的差别只在候选数与评分，不在搜索。

**这一点现在是可复现的**：任何人跑 `python exp/eval/audit_tot_sim.py` 都能得到同样的节点序列。

### 必须同时说明的反面
- **这是配置后果，不是方法错误**。`n_select_sample>1` 就分叉了。
- 作者可能已在论文附录讨论"ToT 退化为 best-of-N"的情形；我没有核对。
- 我只审了 `scripts/text/`，没审 24 点游戏与填字任务（那两个用 `propose` 分支，结构不同）。

**所以这条发现的正确表述是**：*在官方文本生成脚本的默认参数下，被宣称的"树搜索"不承重*，而不是"ToT 没有树搜索"。
