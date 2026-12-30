# 三个口径（冻结 v1.0）

> 这三个口径决定全部数字的合法性。任一漂移 = 换了一个实验，结果不可比。
> 每条都落成可执行代码，见每节末的 `IMPL`。

---

# 口径一：等成本（Equal-Cost）

## 1.1 为什么不能只报调用次数

调用次数不可加：一次 32k 上下文调用 ≈ 60 次短调用。只数次数会让"多轮长上下文"看起来免费。**主口径必须是 token 加权金额。**

## 1.2 成本单位

```
C_unit     = 主模型对同批问题各答一次（贪心）的总成本 / 题数
C_sys      = 该系统跑完整批的全部 LLM 调用成本之和
cost_ratio = C_sys / C_baseline(N*)
```

对外一律报 `C_sys / C_unit` 这个倍数，**不报绝对金额**（价格表会变，倍数不会）。

## 1.3 必须计入的调用（漏一项即作弊）

| 计入 | 说明 |
|---|---|
| 主控路由 | 选 top-K 的那次调用 |
| 全部辩手 | 含被 timeout 截断的（按实际已产出 token） |
| 全部 Judge | 每轮 |
| 干扰项 | 不投票但花了钱 |
| 缺口拉入 | 含被拒的（出了论证才被拒，已花钱） |
| 重试与失败 | 失败也计（真实成本） |
| embedding / 本地模型 | 按**影子价格**（见 1.5） |

## 1.4 等成本对照规则（决定性条款）

基线的 N 不是手挑的，是解出来的：

```
N* = argmin_{N ∈ Z+} | C_baseline(N) − C_sys |
约束：| C_baseline(N*) − C_sys | ≤ 0.05 · C_sys
```

- ±5% 内无整数解 → 放宽至 ±10%，**必须在正文写出实际比值**
- 放宽后仍无解 → 取最接近 N，标 `equal_cost_quality = "approximate"`，该组对比降级附录

> 这是防"等成本"沦为修辞的唯一办法。手挑 N=3 或 N=16，任何结论都能造出来。

## 1.5 本地模型影子价格（防作弊条款）

本地模型边际成本为 0。若按 0 计，"全本地 20 个 Agent"的 `C_sys = 0`，等成本对照直接失效。

冻结规则：

```
shadow_price(local) = 参数规模 ≥ 0.5 × 本地模型参数 的
                      最便宜 API 模型的 input/output 价格
```

影子价格进 `cost_model_version`；首次冻结后不许改，改了即 `cm-2026-02`，旧 run 按旧表重算。

## 1.6 副口径（必须同报，只作辅助）

| 副口径 | 为什么报 |
|---|---|
| 调用次数 `calls_n` | 与文献对齐（多数论文只报这个） |
| 墙钟 `latency_ms` | 同步屏障使墙钟 = max(成员延迟)，与成本不同向 |
| 峰值并发 | 复现性 |

`IMPL: core/cost.py → CostModel, classify_backend(), solve_equal_cost_n()`

---

# 口径二：ρ（判断器相关性）

## 2.1 三个必须区分的量（混用即失效）

| 符号 | 名称 | 定义 | 用途 |
|---|---|---|---|
| `ρ_err` | **错误相关性（主口径）** | 各"源"在**正确性**上的组内相关 ICC | **唯一**进 SPRT 边界膨胀的量 |
| `ρ_agree` | 立场一致性 | 各成员态度标签的一致率 | 仅诊断：区分"都错"与"都没说话" |
| `φ_ij` | 两两错误 φ | 源 i,j 在题上的二列相关 | 仅诊断：相关矩阵热图 |

> `ρ_agree` 高 ≠ `ρ_err` 高。五个 Agent 都说"不确定"时立场完全一致，错误相关性可能很低；五个同源模型会一起自信地答错。**用错量会把结论做反。**

## 2.2 源 / 簇的定义——ρ 的关键

成员不是独立观测。同一 `(vendor, model_family)` 的 Agent 共享错误，必须按簇处理：

```
cluster_id = f"{vendor}:{model_family}"
```

- 同簇内多 Agent（不同提示词/温度/检索）→ **不算异质**
- 跨簇（不同厂商，或本地 vs API）→ 才算异质

## 2.3 主口径估计：ICC(2,1)

矩阵 `Y[n × k]`：n = 题目数，k = **源数**（不是 Agent 数），`Y[q,s] ∈ {0,1}` = 源 s 在题 q 是否正确（正确性由口径三判定）。

双向随机效应、绝对一致性、单测量：

```
MSR = 题间均方   MSC = 源间均方   MSE = 残差均方

ICC(2,1) = (MSR − MSE) / ( MSR + (k−1)·MSE + k·(MSC − MSE)/n )
```

**置信区间用 bootstrap（按题重采样，B=2000，percentile 95%）**，不用闭式解：闭式的 df 项在 k 小、二值数据上不可靠，且写错无法察觉。

## 2.4 膨胀因子与边界（决定性条款）

```
DEFF  = 1 + (k̄_c − 1) · ICC
k_inf = sqrt(DEFF)

A' = k_inf · A        A = ln((1−β)/α)
B' = k_inf · B        B = ln(β/(1−α))
```

- `k̄_c` = 平均簇内成员数 = m / 簇数
- **保守条款**：膨胀**必须用 ICC 的 95% 上界**，不用点估计。低估 ρ 导致提前误停（假共识），这是本架构最想防的失效，代价不对称
- `ICC_upper > 0.90` → 触发 **K2**，SPRT 作废

> 注：修正后边界变宽，真实成本削减倍数必然**小于**未修正时的名义值。这个落差本身就是论文结论之一。

## 2.5 样本量门槛

| 用途 | 最低要求 |
|---|---|
| ICC 点估计 | ≥120 题 × ≥3 源 |
| ICC 95% CI | ≥200 题 × ≥4 源 |
| 分域 ICC | 每域 ≥100 题，否则合并 |

样本不足：报点估计 + `ci_reliable=false`，膨胀一律取 `ICC = 0.85`（最保守）。

`IMPL: core/corr.py → icc21(), bootstrap_ci(), inflate_boundaries(), phi_matrix()`

---

# 口径三：答错判定（Wrongness Determination）

> 最容易被默默放宽的一环。放宽它，准确率、ρ、校准三条线同时被污染。

## 3.1 三个 tier（按题型强制分配，不许挑）

| Tier | 适用 | 判定器 | 可复现 |
|---|---|---|---|
| **T1** | 数值、选择题、可执行代码 | 确定性判定 | 100% |
| **T2** | 符号表达式、短答案、单位可换算 | sympy 等价 → 规范化字符串 fallback | 100% |
| **T3** | 开放式 | **两个不同厂商**裁决模型，均判"对"才算对 | 不一致 → `null` |

T1/T2 冻结规则：

```
numeric : |pred − gold| / max(1, |gold|) ≤ 1e-3
          gold = 0 → |pred| ≤ 1e-3
choice  : 规范化后 exact match
          （去空白、转大写、剥离"答案："等前缀、取首个 A–J 字母）
code    : 全部单元测试通过
symbolic: sympy.simplify(parse(pred) − parse(gold)) == 0
          parse 失败 → 规范化字符串相等
```

## 3.2 未判定 ≠ 答错（关键区分）

```
correct ∈ {True, False, None}
None = 无法判定（T3 双裁决不一致 / 解析失败 / 超时）
```

**`None` 一律从主结论表剔除，并单独报剔除率。** 把 `None` 当 `False` 会压低所有系统准确率，且压低幅度与格式遵循能力强相关——那是在测格式，不是测推理。

## 3.3 「答错」的两种用法，定义不同，禁止混用

| 用法 | 定义 | 阈值 |
|---|---|---|
| A. 准确率统计 | 单次贪心解码，`correct == False` | 单次 |
| B. 构造隐藏维度种子池 | **stable_wrong** | 见下 |

stable_wrong（冻结）：

```
n = 5 次独立采样（temperature=1.0, top_p=0.95, 不同 seed）
correct_count = Σ correct_i          （None 不计入，但样本数须仍为 5）
stable_wrong   = (correct_count == 0 且 None 数 ≤ 1)
unstable       = (1 ≤ correct_count ≤ 4)
stable_correct = (correct_count == 5)
```

- 只有 **stable_wrong** 进隐藏维度种子池（"默认路径系统性答不对"的最强证据）
- `unstable` 单独统计为"边界带"，**既不进种子池也不进主评测**（方差来源，会稀释效应）
- `None` 数 ≥ 2 的题丢弃（判定器失效）

## 3.4 禁止条款

1. 用被测系统成员当 T3 裁决者
2. 用模型自报置信度当正确性标签
3. 看到结果后调整容差（`1e-3` 冻结；要改即 `verdict-v1.1`，旧结果按旧版重算）
4. 只在"答对"的样本上算 ρ

## 3.5 人工抽检

每批随机抽 20 条复核，报 `human_agree_rate`。
**< 0.90 → 该批作废**，不许进任何结论表。

`IMPL: core/verdict.py → judge_numeric / judge_choice / judge_symbolic / judge_code / stable_wrong`

---

## 附：三口径关系（各一句话）

1. **等成本**决定"和谁比"，**ρ** 决定"停止信号是否可信"，**答错判定**决定"上面两个数是不是真的"。
2. 任一漂移，另两个自动失效——故三者同版本冻结，版本号写进每行日志。
3. 报告里每个数字必须能标出 `(cost_model_version, verdict_version, corr_version)` 三元组。


---

# 修订记录

## v1.0.1 — 口径二不确定性修正（证据见 `docs/CHANGELOG.md` C-001）

原条款：ICC 置信区间"按题重采样，B=2000，percentile 95%"。

**实测发现该条款不足**：仅按题重采样遗漏了"源只有 k 个"这层抽样误差。复制实验测得单次 ICC 的 sd 达 0.0729（`R=200, k=8, n=120`），远大于按题 bootstrap 给出的区间宽度。

修订后的冻结条款：

```
ICC 上界 upper = max( 按题 bootstrap 上界(95%), 留一源 jackknife 的最大值 )
边界膨胀一律使用 upper
lower 不可靠时（n<200 或 k<4）→ 直接用常量 0.85
```

同时冻结一条方法论声明：

> `upper` 是对 ρ 的 **conservative upper estimate**，不是严格 95% 置信上界。
> 论文与报告中必须使用前一种措辞。

理由：低估 ρ 会导致提前误停（假共识），是本架构最想防的失效；代价不对称，宁可把边界放得过宽。


---

# 口径三 修订 v1.2.0 — 答案行契约（证据 CHANGELOG C-007 / C-009）

## 新增前置阶段：抽取（extract）

判定不再直接作用在原始文本上，而是：

```
raw_text --extract--> answer_value --judge--> correct ∈ {True, False, None}
```

抽取策略优先级（冻结）：

```
boxed(\boxed{...}) > 答案行(^答案：...) > 等号尾(= X) > 短末行(≤40字且仅一个数字) > None
```

**不猜原则**：以上全部不命中 -> `None`，reason=`extract_fail:no_answer_line`。
不得为了"能判"而取全文最后一个数字——那会把格式问题伪装成算术错误。

## 冻结：答案行契约（Answer-Line Contract）

强制条款：

```
每一个产答案的调用，提示词末尾必须包含：
  「末行单独写一行：答案：<你的答案>」
契约合规率 = 抽取成功数 / 总题数，必须 >= 95%。
低于 95% 视为系统故障，该 run 作废，不得进入准确率统计。
```

实测依据：自然作答 6/8，契约下达 8/8（`runs/real-api-002`）。

## 口径一 修订 v1.1.0 — 缓存计费

```
cost = (cache_miss_tokens × alpha_miss + cache_hit_tokens × alpha_hit
        + completion_tokens × beta) / 1e6
```

- 禁止用 `prompt_tokens × 单一 alpha`
- 提示词排布规则（冻结）：**共享前缀在前，个体指令在后**
- 等成本对照两侧必须同口径，否则 `cost_ratio` 作废
- `price_status=UNVERIFIED` 期间，成本数字只能用于**同批内相对比较**，不得写绝对金额

---

## 口径 v1.1（2026-12-28，PREREG 落地）—— 等预算与判定

- `wtok = in_tokens + 2 × out_tokens`；`cache_hit` 不减免预算（另记 `cache_hit_rate`）。
- `w̄` 初值 440（样本外：v3-full-002/003 + v4b-50 的 deepseek-flash 单次均值 ≈438 → 取整到 10）；pilot 后重估。
- `B_k = k × w̄`，k ∈ {1,4,8}；**主检验只在 k=8**。
- 匹配分级沿用 `solve_equal_cost_n`：`rel_gap ≤ 0.05 → exact`、`≤ 0.10 → approximate`、否则 `out_of_tolerance`。
- 硬断言 `Σwtok ≤ B_k`；路由/干扰项/缺口拉入算正常损耗、计入总预算；单列 `route_wtok / distract_wtok / gap_wtok`。
- 主指标 `Δ = acc(C2) − acc(C1)`（pp，ITT：`None` 记 0）；CI = 按题配对 bootstrap 10 000 次，95%；
  判定两侧对称（δ=3pt）：CI 全 > +3 → C2 优；全 < −3 → C1 优；全落 (−3,+3) → 等效（TOST）；跨 ±3 → 不可判。
- 平票：先按 `core/judge.py` 等价类（固定出现顺序、记 `equiv_merges`）归并，仍平取最早出现者；`ties.jsonl` 记全票明细。
- overflow 用显式标记（`ok=false` 且 error 含 context/400、`quota_truncated`、`suspect_truncation`），不用“窗口 90%”启发式。
- 实现：`core/budget.py`、`core/aggregate.py`、`core/summary.py`、`core/probe.py`、`core/personas.py`；文档：`docs/PREREG.md`。
