# PREREG —— 等预算多智能体对比（口径 v1.1，2026-12-28 冻结）

> 预注册文档。写完此文件之后再看数据；任何改动追加到 §8「偏离记录」，不静默改。
> 配套：`docs/METRICS.md`（成本/相关性口径）、`docs/FREEZE.md`（冻结项）、`docs/CHANGELOG.md`（实验记录）。

## 1. 目的与范围（结果方向中性）

- 问题：**在等加权 token 预算下，多智能体辩论（互看）相对同预算的自一致性采样，准确率差 Δ 是多少？**
- 不预设方向：Δ 可为正、为负、或落在等效区间。判定规则两侧对称（§6）。
- 不做：跨厂商异质（本地 4b/35b/异质云AI只作旁路读数，不入主表）；弱→强通道（用户已实测：难题上强模型大概率被弱模型带偏，不重做）。

## 2. 实验臂

| 臂 | 结构 | 说明 |
|---|---|---|
| C1 | 等预算 self-consistency：同题 N 次独立采样，plurality 投票 | 无路由开销 |
| C2 | 精简版多智能体：M=4 同源成员 + 身份标签 + R=2（一次互看） | 主表用 ① 精简版；v7 全套（K=30 路由池/动态 M/干扰项/探索/扩散召回/缺口拉入）先不做，代码留接口 `--struct full`，将来副栏补 |
| C3 | 自一致性触发辩论 | 第一轮不做 |
| C5 | 弱→强撬动 | 不做（用户已测） |
| 旁路 | 4b / 35b / 异质云AI 静默读数 | 不进推理链、不进等成本表、不参与判定（§7） |

## 3. 数据

- 取未被任何历史 run 用过的 1965 题（ceval 848 / theoremqa 639 / mmlupro 257 / math500 221；symbolic 193）重划（按 runs/**/*.jsonl 全量 qid 判定；已由 exp/build/make_arm_set.py 固化到 data/sets/）：
  - 主样本 600：四源各 150，层内随机（(source, answer_type) 分层，symbolic 不保底）；
  - 复现样本 400；封存 965（新 holdout，主结论后复核一次）；三份 seed=20261228，qids_sha256 见 data/sets/*.json。
- seed 冻结，qids_sha256 进每个 run 的 meta.json（字段已有）。
- 旧 eval/calib/control/holdout 语义作废（holdout 已被旧 run 用掉 105/200）。
- 旧 runs/stratum/per_q.jsonl 的 230 题不纳入新主样本（已见题）。
- 接受的长尾偏差：symbolic 约 60 题只作副栏、不外推。
- 不新增标注（needed_doors 的 labeler 是 deepseek-flash，与主模型同源，不用它分层）。

## 4. 预算与等成本口径

- wtok = in_tokens + 2 × out_tokens（价格无关；METRICS.md §1.2）；cache_hit 不减免预算，另记 cache_hit_rate。
- 参考单位 w̄：样本外初值 440（v3-full-002/003 + v4b-50 的 deepseek-flash 单次调用均值 ≈438，取整到 10）。pilot 后按实测重估一次，重估写进 §8。
- 预算档 B_k = k × w̄，k ∈ {1, 4, 8}；主检验只在 k=8。
- 匹配：core/cost.py::solve_equal_cost_n 全局扫描取最接近；分级 rel_gap ≤0.05 → exact、≤0.10 → approximate、否则 out_of_tolerance（不入主分析，单独报）。
- 硬断言：Σwtok ≤ B_k，违反即 fail，不落盘。
- 路由/干扰项/缺口拉入：正常损耗，照常计入 Σwtok（仅 ② 全套版才有）；单列 route_wtok / distract_wtok / gap_wtok 供审。
- 反复触发闸：路由 1 次/题；干扰项 n_distractors=1/轮；缺口拉入每缺口 ≤1 次/题、新增成员 ≤2/题；单次超时 60 s；超限记 repeat_overhead 并停该题。
- 总预算上限 ¥100（pilot ≤10 / 主检验 ≤60 / 复现 ≤25 / 其余余钱）；单价 price_status=UNVERIFIED，pilot 实测后回填；超支硬闸走 core/ledger.py。
- 对外只报 C_sys / C_unit 倍数，不报绝对金额。

## 5. 辩论结构（C2）

- M=4 同源成员（deepseek-flash，thinking 关），R=2（round 1 独立答；round 2 看他人立场后修正）= 一次互看。
- 多样性协议：固定 8 个身份标签池（claude / chatgpt / gemini / qwen / llama / mistral / deepseek / grok），顺序与 seed 冻结；提示词在题面前加一句「你是 X。」；温度两臂同值 0.7（阶梯上限 1.0）
- 破同分布阶梯（预注册，不得看 Δ）：`first_round_agreement > 70%` → 升温到 1.0 → 仍 >70% → M 提到 6 → 仍 >70% → 判「同源条件下辩论不成立」并停。**顺序依据论文 5.4 节消融**：去人格标签后第一轮答案完全不变（0 个不一致对）→ 人格标签单独不破同分布，破同分布主要靠温度；persona 只作槽位刻度（文献 persona tax 也说明它不增益）。。
- 身份与温度（P2 已定，2026-12-28 用户：两臂都加，只是人格模拟「你是 chatgpt」这类，不是能力角色）：
  - 槽位表（slot 0..7，两臂共用同一张表，slot 即样本序号/成员序号）：
    | slot | persona | temp |
    |---|---|---|
    | 0 | claude | 0.6 |
    | 1 | chatgpt | 0.7 |
    | 2 | gemini | 0.8 |
    | 3 | qwen | 0.9 |
    | 4 | llama | 0.6 |
    | 5 | mistral | 0.7 |
    | 6 | deepseek | 0.8 |
    | 7 | grok | 0.9 |
  - C1：slot 0..7 各调一次（N=8）；C2：成员 = slot 0..3（M=4），round 2 的 4 次修正调用用同一批 slot 0..3。两臂第 i 个样本的人格/温度完全一致。
  - 只改身份断言与温度，其余 prompt 一字不差；人格只是模拟（「你是 chatgpt」），不写能力/角色描述。
  - 逐样本落盘 runs/<arm>/samples.jsonl（slot, persona, temp, raw, extracted, ok, wtok），与 ties.jsonl 的 votes[].src 对齐。
- 聚合：plurality；平票 → 先按 core/judge.py 归等价类（聚类固定按出现顺序，记 equiv_merges），仍平取最早出现者；记 tie 标志与 runs/<arm>/ties.jsonl 全票明细（原因码 T1–T4）。
- SPRT 只记录不判定：A'=3.9313 / B'=−3.0621 / clip=2.5，round 1 双向不可达（C-089）；R=2 下无早停，照实报为已知限制。日志记 llr_cum / reachability / decision。
- overflow 只用显式标记：ok=false 且 error 含 context/400、quota_truncated、suspect_truncation 三者任一；不做“窗口 90%”启发式。
- 断言：rounds.jsonl 实际轮数 == R；M 的实际分布非退化；first_round_agreement 必记。
- 两臂各自独立采样，不共享初始样本；两臂“初始答案”是否逐字相同不重要，比较以终答的等价判定（core/judge.py）与正确性为准，不要求字面一致。

## 6. 指标与判定

- 主指标：Δ = acc(C2) − acc(C1)，单位 pp，等预算 k=8 档；ITT（None 记 0，可判子集只作敏感性）。
- CI：按题配对 bootstrap，10 000 次，95% 百分位；配对 McNemar 作旁证。
- 判定（两侧对称）：CI 全 > +3pt → C2 优；全 < −3pt → C1 优；全落 (−3, +3) → 判等效（TOST）；跨 ±3 → 不可判，只报区间。
- 副指标：翻转对 (b,c)、不可判率、截断率、溢出率、每千 wtok 的准确率增益（只报数不判定）。
- 停止：n = 600 或预算 90%；不做未预设的中途加样；二阶段加密采样配额 ≤20% 且须看 SE(Δ) 不看 Δ 方向。
- 多重比较：主指标 1 个；其余走 Holm。
- Δ 的判定只用 k=8 主检验；低两档只画 Pareto 曲线。

## 7. 辅助分析（探索性，不参与主判定）

- discuss_needed 阈值（4b 旁路）：discuss_needed = not q4b_solo_ok；Δ 必须按它分层报。
- T1 难度标尺：Δ｜q4b_solo 对 vs Δ｜q4b_solo 错（用 solo，不用被污染的 after）。
- T2 可复现性/常规化：C2 翻转终答时，弱模型独立复现率（q4b_solo == cloud_final）的变化。
- T3 三源列联：(C1_ok, C2_ok, 4b_solo_ok) 8 格表，纯描述。
- probe 的 `confidence` 字段**保留**，用途是**异常溯源**（用户 2026-12-28）：平时不参与任何判定/加权、不进主指标；只有当**答案过于离谱**或**结果极度不符**时才回查它（连同 raw / reason 一起看），用来解释异常、不是用来算分。
- 旁路：4b 全量（solo / after）；4b 错且未纠正 → 35b（同一条 300 字摘要、summary_sha 一致）；异质云AI平行对照：**是异质 AI，有实验对照价值**（用户 2026-12-28），但只作本地记录；`probe_model=tianxi` 的行落 `runs/probe_tianxi/`（或 `runs/probe4b/results.jsonl` 内 `probe_model=tianxi`），**不进 `table.csv`、不进表格/正文/结论**；`.gitignore` 已加 `runs/probe_tianxi/`、`**/*tianxi*`，**git 上线前必须剔除**。
- 平票复盘：tie_rate 按臂/source/answer_type/discuss_needed 分层，tie_contains_correct 单报；C2 记 round_breakdown。

## 8. 偏离记录（append-only）

- 2026-12-28：v1.1 初版创建（口径、臂、数据、判定规则如上）。
- 2026-12-28：P2 定（两臂都加人格标签+温度槽位表，§5）；P1 定（先①，留 `--struct full` 接口）；补 §12 执行分工（模型调用全由用户跑）。
- 待补：pilot 后 w̄ 重估与单价回填；② 全套版实现；脚本（`probe4b.py` 等）待写。

## 9. 明确不做

- C3（自一致性触发）、C5（弱→强撬动）、异质成员臂、整链输入 4b（改 300 字摘要）、窗口 90% 启发式、SPRT 边界重校准、平票重采补票、按置信度加权平票。

## 10. 变更记录

| 日期 | 变更 | 落在哪 |
|---|---|---|
| 2026-12-28 | 初版（口径 v1.1） | 本文件 |

## 11. 思维链落盘契约（用户 2026-12-28 硬要求）

模型思维链必须写进仓库下的单独文件夹，不许只留 tokens 计数或二次加工文本：

- 目录：`runs/<run_id>/chains/`（每次 run 一个独立目录，不进 `calls.jsonl`）。
- 文件：`chains/<qid_safe>/<call_id>.json`，一调用一文件（`qid` 里的 `:` 转 `_`）。
- 字段：call_id、qid、round、role（agent/judge/router/gap）、agent_id/persona、model_key、in_tokens、out_tokens、reasoning_tokens、**prompt（送入的完整文本，2026-12-28 补）**、text（原始回答全文，不截断）、reasoning_text（若 thinking 开则为原文，否则空串）、finish_reason、ok、error、ts、slot、temp。
- 约束：全文落盘、不截断、不摘要；摘要器（300 字）只从 chains 读，`summary_sha` 指向摘要原文；判定与抽取只读 chains 与 rounds。
- 旧归档补不回：`runs/*/chains/` 只有新 run 有；旧 run 只有 `rounds.jsonl` 的 `positions[].answer`（中位 120–147 字）与 v10 的 `*.log`（见 lsdata README §11.2）。
- 这条同时是旁路 4b/35b/异质云AI的输入来源：链原文只给摘要器，不给 4b 整链。

## 12. 执行分工（用户 2026-12-28 硬要求）

模型调用（云端 API 与本地 4b/35b/异质云AI）**全部由用户实跑**；助手只负责写脚本、读最终结果、做分层提炼与写文档，**不代跑任何付费调用**（避免花销过千）。

| 谁 | 做什么 |
|---|---|
| 用户 | 实跑：主实验 C1/C2（云端 deepseek-flash）、4b 全量旁路、35b 二级子集、异质云AI对照；跑完把 `runs/` 落盘结果交回 |
| 助手 | 写：`core/ledger.py`、`scripts/probe4b.py`、抽 600 题脚本、`--struct full` 接口、摘要器、分层/统计脚本；**读**：`runs/` 结果 + chains + ties，做 §6 主判定与 §7 分层提炼；写文档/CHANGELOG/README |

- 助手在会话里不发起任何付费 API 调用、不运行本地模型；需要“跑”的步骤都写成一条可复制命令，由用户执行。
- 数据流：用户跑 → `runs/<run_id>/per_q/<qid>/…` 与根下 `*.jsonl` 落盘 → 助手只读这些文件。

## 13. 待补（进度）

- P1 的 ② 全套版接口（`--struct full`）：代码留开关，未实现。
- P2：已定（两臂都加人格标签+温度槽位表，见 §5）。
- P3：已落 PREREG。
- pilot 后 w̄ 重估、单价回填；600 题正式抽样执行；`scripts/probe4b.py` 等脚本待写。

## 14. 边界条件（先声明，别事后补；用户 2026-12-28：结论防被击穿）

**这份结论只在下面这些边界内成立；越界就是过度外推。**

| # | 边界 | 说明 |
|---|---|---|
| B1 | 同源（**当前冻结**；异质接口已留） | 当前只有 deepseek-flash；跨厂商异质（异质云AI只记录不上表）、跨模型族不外推。**异质模型后续测试接口**：`run_arm.py --models "m0,...,m7" --ollama-endpoint ...`（`core.personas.model_map`；槽位模型可写 `ollama:<name>`），meta 记 `models_by_slot` / `heterogeneous`。异质结论出来前不得声称 |
| B2 | 单语言/单模板/单温度槽 | 中文题面；prompt 模板冻结；温度 0.6–0.9 槽位表；换一个都不外推 |
| B3 | 结构 | 只有 M=4、R=2（一次互看）、无路由/干扰项/缺口拉入；v7 全套（`--struct full`）未测 |
| B4 | 预算 | k ∈ {1,4,8}；**主检验只 k=8**（≈3520 wtok/题）；其它预算档只画曲线 |
| B5 | 题域 | 四源 600 题（ceval/theoremqa/mmlupro/math500）；symbolic 仅约 90 题，只作副栏 |
| B6 | 统计 | n=600、δ=3pt；MDE 按实测不一致率由 R7 报；小于 MDE 的效应检不出，**未检出 ≠ 无效** |
| B7 | 判定 | 规则 judge v3.7.0，三值，None 记 0（ITT）；不涵盖人工判分 |
| B8 | 重复性 | 单次 run 配对；不宣称跨 run 的重复性（复现集 400 另算） |
| B9 | 旁路 | 4b/35b 只记录、不参与判定；摘要 ≤300 字；整链未喂给 4b |
| B10 | 版本 | 模型后端可能漂移；一切以 PREREG 冻结的口径与版本串为准 |

**稳健性闸门（跑完结果前先过，未过就降级为“仅探索性/只报区间”）**

`python exp/analyze/robustness.py --c1 ... --c2 ...` 输出 R0–R7，判据预注册：
- R1 留一源 Δ 方向稳定（`R1_sign_stable` 为真）；
- R5 五个 bootstrap seed 的 CI 判定一致；
- R6 置换检验 p 与 McNemar p 同向（不得一个显著一个不显著）；
- R7 `R7_mde_le_margin`（MDE ≤ δ）：**不作为硬闸**。TOST 通过即已判等效；若 R7 不过且 TOST 不可判 → 触发预注册自动扩样（复现集补 ≤200 题，只看 SE 不看 Δ）；永不调 δ。
任何一条不过 → 结论降级并把该条写进报告，不许换口径救。

## 15. 文献对照（2026-12-28 第二次对照后定稿）

> 只列**与本研究设计直接相关**的。判断标准：这条设计/这一步分析，有没有文献先例或反面证据。

### 15.1 有文献支撑 → 必要

| 设计元素 | 文献 | 支撑点 |
|---|---|---|
| C1 等预算 self-consistency 作为对照臂 | Debate or Vote；Beyond Symmetric；More Agents | 多数投票本身就贡献大部分“MAD 增益”；必须同预算、同题配对 |
| 等预算 = 加权 token 固定，画 Pareto | Multi-Agent Reasoning Improves Compute Efficiency；Are More LM Calls | 固定算力看准确率；调用数-性能非单调 |
| 预算档 k∈{1,4,8} | 同上（Pareto front） | 三档足够画前沿 |
| R=2（一次互看） | Beyond Symmetric | “nearly all of debate’s benefit comes from the first exchange of answers” |
| 同源 → 必须破同分布（persona + 温度） | Demystifying MAD（diversity + confidence） | 多样性是两机制之一（另一是置信度） |
| 上下文溢出要用显式标记 | Beyond Symmetric | 报告了“辩论 transcript 静默溢出 context window”这一测量陷阱 |
| 4b 旁路（弱模型被强模型影响/纠正） | Humans Correct Their Judgments Through Debate, but Weaker AI Models Do Not | 弱模型“不能被辩论纠正”的反面证据，正是 4b 旁路要测的 |
| 第二轮可选 C3（置信度触发） | iMAD / DOWN / LASE | 选择性触发在 token 上收益最大（iMAD 省最多 92%） |
| 负结果怎么写 | LLMs Cannot Self-Correct | 无外部反馈的自纠往往不升反降，措辞边界参照 |
| MAD 基线 + 多轮设定 | Du et al. 2023（Improving Factuality…） | 原始设定（多实例 propose + debate + 收敛） |

### 15.2 有文献支撑但**我们不做** → 可说明但不必要

| 不做的东西 | 文献 | 为什么不做 |
|---|---|---|
| 置信度加权投票（confidence-weighted vote） | RECONCILE | 同源自报置信度未校准；我们只记 confidence，不用于判定 |
| 跨模型异质圆桌 | RECONCILE、Demystifying | 当前 B1 同源；异质只留接口（B1） |
| 置信度/分类器触发（C3） | iMAD / DOWN / LASE | 第一轮不做，留第二轮 |
| 多轮自适应早停（SPRT 真生效） | EncouragingDivergentThinking（adaptive break） | R=2 下 SPRT 不可达（C-089），只记录不判定 |
| 程序/工具流验证 | ProgCo、AMTFV | 属于“自纠/验证”线，不进 C1/C2 主对比 |
| 多模态/多语言监督 | Agentic Oversight | 不属于本题域 |

### 15.3 没有文献先例 → 我方自定（写清“这是自定，不是引用”）

| 自定项 | 说明 |
|---|---|
| δ=3pt + 两侧对称 + TOST 等效性 | 统计上的自定取舍（不是文献惯例） |
| 平票：先归等价类 → 取最早出现者；T1–T4 | 自定；文献只说 plurality |
| 300 字摘要喂弱模型（而非整链） | 工程自定（防爆+防循环）；文献只警告溢出 |
| `discuss_needed = not q4b_solo_ok` 作为讨论必要性阈值 | 自定 |
| 4b 错且未纠正 → 35b 二级级联 | 自定 |
| 结论两侧对称判定、不做任何“显著性叙事” | 自定（防止事后编故事） |

### 15.4 明确没必要的（不进正文，最多 footnote）

- MACA（2509.15172，RL 后训练）、PAG（RL 自纠）、EIGEN-AGENT（RAG）、
  ProgCo / AMTFV（程序验证）、Agentic Oversight（多模态监督）、RECONCILE（异质圆桌）——
  与“同预算 C1 vs C2 + 旁路影响通道”无直接关系，最多在 related work 一笔带过。

### 15.5 一处必须写在论文里的张力

Beyond Symmetric 明确说 **persona prompting 降低准确率（persona tax）**、且“多样性假设在预算匹配下被否”。
我们仍用身份标签 + 温度破同源，**不是指望它增益，而是为了不让 C2 的首轮答案全同**；且**两臂都加**（对称）。
必须在 PREREG/论文写明：这是一个**设计假设，文献不支持增益**；若阶梯触发到 M=6 或升温仍不一致，按 §11.1 判“同源下辩论不成立”。

## 16. 偏离/修订 2026-12-28（5 题试跑发现）：C1 预算按 C2 实测逐题匹配（N 不再恒 8）

- **发现**：固定 N=8 时 C2 的 wtok ≈ C1 的 1.8 倍（C2 第二轮 prompt 含其他成员回答 → in_tokens 变大）。
  例（5 题）：C1 480/1000/760/1520/736 vs C2 991/1503/1805/2261/1573 → 「等预算」不成立。
- **修订（按 METRICS §1.4 原意：基线 N* 由成本解出来）**：
  - 先跑 C2（它是系统臂/参考）；C1 以**同题 C2 实测 wtok** 为目标，逐样本采样到累计 ≥ target，
    `N` 自适应（slot 循环取模 0..7，`n_max=32`）；`run_all.ps1` 已改为 C2 先、C1 后（`--match-from runs/arm600-c2-k8`）。
  - 匹配质量：`rel_gap = |C1_wtok − C2_wtok| / C2_wtok` → ≤0.05 exact / ≤0.10 approximate / 否则 out；
    C2 自身在 `equal_cost_quality` 记 `"reference"`（不按 B_k 判）。
  - `B_k` 仍是硬上限（`over_budget` 标记 + 继续跑）；`n_samples`、`ref_wtok` 写进每题记录。
- **作废**：§2「C1 ... N=8」的固定 N 说法；§4 里按 B_k 判 C1 质量的做法（改为按 C2 实测）。
- 试跑 5 题（C1 固定 N=8）的产物在 `runs/arm600-c1-k8`：其匹配质量无效，重跑前应删除。
## 17. 修订 2026-12-28（用户）：等预算判据改成「绝对金额差 ≤ ¥0.05」，回到固定 N=8

- **判据**：`|cost_usd(C1) − cost_usd(C2)| × 7.2 ≤ 0.05 元` 即算「等预算相同」；
  超出才记 unequal（相对分级 5%/10% 只作参考，不再作 gate）。
- **依据（实测 5 题，deepseek-flash）**：C1 每题 ¥0.00048–0.00153，C2 ¥0.00100–0.00228；
  差值 ≤ ¥0.0015 → 全部落「相同」。绝对金额这么小，没必要为了 1.8 倍的比例差做逐题自适应匹配。
- **因此 §16 的「C1 逐题自适应 N」作废**：回归预注册原样 **C1 固定 N=8**（`slot0..7`）、C2 M=4 R=2；
  `run_all.ps1` 改回 C1 先、C2 后；`--match-from` 仍保留但**默认不用**（想用也能用）。
- **记录**：每题记录新增 `cost_usd_total`；`equal_cost_quality` 对 C2 记 `reference`（它是对照参考臂）；
  稳健性 R4 改为按 `|cost 差|×7.2 ≤ 0.05` 筛「cost-equal」对。
- 影响：5 题试跑里 C1 那 5 行（固定 N=8）**不作废**，可继续用。
- 上下文策略（用户 2026-12-28 硬要求）：**每次调用都是全新上下文**——单条 user 消息、不带任何历史；跨题/跨样本零共享，避免污染与重复计费。证据：chains 每条记 `"ctx": "fresh"` 与 `"n_msgs": 1`。
## 18. 思考条件口径（2026-12-28）——「什么才算同一个思考预算」

**背景（实测，不是猜）**：C1 的 600 题 chains 显示两个不对称：
- **选择题**：`render_question` 末尾要「只回答选项字母，不要输出选项内容」→ C1 的 out_tokens 中位 **1**（ceval/mmlupro 全是 1）——**没有推理**；
- **数值/符号题**：C1 会自己展开推理（math500 中位 373、theoremqa 530），但 `max_tokens=1024` → **7.6% 的调用被截断**（math500 14%、theoremqa 16%，`finish_reason=length` 367 条）。
- 异质云AI是自带智能体的**自由思考**（长 `reason`、输出不受控）。
→ 现在 C1 vs 异质云AI的 acc 差（.678 vs .777 / 可判子集 .834 vs .879）里，混着「思考预算」的差。**不控制这一项就不能说“异质云AI更强”。**

**三个旋钮，三者相同才可比**

| 旋钮 | 取值 |
|---|---|
| `answer_mode` | `short`（题面强制只回答案）/ `free`（不限制，允许先推理） |
| `max_tokens` | 输出上限（记录在 meta；截断按 `finish_reason=length` 判） |
| `thinking` | `off` / `on`（deepseek 的 `thinking:disabled`；35b 的思考不可关） |

**现状定档（写死）**

| 档 | answer_mode | max_tokens | thinking | 可比性 |
|---|---|---|---|---|
| C1（600 已跑） | short | 1024 | off | 主臂 |
| C2 | short | 1024 | off | 与 C1 **可比**（同三旋钮） |
| 4b / 35b | short（同一题面） | 512 / 256 | 无 thinking | 与 C1 同 answer_mode；max_tokens 不同 → 记入表、只作参考 |
| **异质云AI** | **free（不可控）** | 不可控 | 自带 | **不可比 → 只记录，不上表**（与既有预注册一致） |

**因此的结论口径**

1. 主判定（C1 vs C2）：不受影响，继续走 §6（δ=3pt、bootstrap CI、TOST）。
2. **跨档比较必须同 answer_mode**：C1/4b/35b 都是 short → 可以并排；**异质云AI不得与 C1 直接比 acc**；若论文要提异质云AI，只能写「自由思考的异质参考（条件不同）」。
3. 要真正比“异质云AI vs 云”，必须新开 **Mode-R（reasoning）** 臂：对可编程档去掉 short 限制（题干不再要“只回答选项字母”）、`max_tokens ≥ 2048`、`thinking` 开，与异质云AI默认（free）同条件；先在 **100 题子集**上跑，报 (acc, 平均 out_tokens) 的 Pareto 点，不报单点 acc。
4. **截断必须单独报**：`finish_reason=length` 的比例（C1 现状 7.6%）写进结果表；数值题被截断的那些 None 不算“模型不会”，要标 `truncated`。
5. 记录字段：`meta.answer_mode / meta.max_tokens / meta.thinking`；chains 每条已有 `finish_reason / out_tokens`。