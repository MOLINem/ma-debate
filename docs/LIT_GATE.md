# 门控/选择性辩论 相关文献映射（2026-12-29，来自 G:\Textbooks\docs\llm）

| 论文（文件） | 门控/方法 | 关键结论 | 与我们 |
|---|---|---|---|
| **iMAD** Intelligent Multi-Agent Debate (2505.?) | 单模型先写 structured self-critique → 抽 **41 维语言/语义“犹豫”特征** → 轻量分类器（FocusCal loss）决定是否触发 MAD | 只在该辩时辩，token 省、acc 升 | 直接同类：**用模型行为文本、不是题面** |
| **DOWN** Debate Only When Necessary | 初始回答的 **confidence score** 决定触发；辩论时参考同伴的回答+置信度 | 效率提升至 6×，性能不降 | 我们的“八票一致度/平票”= confidence 代理 |
| **LASE** Confidence-Guided Adaptive Debate | 只在 non-neutral regime 触发；leader–supporter 非对称结构 | 同精度、近单 agent 成本 | 对应“选择性 + 结构” |
| **Demystifying MAD** (ACL 2026) | diversity-aware 初始化 + **calibrated confidence** 通信 | 同质 + 均匀更新时辩论**保期望正确率** | 与我们“同源错误重合 85%→无增量”一致 |
| **Debate or Vote** | 拆成 majority voting vs inter-agent debate | 多数票贡献大部分增益；辩论是 **martingale** | 我们 TOST 等效的直接前作 |
| **Compute Efficiency Pareto** | 自洽/自精炼/辩论/MoA 的 Pareto 前沿 | 等算力下 debate/MoA 优于 self-consistency（最多 +7.1pt） | **与我们相反** → 要点出设定差异（模型/预算/题/模板） |
| **Are More LM Calls All You Need** | Vote / Filter-Vote 的 scaling | 票数非单调：易题涨、**难题降** | 支撑“难度调节/分寸” |
| **ProgCo / AMTFV / PAG / Agentic Oversight / MACA / EIGEN-AGENT / RECONCILE** 等 | 自纠错/多轮/圆桌/审查 | 与我们的等预算主判定无直接竞争 | 只在 related work 带过 |

## 从文献对照得到的结论（可写进论文）

1. **门控特征该用“模型行为”**（confidence / self-critique / hesitation），不是题面文本。
   → 我们实测：题面文本 TF-IDF **AUC .618**（4 类 acc .518），行为特征 **AUC .82** → 与 iMAD/DOWN 的做法一致，“文本无信号”是预期结果，不是失败。
2. 我们的 `c1_wrong` 门控（AUC .82；τ=.4 → 触发 26%、prec 69%、**+2.17pt, p=.035**）是 DOWN/iMAD 的同构版本，但**用的是更省的特征**（8 票一致度、4b 答案）→ 可写成“轻量 confidence gate 的再验证（探索性，待 rep400）”。
3. 文献里“门控”多是有收益的（iMAD/DOWN/LASE 报正收益），我们的**同源等预算**结果却是等效——差异来源：①他们多是异质/更强模型组合；②触发比例/成本未同预算对齐；③他们可能用多轮/非对称结构。→ 我们论文的定位：**“同源、严格同预算下，门控再准也只能拿回 oracle 的一半（+4.7pt 上限）”**。
4. **尚缺的**：需要再找**“门控/触发学习”专门论文**（特征工程、threshold/calibration、OOD、拒答学习 —— selective prediction / learning-to-defer 文献线），以及**“confidence calibration”**（ECE）——目前这 20 篇里没有直接讲这些的方法论文。如果需要，请再补：
   - selective prediction / learning-to-defer（Chow's rule、conformal risk control）
   - LLM confidence calibration（verbalized confidence, P(IK)）
## 增补：方法层文献（2026-12-29 用户新加 7 篇）

| 文件 | 主题/结论 | 对我们 |
|---|---|---|
| **2609.32035** Reasoning Concentrates Errors, and Self-Consistency Never Notices | 固定权重只切换 reasoning：**推理让错误集中**（两个独立采样的错答案重合率在 10/10 数据集-规模比较中上升，p=.00098）；无界答案空间里 distinct 答案降到 0.43–0.65 倍；**280 个 method-dataset-model 组合里没有一个超过 plain majority vote**；confidence weighting 不回收；信号方向会反转 | **直接命中**我们的“八票 82.1% 与最终众数相同”“C1 错→C2 也错 85%”的机制；也支持“加权/置信度投票打不过多数票” |
| **2603.22161** Causal Evidence that LMs use Confidence to Drive Behavior (Nature MI 2026) | 模型确实用 confidence 决定 answer / abstain；verbal confidence 独立预测 abstention | 支持“用**行为/置信度**做门控”，不是题面 |
| **2026.eacl-long.334** Evidential Semantic Entropy (EVSE) | 语义熵估计不确定性；指出只看已采样答案会低估尾部不确定 | 比“八票一致度”更好的 uncertainty 信号候选（未来工作） |
| **2607.20439** AsymVerify (SemEval-2026 Task 6) | confidence-gated 两段验证：低置信预测才做 upgrade/downgrade 验证；1.48 calls/example 下 +17.1 Macro-F1 | **和我们“门控/选择性辩论”同构**；可引为“confidence gate 能拿收益”的正例 |
| **Strong et al. 2025 Learning to Defer: A Survey** | L2D 四支分类：score-based vs predictor-rejector；one/two-stage/post-hoc；代理损失与理论保证；workload/budget control | 把我们的“门控”放进 **learning-to-defer** 标准框架：C1=自主预测、C2=defer 目标、τ=defer 规则；“打平线 ≥31%”即 defer 的收益条件 |
| **2107.11277** ML with a Reject Option: A survey | 两类拒绝：ambiguity rejection / novelty rejection；评价 predictive + rejective quality | “歧义题” = ambiguity rejection 的**现成术语**（不是“难题”）；对应我们 26 题异常格 |
| **rsta.2026.0061** Uncertainty-aware LLMs: conformal prediction review | 106 篇 CP for LLM；taxonomy；selective prediction / abstention / calibration | 阈值可换成 **conformal risk control**（保证错误率上限）；我们 §5.10 的 τ 选择可写成“缺校准 → 未来用 CP 补” |

## 结论（新文献带来的变化）

1. **方法层现在齐了**：reject option（2107.11277）→ learning-to-defer（Strong 2025）→ conformal risk control（rsta.2026.0061）→ confidence-gated verification（AsymVerify）→ 置信度/语义熵信号（2603.22161、EVSE）→ 自洽投票与错误集中（2609.32035、Debate or Vote）。**不用再找了**。
2. **术语统一**：我们的“门控”写成 **defer / reject 规则**：C1 自主预测 vs defer 给 C2；阈值 τ 是 reject 阈值；26 题异常格 = **ambiguity rejection** 候选；“打平线 precision ≥31%” = defer 收益条件。
3. **最锋利的一句**：2609.32035 说 reasoning 让两个独立错误**更容易重合**（= 我们的同源错误重合 85%、82% 票相同、C1/C2 一致错）；它说“280 组合无一超过多数票”，我们 600 题 TOST 等效是同一结论的**等预算版**。
4. **校准是短板**：我们 τ 是事后选的、无覆盖率保证 → 明确写“未来用 conformal / calibrated gate”。
5. **信号选择**：verbal confidence / semantic entropy 比八票一致度更细 → 列为未来工作（不需要现在做）。
