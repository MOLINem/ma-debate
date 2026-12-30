import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
import pathlib, sys
sys.path.insert(0, str(pathlib.Path(_R(r"docs\thesis"))))
from build1 import base, H, P, CAP, T   # 复用格式函数（会重新生成封面，后面覆盖保存）
from docx import Document
OUT = pathlib.Path(_R(r"docs\thesis")); DOC = OUT/'thesis_draft.docx'

doc = base()
for _ in range(6): P(doc,'',indent=False)
P(doc,'本科毕业论文（设计）',center=True,bold=True,size=22)
for _ in range(3): P(doc,'',indent=False)
P(doc,'多学科覆盖在多智能体推理中的\n收益边界与承重环节审计方法',center=True,bold=True,size=18)
for _ in range(2): P(doc,'',indent=False)
P(doc,'Boundary Conditions of Multi-Discipline Coverage in\nMulti-Agent Reasoning and a Load-Bearing Step Audit Method',center=True,italic=True,size=11)
for _ in range(6): P(doc,'',indent=False)
for line in ('学    院：____________________','专    业：____________________',
             '姓    名：____________________','学    号：____________________',
             '指导教师：____________________','完成日期：____________________'):
    P(doc,line,center=True,size=14)
doc.add_page_break()

H(doc,'摘　要',1)
P(doc,'多智能体辩论被广泛用于提升大语言模型的推理能力，其典型假设是：让多个学科视角的智能体独立作答再聚合，可以覆盖单一模型的知识盲区。本文对这一假设进行系统检验，并在检验过程中逐步发现：真正决定结论的不是模型能力，而是评测口径与任务结构。')
P(doc,'本文构建了一套包含三层学科路由、动态成员数截断、概念覆盖缺口检测与序贯概率比检验终止的多智能体推理系统，共实现五个版本。在此基础上完成了十五项需求规格的逐条代码审计、四类消融实验、级联误差分解与按学科需求分层的对照实验。')
P(doc,'主要结论有三。第一，在等成本口径下多智能体系统相对单模型无可测收益：n=230 上准确率差为 +2.6 个百分点，分层后同邻域层 +2.5 个百分点（符号检验 p=0.194）、跨领域层 +2.9 个百分点（p=0.250），均不显著。第二，受限级联的救回率严格为 0，且人格标签不改变单模型答案（40 题 0 个不一致对），说明多学科投票在行为层面等价于单模型。第三，任务结构而非学科数量决定架构选择：多判据独立判定后汇总宜用分解加确定性合成（3/3 稳定正确），纯算术链宜用规则直编加代码执行（3/3 稳定正确），而全员解整题再投票在两类任务上均失败。')
P(doc,'本文的次要贡献是提出了一套承重环节审计方法，包括唯一判据、五类分栏与三类强制校验，并以合成输入完成 10/10 的架构不变式自检。该方法可用于审计任意多环节推理，包括单模型输出。')
P(doc,'本文的局限在于统计功效不足。功效分析表明，若要在 80% 功效下检出 2 个百分点的差异，需要约 611 道配对样本；本文实际完成的配对样本为 230 道。因此上述结论应视为探索性证据，而非确定性判定。')
P(doc,'关键词：多智能体辩论；学科路由；等成本口径；承重环节；评测方法',indent=False,bold=True)
doc.add_page_break()
H(doc,'Abstract',1)
P(doc,'Multi-agent debate is widely used to improve the reasoning ability of large language models, on the assumption that aggregating independent answers from multiple disciplinary perspectives can cover the blind spots of a single model. This thesis tests that assumption systematically, and finds in the process that what actually determines the conclusion is not model capability but evaluation protocol and task structure.')
P(doc,'We build a multi-agent reasoning system with three-level disciplinary routing, dynamic member truncation, concept-coverage gap detection and SPRT-based termination, implemented in five versions. On this basis we conduct a line-by-line audit of fifteen specification items against the code, four classes of ablation, cascade error decomposition, and a paired experiment stratified by disciplinary demand.')
P(doc,'Three conclusions follow. First, under an equal-cost protocol there is no measurable gain: on n=230 the accuracy difference is +2.6 points, and after stratification +2.5 points within-neighbourhood (sign test p=0.194) and +2.9 points cross-domain (p=0.250), neither significant. Second, the rescue rate of the restricted cascade is exactly zero, and persona labels do not change single-model answers (0 discordant out of 40), implying that multi-disciplinary voting is behaviourally equivalent to a single model. Third, task structure, not discipline count, determines architecture choice.')
P(doc,'A secondary contribution is a load-bearing step audit method: a single criterion, a five-way classification, and three mandatory validations, verified by a 10/10 synthetic self-test of architectural invariants.')
P(doc,'The main limitation is statistical power: about 611 paired samples would be required for 80% power at a 2-point effect, whereas 230 were completed. The conclusions should therefore be read as exploratory.')
P(doc,'Keywords: multi-agent debate; disciplinary routing; equal-cost protocol; load-bearing step; evaluation methodology',indent=False,bold=True)
doc.add_page_break()

# ==================== 第1章 ====================
H(doc,'第1章　绪论',1)
H(doc,'1.1　研究背景',2)
P(doc,'自回归语言模型在单次生成中倾向于给出流畅但可能错误的结论，且错误往往伴随高置信度。为缓解这一问题，多智能体辩论（Multi-Agent Debate）被提出：让多个智能体就同一问题独立生成立场，互相审视，再聚合为最终答案。其直觉基础是：不同视角的独立错误可以互相抵消，从而提升整体可靠性。')
P(doc,'在此之上，一个更进一步的假设被广泛采用，即学科专业化假设：若让智能体分别扮演不同学科的角色（化学家、物理学家、统计学家等），则它们能够覆盖单一模型的知识盲区，尤其在跨学科问题上产生显著增益。这一假设隐含三个前提：（一）学科视角能够改变模型的实际输出；（二）不同学科的错误相互独立；（三）问题确实需要多个学科。')
P(doc,'本文的工作即是对这三个前提的系统检验。检验过程中反复出现的一个现象是：结论对评测口径高度敏感，而对模型能力相对不敏感。因此本文把评测口径本身作为研究的第一类对象。')
H(doc,'1.2　问题提出',2)
P(doc,'本文要回答三个问题。')
P(doc,'问题一：在成本可比的前提下，多学科子系统是否优于单模型？此处的成本可比指加权 token 数相等（输入 token 数加二倍输出 token 数），而非调用次数相等。')
P(doc,'问题二：若存在收益，收益来自何处？是来自学科视角的独立性、来自样本多次采样的方差削减，还是来自额外的 token 预算？')
P(doc,'问题三：若收益不存在，那么应当依据什么选择架构？本文的答案是任务结构，并给出可操作的结构映射。')
H(doc,'1.3　本文贡献',2)
P(doc,'贡献一：在等成本口径下，给出多学科覆盖无可测收益的实证。n=230 的配对实验中准确率差 +2.6 个百分点，95% 置信区间跨越零；分层后同邻域与跨领域两层的符号检验 p 值分别为 0.194 与 0.250。')
P(doc,'贡献二：给出三条机制层面的否定证据。（一）覆盖机制没有工作对象：600 道标注题目中每题所需学科数的中位数为 1，74% 为单学科；候选池 K=10 时所需学科的召回率已达 1.000。（二）受限级联的救回率严格为 0，逐级下降呈乘性关系（预测 0.433，实测 0.392）。（三）人格标签不改变单模型答案，40 道题上多学科投票与单模型的不一致对为 0。')
P(doc,'贡献三：提出承重环节审计方法。以唯一判据（承重等价于去掉该环节终值改变）为基础，配合五类分栏与三类强制校验，可以对任意多环节推理进行结构性审计。该方法与智能体数量无关。')
H(doc,'1.4　论文结构',2)
P(doc,'第2章综述相关工作；第3章描述系统设计与十五项需求规格审计；第4章说明评测口径及其修正历史；第5章给出五组实验结果；第6章提出承重环节审计方法；第7章总结结论与边界条件。')
doc.add_page_break()

# ==================== 第2章 ====================
H(doc,'第2章　相关工作',1)
H(doc,'2.1　多智能体辩论',2)
P(doc,'多智能体辩论的核心流程为：为同一问题实例化多个智能体，令其在首轮独立作答，之后各轮可见他人立场并修正自身答案，最后由投票或裁判聚合。已有工作表明该方法在算术推理与事实性问答上可提升准确率，但也有研究指出其收益在模型能力提升后迅速衰减，且存在从众效应导致的错误放大。')
P(doc,'本文的观察补充了另一条：即便在模型能力固定的条件下，观测到的收益也高度依赖于是否做了成本对齐、答案抽取是否一致、采样次数是否相等。第4章将给出量化证据。')
H(doc,'2.2　路由与专家混合',2)
P(doc,'按学科或领域路由到专家是提升大模型专业性的常见手段。相关工作包括基于检索的领域路由、基于门控网络的混合专家模型，以及基于主控模型的任务分解。本文采用三级路由：门类级、一级学科级、原始学科级，并在学科池内以嵌入相似度选人。')
P(doc,'需要指出，路由的正确性与路由的价值是两个问题。本文发现路由可以被训练得相当准确（同分布 top-3 召回 0.947），但准确的由路并不自动带来端到端收益，因为下游的聚合环节可能完全抵消上游的改进。第5章第4节给出该现象的直接证据：把缺口检测的触发率从 18/24 提升到 22/24，成本上升 37%，准确率不变。')
H(doc,'2.3　早停与序贯检验',2)
P(doc,'为控制辩论成本，序贯概率比检验被用于决定何时停止。其做法是：每轮由裁判给出共识分数，累积对数似然比，越过边界即停止。相关工作报告可在保持准确率的同时把调用量降低数倍。')
P(doc,'但该方法成立的前提是裁判分数与真实正确率之间存在可校准的映射。本文在自己的数据上拟合 Beta 似然后发现：拟合优度良好并不等于校准有效。在真实分布上，假接受率由 7.88% 上升到 20.60%，为原假设的四点一倍；重新校准可将假接受率压回 0.32%，但检验功效从 98.6% 跌至 16.3。第5章第5节给出完整数据。')
H(doc,'2.4　相关工作与本文的关系',2)
P(doc,'上述工作在各自设定下均成立。本文不否定多智能体辩论或学科路由本身，而是指出：当把成本对齐、抽取一致、采样等量这三个条件同时施加时，报告过的增益在本文的数据与任务上不再出现。本文因此把重点从构造更强的系统转向刻画收益的边界条件，并给出在边界之外仍然有效的结构性方法。')
doc.add_page_break()
doc.save(DOC)
print('build2 OK', DOC.stat().st_size, 'bytes')
