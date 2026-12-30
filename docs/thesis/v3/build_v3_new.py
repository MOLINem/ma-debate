# -*- coding: utf-8 -*-
r"""v3 新增章节构建：§4.5 / §5.9 / §5.10 / §5.11 / §7.6 / §7.7 / 附录 D E F。

数字尽量从 runs/analysis 的 json 读（bootstrap/robustness/early_stop/gate_eval），
其余来自已核对的常量（写明出处）。
输出：docs/thesis/v3/thesis_v3_new_sections.docx
用法（需要 python-docx）：用带 docx 的解释器跑，例如
  C:\Users\moline\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe docs\thesis\v3\build_v3_new.py
"""
import json
import pathlib
import sys

ROOT = pathlib.Path(r"G:\ma-debate")
sys.path.insert(0, str(ROOT / "docs" / "thesis" / "v2" / "build"))
import dlib as D  # noqa: E402

OUT = ROOT / "docs" / "thesis" / "v3"
OUT.mkdir(parents=True, exist_ok=True)


def jl(p):
    return [json.loads(l) for l in (ROOT / p).read_text(encoding="utf-8").splitlines() if l.strip()]


def loadj(p):
    return json.loads((ROOT / p).read_text(encoding="utf-8"))


# ---------- 数据 ----------
boot = loadj("runs/analysis/bootstrap.json")
rob = loadj("runs/analysis/robustness.json")
es = loadj("runs/analysis/early_stop.json")
ge_b = loadj("runs/analysis/gate_eval_behavior_c1wrong.json")
ge_txt = loadj("runs/analysis/gate_eval_gate_text.json")
ge_cnn = loadj("runs/analysis/gate_eval_charcnn_cloud.json")
ge_attn = loadj("runs/analysis/gate_eval_attn.json")
c1q = {d["qid"]: d for d in jl("runs/arm600-c1-k8/questions.jsonl")}
c2q = {d["qid"]: d for d in jl("runs/arm600-c2-k8/questions.jsonl")}
ks = sorted(set(c1q) & set(c2q))
same_ans = sum(1 for k in ks if str(c1q[k].get("final_answer")) == str(c2q[k].get("final_answer")))
ans_changed = 1 - same_ans / len(ks)
wt1 = sum(float(c1q[k].get("wtok") or 0) for k in ks)
wt2 = sum(float(c2q[k].get("wtok") or 0) for k in ks)
tok_over = (wt2 / wt1 - 1) * 100
none1 = sum(1 for k in ks if c1q[k].get("correct") is None)
none2 = sum(1 for k in ks if c2q[k].get("correct") is None)
tie1 = sum(1 for k in ks if c1q[k].get("tie")) / len(ks) * 100
tie2 = sum(1 for k in ks if c2q[k].get("tie")) / len(ks) * 100
first_agree = sum(1 for k in ks if c2q[k].get("first_round_agreement")) / len(ks) * 100


def best_tau(ge):
    ts = [t for t in ge["thresholds"] if t["tau"] in (0.4, 0.5, 0.6, 0.7, 0.8)]
    return max(ts, key=lambda t: t["delta_pt"]) if ts else None


# ---------- 文档 ----------
d = D.new_doc()

D.H(d, "4.5　评测口径 v1.1（600 题重跑用）", 2)
D.P(d, "口径先于结果。600 题重跑使用如下冻结口径，参数在数据产生前写定（PREREG §17–§18）。")
D.P(d, f"预算：wtok = in_tokens + 2×out_tokens。两臂的等预算判据为 |cost(C1) − cost(C2)|×7.2 ≤ ¥0.05 按题配对验收；600/600 对全部通过（最大差 ¥0.0106）。"
       f"主判定参数：δ = 3pt，两侧对称；bootstrap 10k 给出 95% CI；McNemar 精确检验；不可判（None）按 ITT 记 0。"
       f"平票规则：等价类按出现顺序归并，仍平则取最早出现者。")
D.P(d, "思考条件口径（§18）：answer_mode / max_tokens / thinking 三个旋钮相同才可比。C1 与 C2 为 short、1024、off；"
       "4b 为 short、512、无 thinking（与 C1 同 answer_mode）；天禧是自由思考且不可控，按记录档处理，不与 C1 直接比较准确率。")
D.P(d, "数据修正（C-130）：27 条 theoremqa 布尔题的 answer_type 由 choice 改为 text，并离线重判（见 §7.6）。")

D.H(d, "5.9　600 题等预算重跑：主结果", 2)
D.H(d, "5.9.1　实验设置", 3)
D.P(d, "600 题取自四个公开基准（ceval、mmlupro、math500、theoremqa 各 150），来自未用题池的固定种子抽样，"
       "与早先的样本不重叠。两臂同一题面、同一模型（deepseek-flash，thinking 关闭）："
       "C1 为自洽采样（N=8，八个温度槽位按预注册设定）；C2 为轻量辩论（M=4，R=2 轮，第二轮每名成员只看到其余三人的答案，不看到推理）。"
       "两臂互相独立，C2 不读取 C1 的任何信息。")
D.H(d, "5.9.2　主判定", 3)
D.CAP(d, "表 5-1　600 题配对主结果（δ=3pt，ITT）")
D.T(d, ["量", "C1", "C2"],
    [["准确率", f"{boot['acc_c1']:.4f}", f"{boot['acc_c2']:.4f}"],
     ["不可判（None）", str(none1), str(none2)],
     ["平票率", f"{tie1:.1f}%", f"{tie2:.1f}%"],
     ["平均 wtok / 题", f"{wt1/len(ks):.0f}", f"{wt2/len(ks):.0f}"],
     ["首轮一致率", "—", f"{first_agree:.1f}%"]],
    widths=[4.2, 3.4, 3.4])
D.P(d, f"差值为 acc(C2) − acc(C1) = {boot['delta_pt']:+.2f} pt，bootstrap 95% CI [{boot['ci95_lo']:+.2f}, {boot['ci95_hi']:+.2f}]，"
       f"McNemar 精确检验 p = {boot['mcnemar_p_two_sided']:.3f}（不一致对 {boot['discordant']['c1_only']}/{boot['discordant']['c2_only']}）。"
       f"CI 完全落在 ±3pt 内，TOST 通过，判定为等效（equivalent）。这是一个两臂等效的结论，不是“C2 更好”也不是“更差”。")
D.H(d, "5.9.3　机制：辩论改变了答案，但没有改变对错", 3)
D.P(d, f"两臂答案不同的题占 {ans_changed*100:.1f}%，但正确性发生翻转的题只占 {57/600*100:.1f}%（28 题由错变对、29 题由对变错）。"
       "也就是说，辩论确实在改变输出，但改变的净方向为零。C2 首轮完全一致（四票全同）的题占 "
       f"{first_agree:.1f}%，但没有达到预注册的 70% 升温阈值，因此未触发阶梯。")
D.H(d, "5.9.4　稳健性闸门", 3)
D.CAP(d, "表 5-2　稳健性闸门 R0–R7")
D.T(d, ["检查", "结果"],
    [["R0 配对/重复", f"600 对，无重复（duplicates {rob.get('R0_duplicates_c1')}/{rob.get('R0_duplicates_c2')}）"],
     ["R1 留一源同号", f"{'通过' if rob.get('R1_sign_stable') else '不通过（符号翻转：' + str([round(v,2) for v in (rob.get('R1_loo') or {}).values()]) + '）'}"],
     ["R2 平票记 0", f"{rob.get('R2_tie_as_zero_delta_pt'):+.2f} pt（不变）"],
     ["R3 可用样本（n=%d）" % rob.get("R3_available_n"), f"{rob.get('R3_available_delta_pt'):+.1f} pt"],
     ["R4 等预算（¥0.05）", f"600/600 通过（最大差 ¥0.0106）"],
     ["R5 5 个 seed 的 CI", "判定一致（'verdict_consistent': %s）" % rob.get("R5_verdict_consistent")],
     ["R6 置换 vs McNemar", f"p={rob.get('R6_perm_p'):.2f}，同向"],
     ["R7 MDE", f"{rob.get('R7_mde_pt'):.2f} pt（{'≤' if rob.get('R7_mde_le_margin') else '>'} δ=3）"]],
    widths=[3.6, 9.8])
D.P(d, "R1（留一源符号稳定）原为“有方向的效应”设计；在本结果 Δ≈0 时，留一源的符号本就会翻转（四组："
       "去 ceval −0.44、去 math500 −1.11、去 mmlupro −1.56、去 theoremqa +2.44），属判据在等效分支上的退化，按字面则该结果标注为探索性；"
       "建议修订为“每个留一源子集的 CI 仍在 ±δ 内”。R7 的 MDE 为 3.53pt 略大于 δ=3，与 TOST 通过不冲突，"
       "说明“排除 >3pt 的效应”这一句要限定在给定的统计功效下。")

D.H(d, "5.10　值不值得判：代价、边界与触发", 2)
D.H(d, "5.10.1　全量辩论的代价", 3)
D.P(d, f"全量辩论把总 wtok 从 {wt1/1e6:.2f}M 提高到 {wt2/1e6:.2f}M（+{tok_over:.1f}%），换来的准确率差为 "
       f"{boot['delta_pt']:+.2f} pt。因此在同源、等预算设定下，全量辩论是“多花 {tok_over:.0f}% 预算换一个等效的结果”。")
D.H(d, "5.10.2　打平线：触发判据要多准才划算", 3)
D.P(d, "设触发集里 C1 答错的比例为 p。由本数据：C1 答错时被 C2 救回的比例为 15.4%，C1 答对时被 C2 带偏的比例为 6.9%。"
       "触发带来的净收益为 0.154p − 0.069(1−p)；令其 ≥ 0 得 p ≥ 0.069/(0.154+0.069) ≈ 31%。"
       "即门控的 precision 只有超过 31%，触发辩论才在准确率上不亏。")
D.H(d, "5.10.3　几种触发策略与最好的门控", 3)
tb = ge_b["thresholds"]
def row(t):
    return [f"{t['tau']}", f"{t['trigger_rate']*100:.1f}%", f"{t['prec_wrong']:.3f}",
            f"{t['delta_pt']:+.2f}", f"[{t['ci95_pt'][0]:+.2f}, {t['ci95_pt'][1]:+.2f}]",
            f"{t['mcnemar_p']:.3f}", f"+{t['token_overhead_pct']:.1f}%"]
sel = [t for t in tb if t["tau"] in (0.3, 0.4, 0.5, 0.7, 0.8)]
D.CAP(d, "表 5-3　行为特征门控（c1_wrong）的阈值表：触发→用 C2，否则用 C1")
D.T(d, ["τ", "触发率", "P(错|触发)", "Δ(pt)", "95% CI", "McNemar p", "token 增"], [row(t) for t in sel],
    widths=[1.3, 1.7, 1.9, 1.4, 2.6, 1.8, 1.6])
D.P(d, f"oracle（完美知道 C1 会错则用 C2）的 Δ 为 {ge_b['oracle_c1wrong']['delta_pt']:+.2f} pt；最好的门控（τ=0.4）拿回约一半（+2.17pt，CI 不跨 0，p=.035）。"
       "打平线 31% 与门控 precision 69% 相比，说明这份门控值得用，但它只覆盖 26% 的题。")
D.H(d, "5.10.4　何时停：早停曲线", 3)
t5 = [t for t in es["stop_by_threshold"] if abs(t["thr"] - 0.5) < 1e-9][0]
D.P(d, f"用 C1 的 8 次采样做早停模拟：一致度达到 0.5 就停，平均采样 {t5['mean_samples']} 次，acc {t5['acc']:.4f}"
       f"（跑满 8 次为 .7017），总 wtok 省 {t5['token_save_pct']:.1f}%。8 张票里 {es['duplicate_votes']['mode_vote_share']*100:.1f}% 与最终众数相同，"
       f"首票即众数的题占 {es['duplicate_votes']['first_sample_is_majority']*100:.1f}%。")
D.H(d, "5.10.5　条件性：辩论只在难例上有用，而在难例上付出代价", 3)
D.P(d, "按 C1 是否答对拆开：C1 答不对的 182 题里，辩论救回 15.4%（28 题）；C1 答对的 418 题里，辩论把 29 题带偏（−6.9pt）。"
       "按 C1 自己的不确定度：平票 +10.4pt、一致度<0.5 +6.3pt、C1 不可判 +18.8pt。两项合计恰为零。"
       "需注意 182 题中 101 题本来就是 None（判定/抽取失败），不是真答错，二者须分列。")
D.CAP(d, "表 5-4　难度四级（难=云都错且 4b 错；异常=云都错但 4b 对；中间=4b 错但云有对；简单=4b 对）")
D.T(d, ["级", "定义", "题数"], [["难", "C1 与 C2 都错，且 4b 也错", "128"],
                                ["异常", "C1 与 C2 都错，但 4b 对", "26"],
                                ["中间", "4b 错，但 C1 或 C2 至少一个对", "236"],
                                ["简单", "4b 对，且非“云都错”", "210"]], widths=[1.5, 8.5, 1.8])
D.H(d, "5.10.6　门控信号来自哪里：题面文本没有信号", 3)
D.P(d, "把门控特征换成题面文本（统一 1024 字符 + <pad> 补齐），试了三种后端：字符 1–3gram TF-IDF + 逻辑回归、字符级 CNN、字符级 Transformer + attention pooling（GPU）。"
       "三种后端 4 分类 acc 为 .518/.505/.515（trivial 全猜中间 = .393），几乎不预测“难/异常”（难 recall 3.9%/6.3%/0.8%，异常 recall 0%），"
       "云都错 AUC .618/.607/.555，C1 错 AUC .608/—/.589，阈值表全部 Δ≤+1.0 且 CI 跨 0。")
D.CAP(d, "表 5-5　门控特征对比（5 折 OOF；文本=题面，行为=21 维模型行为特征）")
D.T(d, ["特征 / 后端", "4类 acc", "难 recall", "云都错 AUC", "C1错 AUC", "最好 Δ(pt)"],
    [["题面 tfidf_lr", ".518", "3.9%", ".618", ".608", "≤0"],
     ["题面 charcnn", ".505", "6.3%", ".607", "—", "+1.0（CI 跨 0）"],
     ["题面 attn_transformer", ".515", "0.8%", ".555", ".589", "−0.17 ~ −1.0"],
     ["行为特征 21 维（c1_wrong）", "—", "—", "—", ".82", "+2.17 [0.33,4.17]"]],
    widths=[4.0, 1.6, 1.5, 1.9, 1.6, 3.0])
D.P(d, "结论（负面结果）：该不该辩论，看题面看不出来，要问模型自己。 题面文本三种后端 AUC 都 ≤.62；行为特征（C1 八票一致度、平票、是否不可判等）AUC .82。"
       "这与 iMAD（44 维 self-critique 犹豫特征）、DOWN（confidence 触发）的做法一致。")

D.H(d, "5.11　同源盲区与跨厂商", 2)
D.H(d, "5.11.1　错误重叠：同源错得几乎一样", 3)
D.P(d, "C1 错时 C2 也错的比例为 85%（154/182）；C1 对时 C2 错只有 6.9%。"
       "错误集重叠（600 题）：C1 错 182、C2 错 183、天禧错 108、C1∩C2 154、C1∩C2∩天禧 82、"
       "C1、C2 都错但天禧对 72。天禧对错与 C1 错的相关虽也高于独立期望，但因天禧更强，不能据此断言“异质更独立”。")
D.H(d, "5.11.2　15 题单模型复检：多数是厂商盲区", 3)
D.P(d, "取“4b 三轮稳定对且 C1/C2 都错”的 15 题，用同厂模型（deepseek-flash）单题单模型、无讨论、无 persona、temperature 0.7 各跑 5 次："
       "11/15 五次全错且与 C1 同答；2/15 五次全对（其中 1 题是 4:4 平票按“最早出现”取到错项，1 题是 C1 八票 3:5 多数错而单人 5/5 对）；2/15 在 3/5–4/5 之间。"
       "→ 多数情形是厂商/模型的稳定盲区，不是被讨论带偏，也不像 gold 有误（4b 与天禧都对）。")
D.H(d, "5.11.3　链的跨厂商迁移", 3)
D.P(d, "同一批 120 题（4b 错且 C1 对，numeric/symbolic）配同一份 C1 的 1000 字“要点”（无答案）："
       "4b 答对 59.2%（solo 为 0），天禧答对 98.3%（它自己 solo 是 95.0%，链带来 +4 上 / 0 下）。"
       "→ 同一条链跨厂商仍有效；幅度受接收模型能力上限约束（天禧已近天花板）。链长曲线（附录 D）：120 字 21.7% → 1000 字 59.2% → 4000 字 97.5%。")
D.H(d, "5.11.4　seed 噪声的量级（记录档）", 3)
D.P(d, "天禧同题三次（无联网）：acc .820/.825/.807；三次答案全等 83.8%，即 16.2% 的题至少变过一次；3/3 对 452、0/3 68。"
       "这说明“同模型两次不一致”确实存在（量级一成的题），但不足解释主结论：600 题配对下 Δ 的 CI 仍是 [−2.67, +2.33]。")

D.H(d, "7.6　数据修正与离线重判（C-130）", 2)
D.P(d, "27 条 theoremqa 布尔题（gold=True/False，choices 为空）原被标为 answer_type=choice，导致 judge 报 gold_parse_fail、记 None。"
       "修正为 text，并加入布尔归一（yes/true/对/是 → True；no/false/错/否 → False），用已存答案离线重判，不重调模型。"
       "整档变化：C1 .678→.697（none 112→101）、4b .363→.393（90→72）、天禧 .777→.820（70→44）。明细见 runs/analysis/answer_type_fix.json。")

D.H(d, "7.7　预注册偏离记录", 2)
D.P(d, "1) §16 自适应 N 方案作废，由 §17 的 ¥0.05 等预算判据 + 固定 N=8 取代；2) §4 中 B_k 的表述按 §17；"
       "3) R1 留一源同号判据在等效结论上退化，建议修订为“每个留一源子集 CI 仍在 ±δ 内”；"
       "4) 新增 §18 思考条件口径；5) 天禧：仓库不出现、论文可出现；6) C2 首轮一致率 68.5% 未达 70% 阈值，未触发升温（如实记录）。")

D.H(d, "附录 D　4b 链长曲线（上下文蒸馏性质，探索性）", 1)
D.P(d, "子集：4b solo 错且 C1 对的 120 道 numeric/symbolic 题。给 4b 的 after 输入 = 题面 + C1 推理原文按字数截断的要点（无答案行）+ 分歧。")
D.T(d, ["要点字数", "被带对", "正确率", "parse_fail"],
    [["0（solo）", "0/120", "0%", "—"], ["120", "26/120", "21.7%", "8"], ["300", "30/120", "25.0%", "8"],
     ["600", "41/120", "34.2%", "7"], ["1000", "71/120", "59.2%", "1"], ["2000", "106/120", "88.3%", "1"],
     ["4000（≈全文）", "117/120", "97.5%", "0"], ["答案可见（另 100 条）", "100/100", "100%", "—"]],
    widths=[3.6, 2.4, 2.4, 2.4])
D.P(d, "曲线 S 形：短摘几乎带不动，接近全文时到 97.5%；“答案可见”是 100% 照抄（adopt）。")

D.H(d, "附录 E　门控阈值表 + 难度四级", 1)
D.P(d, "（表见正文表 5-3 与表 5-4。）补充：c1_wrong 门控 OOF AUC .82；c2_fix .78（基率 4.7%）；c2_changes .69；c2_harm .70；escalate_tianxi .85。")

D.H(d, "附录 F　错误重叠与天禧三次重复", 1)
D.P(d, "错误重叠（600 题）：C1 错 182、C2 错 183、天禧错 108；C1∩C2 154（85% of C1-wrong）；C1∩天禧 86；C2∩天禧 85；三者都错 82；"
       "C1、C2 都错但天禧对 72；4b∩天禧 94；四者都错 76。")
D.P(d, "天禧三次重复：acc .820/.825/.807；三次答案全等 503/600（83.8%），对错分布 3/3 对 452、2/3 35、1/3 45、0/3 68。")

outp = OUT / "thesis_v3_new_sections.docx"
d.save(str(outp))
print("saved:", outp, outp.stat().st_size, "bytes")