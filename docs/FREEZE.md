# 未定义项冻结（F-1 ~ F-4）

> 状态：**FROZEN by agent**，依据用户授权"不要问我，自己区分"。
> 四条都不完美，选择理由与退化条件一并冻结，日后要改走 CHANGELOG。

---

## F-1　「有效 Agent 数」定义

**冻结为：贡献了被最终采纳概念标签的成员数。**

```
effective_n = |{ a ∈ voting_ids : concept_labels(a) ∩ final_concept_labels ≠ ∅ }|
```

**选择理由**：三个候选里唯一不奖励从众的一个。
- 「答案与最终答案一致」会奖励从众，与本架构要防的共识惯性直接冲突 → 否决
- 「Judge 评为有新论据」引入自证循环（Judge 也是被测系统成员）→ 否决

**退化条款**：若本轮 `final_concept_labels` 为空（Agent 未产出标签），
退化为 `|{a : answer(a) == final_answer}|`，并写 `effective_n_degraded = true`。
退化轮次比例 > 30% 时，该 run 的 M 自适应失效，须改回固定 M。

---

## F-2　冷启动 M

**冻结**：

```
M_cold = min(K, max(3, ceil(0.25 * K)))
窗口未满 M_window_n(=30) 题前，一律 M = M_cold，并写 M_coldstart = true
```

禁止用"随便取中位数"或"第一题就自适应"绕开冷启动。

---

## F-3　consensus_score → LLR 的映射

**冻结为校准拟合的双 Beta 似然比**：

```
在校准集（math500:calib）上，对每轮记录 (consensus_score, useful ∈ {0,1})
useful 定义：该轮结束后最终答案正确，且较上一轮答案发生变化（即该轮有实质推进）
拟合 a1,b1 = Beta.MLE(scores | useful=1)
     a0,b0 = Beta.MLE(scores | useful=0)
LLR_delta = log( Beta.pdf(cs; a1,b1) / Beta.pdf(cs; a0,b0) )
```

**降级**：拟合样本 < 100 或拟合失败 → **SPRT 整体禁用**，改用固定轮数 `round_cap=2`，
并在 `meta.system.params.sprt = "disabled_fallback"` 记录。**不允许退回 logit(cs)。**

理由：`logit(cs)` 没有任何似然含义，用它等于把 SPRT 的合法性建立在巧合上。

---

## F-4　发言权配额归属

**冻结：配额只给 M 截断后的入选集。**

- K 内未入选者：**零 LLM 成本**，仅由路由阶段的概念标签贡献参与缺口检测
- 入选集每个成员：至少 1 轮独立立场 + 上下文配额 `ctx_quota_tokens = 2048`
- 干扰项：1 轮独立立场，**不进 voting_ids**，标签进覆盖表

理由：若配额给 K（如 50），成本模型直接崩，top-K 路由的全部收益消失（见 PRIORITY 推论 2）。

---

## F-5 ~ F-8　口径 v1.1 新增冻结项（2026-12-28，对应 docs/PREREG.md）

- **F-5 加权 token 与预算**：`wtok = in_tokens + 2 × out_tokens`；`B_k = k × 440`，k∈{1,4,8}，主检验 k=8；cache_hit 不减免。
- **F-6 等预算判据**：`|cost(C1) − cost(C2)| × 7.2 ≤ 0.05 元` 即算相同（相对 5%/10% 只作参考）。
- **F-7 判定**：主指标 Δ=acc(C2)−acc(C1)（ITT，None 记 0）；bootstrap 10k 95% CI；δ=3pt 两侧对称（CI 全>+δ→C2 优；全<−δ→C1 优；全落(−δ,+δ)→等效；跨→不可判）；SPRT 只记录不判定。
- **F-8 平票**：先按 `core/judge.py` 等价类**按出现顺序**贪心归并，仍平取**最早出现**者；`ties.jsonl` 留全票明细（T1–T4）。

> 这四条来自预注册，改任一即换口径（走 CHANGELOG）。