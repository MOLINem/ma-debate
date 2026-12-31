# 校准记录（2026-12-31）

起因：外部审阅指出「token 账」与「MDE 表述」两处问题。本次**只核对真实数据、写记录**；
论文（`docs/thesis/`）、README、SUMMARY、RESULTS_TABLE **均未改动**。

## 1. token 账：`+76.4%` 方向写反（确认）

复算自 `runs/arm600-c1-k8/questions.jsonl`、`runs/arm600-c2-k8/questions.jsonl`（各 600 条，字段 `wtok`）：

| | C1 | C2 |
|---|---|---|
| Σwtok | **3,021,138** | **2,308,393** |
| 均 wtok/题 | 5035.2 | 3847.3 |

- C2 / C1 = **0.764** → **C2 比 C1 少 23.6%**（不是多 76.4%）。
- 因此「全量辩论 **+76.4%** token 换 0 收益」是把 0.764 读成了 +76.4%；
  正确说法应为：**C2 用 C1 的 76.4% 的 wtok（省 23.6%），换来的 Δ 是 −0.17pt**。
- 该错误文字目前出现在：`README.md` 第 11 行；`runs/analysis/REVIEW.md` 第 67 行的表（all C2 | +76.4%）；
  `docs/thesis/v4/thesis_v4.docx` 3 段（摘要 §3、Abstract §3、8.1 第一段）；
  `docs/thesis/v3/thesis_v3_draft.md`、`docs/thesis/v3/build_v3_new.py`、`runs/analysis/THESIS_SKELETON.md`。

## 2. 「等预算判据」复算：通过，但口径要说清（两条不可混）

判据定义（`exp/analyze/robustness.py` R4）：`|cost(C1) − cost(C2)| × 7.2 ≤ ¥0.05`（**按题**，字段 `cost_usd_total`）。

- 有 `cost_usd_total` 的题：**595 / 600**（缺 5 条：`ceval:val:accountant:22`、`accountant:47`、
  `advanced_mathematics:11/13/18`；缺失按 0 计入）。
- 595 条上复算：**max = ¥0.0106，mean = ¥0.0019，595/595 通过**（另 5 条以 0 计，也通过）
  → 与文献里「600/600 通过（最大差 ¥0.0106）」一致。
- **但**：单题记账成本量级只有 ¥0.0002–0.001（总账 C1 ¥3.04 / C2 ¥2.24 除以 600），
  阈值 ¥0.05 是单题成本的 10–50 倍 → **该判据实际拦不住 token 用量差**：
  例：首题 wtok C1 480 vs C2 991（差 511），按 cost 仍判「通过」。
- 所以可写的「等预算」事实只有两条，**不能合并成一句「等预算 600/600 通过」**：
  (a) 判据按定义通过（595/595 有值 + 5 缺失按 0）；
  (b) 两臂**实际 wtok 不等**：C2 少 23.6%。
- `equal_cost_quality`（旧定义：`rel_gap` 到每题目预算 `B=3520` 的分级）：
  C1 out_of_tolerance 577 / approximate 14 / exact 9；C2 reference 595 / out_of_tolerance 5。
  这是**另一套判据**（到 B 的相对偏差），不要与上面的 ¥0.05 判据混称「等预算」。
- `over_budget`（wtok > B）：C1 True 272/600、C2 True 242/600；B（每题预算）= 3520。

## 3. MDE 措辞

`runs/analysis/robustness.json`：`R7_discordance = .095`、`R7_mde_pt = 3.525`、`R7_delta_margin_pt = 3.0`、
`R7_mde_le_margin = false`。
→ 「排除 > 3pt 的效应」宜改「**在给定功效（MDE = 3.53pt > δ = 3pt）下支持等效**」。

## 4. 本次未做的事

- 未改 `docs/thesis/` 任何文件（含 v4 docx / build 脚本 / v3 draft）；
- 未改 `README.md`、`runs/analysis/SUMMARY.md`、`RESULTS_TABLE.md`、`REVIEW.md`；
- 未 commit、未 push。

## 5. 若后续要改：文字清单

| 位置 | 现文（错） | 改法 |
|---|---|---|
| `README.md` 第 11 行 | 全量辩论 **+76.4%** token 换 0 收益 | C2 用 76.4% 的 wtok（**省 23.6%**）换 0 收益 |
| `runs/analysis/REVIEW.md` 第 67 行 | `all C2 … +76.4%` | 改成 "−23.6%"（省） |
| `thesis_v4.docx` 摘要/Abstract/8.1（3 段） | +76.4% token | 同改（并重跑 build_v4.py） |
| `thesis_v3_draft.md` / `build_v3_new.py` / `THESIS_SKELETON.md` | 同 | 同改 |
| 摘要「排除 >3pt 的效应」 | — | 改「给定功效（MDE 3.53）下支持等效」 |
| `docs/CURRENT_SPEC.md` §2「等预算判据」 | 只有 600/600 一句 | 补一句「按题 cost 判据；实际 wtok C2 少 23.6%」 |
## 6. 追加（2026-12-31）：`+76.4%` 的根源 —— `gate_eval.py` 的 token 公式是“加法”不是“替换”

`exp/analyze/gate_eval.py:85`：
`token_overhead_pct = (w1.sum() + w2[trig].sum()) / w1.sum() - 1`

即把「触发→用 C2」算成 **C1 全跑 + 触发题的 C2**（加法），应为 **C1 未触发 + C2 触发**（替换）。
当 `trig = 全部`（"all C2" / 全量辩论）时旧公式 = `w2.sum()/w1.sum()` = **76.4%** —— 这就是「全量辩论 +76.4% token」的来源——**不是另一配置，是同一个 all-C2，被公式算成了 76.4%**。

用替换口径重算（`runs/train_gate_c1_wrong/oof.csv` + 两臂 `questions.jsonl` 的 `wtok`）：

| τ | 触发率 | 旧（错，加法） | 正确（替换） |
|---|---|---|---|
| 0.1 | 68.0% | +56.4% | **−17.3%** |
| 0.2 | 46.8% | +45.0% | −16.4% |
| 0.3 | 33.0% | +36.7% | −16.0% |
| 0.4 | 26.2% | +31.2% | **−14.4%** |
| 0.5 | 22.2% | +27.9% | −13.4% |
| 0.6 | 19.0% | +24.8% | −12.3% |
| 0.7 | 15.5% | +21.4% | −11.1% |
| 0.8 | 12.2% | +17.9% | −9.4% |
| all C2（100%） | 100% | **+76.4%** | **−23.6%** |

**含义**：因为 C2 每题实际 wtok 比 C1 少（均值 3847 vs 5035），把任何 C2 混进来的“token 增”都是**负的**——旧表里所有「token 增」列都要换成负值；「全量辩论 +76.4% token 换 0 收益」应改成「C2 少 23.6% wtok，换 0 收益（Δ −0.17pt）」。

**连带提醒**：这也说明「等预算判据 |cost 差| × 7.2 ≤ ¥0.05」只是**判据通过**（阈值 ¥0.05 相对单题成本 ~¥0.001 过松），不代表两臂实际 wtok 相等（C2 少 23.6%）。两句话必须分开写，不能合并成一句「等预算 600/600 通过」。