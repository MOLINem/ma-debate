# -*- coding: utf-8 -*-
"""第5部分：第6章 应用二（第三方实现）+ 第7章 验证与可复现 + 第8章 结论。"""
import pathlib
from docx import Document
from docx.shared import Pt, Cm
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn

DOC = pathlib.Path(r"G:\ma-debate\docs\thesis\v2\thesis_v2.docx")
d = Document(str(DOC))

def H(t, lvl=1):
    h = d.add_heading(t, level=lvl)
    for r in h.runs:
        r.font.name="Times New Roman"; r._element.rPr.rFonts.set(qn("w:eastAsia"), "黑体")
def P(t, indent=True, center=False, bold=False, size=None):
    p = d.add_paragraph()
    p.paragraph_format.first_line_indent = Pt(24) if (indent and not center) else Pt(0)
    p.paragraph_format.left_indent = Pt(0)
    if center: p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run(t)
    r.font.name="Times New Roman"; r._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
    if bold: r.font.bold=True
    if size: r.font.size=Pt(size)
def CAP(t):
    p = d.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.first_line_indent = Pt(0)
    r = p.add_run(t); r.font.size=Pt(10.5); r.font.bold=True
    r.font.name="Times New Roman"; r._element.rPr.rFonts.set(qn("w:eastAsia"), "黑体")
def T(header, rows, widths=None):
    tb = d.add_table(rows=1, cols=len(header)); tb.style="Table Grid"
    tb.alignment = WD_TABLE_ALIGNMENT.CENTER
    def put(c, txt, b=False):
        c.text=""
        pp=c.paragraphs[0]; pp.alignment=WD_ALIGN_PARAGRAPH.CENTER
        pp.paragraph_format.first_line_indent=Pt(0)
        r=pp.add_run(str(txt)); r.font.size=Pt(10.5); r.font.bold=b
        r.font.name="Times New Roman"
        r._element.rPr.rFonts.set(qn("w:eastAsia"), "黑体" if b else "宋体")
    for i,h in enumerate(header): put(tb.rows[0].cells[i], h, True)
    for row in rows:
        cs=tb.add_row().cells
        for i,v in enumerate(row): put(cs[i], v)
    if widths:
        for i,w in enumerate(widths):
            for row in tb.rows: row.cells[i].width = Cm(w)

# ================= 第6章 =================
H("第6章　应用二：第三方实现的审计",1)
P("第5章的应用对象是本文自己实现的系统，存在一个明显的质疑：方法是按自己的代码设计的，是否只对自己的系统有效。本章回答这一质疑，对象是一个与本文无关的第三方树搜索实现。")
P("审计为纯静态：不运行被测代码，不调用任何模型，仅依据源码与官方脚本参数得出结论。随后用 mock 复刻其循环结构，使结论可离线复现。")

H("6.1　被审对象",2)
P("该实现的文本生成任务采用广度优先策略。主循环每步做三件事：生成、评估、选择。生成阶段对当前每个候选展开若干续写；评估阶段调用模型对全部候选打分或投票；选择阶段按分数保留若干个。三个阶段的参数由命令行脚本给定。")
P("其官方文本脚本的参数为：生成候选数 5，评估采样数 5，选择保留数 1，生成提示为思维链，温度为 1.0。")

H("6.2　五类分栏",2)
CAP("表6-1　该实现的环节分栏")
T(["环节","去掉后的后果","类型","依据"],
  [["生成候选数 5","只剩 1 个候选，退化为单次思维链","承重型","候选数 5 变 1"],
   ["评估（投票 5 次）","无法排序，取第一个候选","承重型","决定 5 选 1"],
   ["选择（保留 1 个）","与评估不可分离","成对承重","缺一无法定义输出"],
   ["外层循环 2 步","只出计划，不写正文","承重型","输出不完整"],
   ["树搜索结构","无变化","不承重型","见 6.3"],
   ["评估采样数 5 到 1","只改投票方差","降噪型","不改链路结构"]],
  [4.2,6.0,2.6,4.0])
P("分栏中出现了第3章定义的成对承重：评估与选择单独看都是承重的，但二者不能分别去掉——没有评估则选择无排序依据，没有选择则无法确定输出。因此应视为一个自由度，而非两个。")

H("6.3　核心发现：被宣称的搜索不承重",2)
P("该实现的论文与代码都描述了树搜索：展开多个候选、评估、保留若干条路径继续。但保留路径数为 1，这意味着每一步之后只有一条路径存活，下一步从这一条再展开。")
P("按第3章判据，若去掉搜索结构后终值不变，则搜索不承重。为验证，本文按其主循环的逻辑做了 mock 复刻：保留生成、评估、选择三个阶段，用固定返回值的伪模型替代真实调用，记录每一步之后的存活节点数。")
CAP("表6-2　两种参数下的节点数序列（mock 复刻）")
T(["保留路径数","各步后节点数","最大同时存活","是否分叉","模型补全次数"],
  [["1（官方脚本实际值）","[1, 1, 1]","1","否","20"],
   ["3（对照）","[1, 3, 3]","3","是","30"]],
  [4.5,3.5,3.0,2.5,3.5])
P("结果明确：在官方脚本的参数下，节点数序列恒为 1，树从未分叉。该配置等价于两步的 best-of-5，每步用 5 次投票排序；与单次思维链的差别在候选数量与评分，不在搜索。")
P("这一结论有三点必须说明。第一，它是配置后果，不是方法错误：保留路径数大于 1 时就会分叉，表6-2 第二行给出了对照。第二，它不否定树搜索方法本身的价值，只否定该配置下搜索环节承重。第三，本文未核对原作者是否已在论文中讨论这一退化情形，故不宣称这是新发现。")
P("但对使用该实现做实验的人来说，这条结论有实际意义：如果以单次思维链为基线、以该脚本为实验组，两者之差不能归因于搜索，只能归因于 best-of-5 加评分选择。")

H("6.4　另外三项发现",2)
P("发现二，一条静默降级路径。投票结果由正则表达式从模型输出中解析。解析失败时该票被丢弃，仅打印一行提示，不重试、不报错。若各次解析全部失败，分数向量全为零；此时贪心选择在平局下按编号升序，即永远选中第一个候选。结果是评估环节静默退化为取第一个样本，而这一退化在最终准确率上无法分辨。")
P("发现三，生成与评分不同源。生成阶段使用命令行指定的后端模型，而最终连贯性评分函数硬编码了另一个固定模型。用更强的模型打分是常见做法，但它意味着报告中的连贯性分数不能完全归因于被评测模型；若二者为同一模型，则还存在自我偏好。")
P("发现四，一处潜在缺陷。在按值评估的分支中，重复候选被赋值为 0 而非复用已算出的分数，于是一个重复出现的好候选会被压到最低分。该分支在官方文本脚本下不触发，属未验证路径，但它同样符合静默降级的形态。")

H("6.5　本章结论",2)
CAP("表6-3　第三方实现审计结果汇总")
T(["项","结果"],
  [["承重环数","2 个（候选数、排序）"],
   ["成对不可分","1 对（评估与选择）"],
   ["宣称承重但实际不承重","1 个（搜索结构）"],
   ["静默降级路径","1 条（投票解析失败）"],
   ["模型不一致","1 处（评分模型硬编码）"],
   ["潜在缺陷（未触发分支）","1 处（重复候选置零）"]],
  [7.0,7.5])
P("本章的意义不在这些发现本身的分量，而在于它们是在不运行代码的前提下得到的，且其中最关键的一条可由 mock 复刻离线复现。这说明第3章的方法不依赖本文的数据集、模型与实验规模。")
P("同时必须承认四项限制：单案例；静态审计而非运行时验证；结论与配置绑定；可能复现了原作者已知的事实。")

# ================= 第7章 =================
H("第7章　方法验证与可复现性",1)
P("本章回答一个方法学问题：如何证明审计工具本身可靠。答案分两层：对审计工具施加合成输入的不变式自检，以及对全部结论提供可离线重建的路径。")

H("7.1　架构不变式自检",2)
P("自检使用人工构造的合成输入，不调用任何模型，可在秒级完成。九条不变式如下。")
CAP("表7-1　架构不变式自检项")
T(["编号","不变式","含义"],
  [["①","步骤解析","能正确切分带步骤标记的草稿"],
   ["②","分域分组","能按学科把步骤归入正确的专家组"],
   ["③","分域隔离","专家只能看到自己邻域内的步骤"],
   ["④","修正解析","能从自然语言陈述中提取结构化的修正"],
   ["⑤","无效修正被拒","数字相同的伪修正必须被判定为无效"],
   ["⑥","越界步号被识别","引用不存在步骤的修正必须被拒绝"],
   ["⑦","无修正不合并","没有有效修正时不产生修改"],
   ["⑧","符号级等价判定","只改措辞不改公式的修正判定为无效"],
   ["⑨","合并凭据","只有通过了前三类校验的修正可进入合并"]],
  [1.6,4.5,8.0])
P("自检的十项断言全部通过。这一步的价值在于：它把方法的核心约束写成了可执行的检查，而不是文档中的声明。第5章十五项规格审计发现八项未执行，正是缺少这种检查的后果——若当时有不变式自检，未执行的机制会在第一时间暴露。")

H("7.2　结论的可离线重建",2)
P("论文中的七张数据表全部来自归档的运行结果，可由仓库内脚本离线重建，不需要重新调用任何模型。重建命令为单条：运行复现脚本的表格子命令。")
P("这一点针对的是多智能体研究中的一个常见困难：结论依赖特定模型、特定时间、特定采样，第三方难以复现。本文的处理方式是把运行结果与计算逻辑一并归档，使表格可重算，从而使审计可复核。")

H("7.3　测试与检查项",2)
CAP("表7-2　仓库中的离线检查项")
T(["检查","内容","是否需模型"],
  [["架构自检","九条不变式，十项断言","否"],
   ["表格重建","七张数据表由归档结果重算","否"],
   ["标注完整性","六百条标注存在且字段齐全","否"],
   ["无硬编码路径","源码中不得残留本机绝对路径","否"],
   ["无明文密钥","仓库可见文件中不得出现密钥","否"],
   ["环境预检","编码、行尾、配置可解析性","否"],
   ["语法检查","全部 Python 文件可编译","否"]],
  [3.5,8.0,3.0])
P("环境预检一项来源于一次真实的失败。仓库首次上线时持续集成报错，表现为测试步骤在不足一秒内失败。初判为测试逻辑问题，方向有误；实际原因是项目配置文件带有字节顺序标记，配置解析器直接拒绝，测试根本未被加载。同一问题还出现在三十余个文本文件中，其中包括行尾规则文件——它的首行因该标记而失效，使行尾规范化整体失灵。修复方式是清除全部标记，并把「任何文本文件带标记」加入预检项。")

H("7.4　自我推翻作为方法有效性的证据",2)
P("本文认为，一套审计方法是否有效，一部分证据来自它能否推翻使用者自己的结论。本文记录中的自我推翻包括以下几项。")
CAP("表7-3　研究过程中的自我推翻记录")
T(["编号","被推翻的结论","推翻方式"],
  [["一","多学科覆盖带来显著增益","口径修正后效应从 30 个百分点降至 2.6"],
   ["二","十五项规格均已实现","逐条代码审计发现八项未执行"],
   ["三","我自己的测试是有效的","发现测试为空，未验证任何东西"],
   ["四","演示程序给出正确结果","实测给出错误答数，源于删去了一条提示要求"],
   ["五","持续集成失败是测试逻辑问题","实为配置文件编码问题"],
   ["六","增加层级可提升级联准确率","救回率严格为 0"]],
  [1.8,7.0,6.0])
P("这些记录写入了公开的变更日志，共七十余条。它们不是为了自我批评，而是方法有效性的直接证据：若一套判据从未推翻使用者的任何结论，它大概率没有在被真正使用。")

H("7.5　开放与限制",2)
P("全部代码、实验记录、标注与复现脚本已公开。仓库含九百余个文件，约十兆字节，不含模型权重与受限数据集。持续集成在三个 Python 版本上执行全部离线检查，当前为通过状态。")
P("限制同样明确：复现的是计算路径，不是模型输出；模型版本变化会使原始输出不可重现。本文的应对是把原始输出一并归档，使结论可复核而非仅可重跑。")
d.add_page_break()

# ================= 第8章 =================
H("第8章　结论与边界条件",1)
H("8.1　主要结论",2)
P("第一，多环节推理系统普遍存在宣称机制与实际承重机制的落差。本文在三个不同来源的系统中观察到这一现象：自建的十五项规格中有八项未执行；第三方的树搜索在默认配置下不分叉；本文的合成模块被表达式层面的等价变换绕过。")
P("第二，承重性可以由单一判据判定，且该判定不依赖模型能力与样本量。配合五类分栏、条件数分段与三类强制校验，审计可在不运行被测系统的前提下给出结构性结论，并在第三方代码上得到验证。")
P("第三，覆盖策略是否值得，可由设计效应给出定量判据。代入实测参数后临界相关度为 0.439：模型越稳定，覆盖越不划算。这为「模型越强、多智能体优势越小」这一经验观察提供了机制解释。")
P("第四，本文自建系统在等成本口径下无可测收益。n=230 的配对比较给出 +2.6 个百分点，分层后均不显著。三条机制层面的否定证据同时成立：所需学科数中位数为 1、受限级联救回率严格为 0、人格标签不改变单模型答案。")

H("8.2　边界条件",2)
P("结论的适用范围受三类边界限制。")
P("题库边界。本文题库为大学水平学科题，跨门类题目占 31.3%。在需要更多学科的任务上，覆盖策略的工作对象更多，定量判据给出的优势会更大。因此本文的负结果不外推到多学科占比更高的场景。")
P("成本边界。成本倍数取 3.8。若成本倍数降低，反复采样的等效数下降，覆盖的相对优势上升；反之亦然。表3-2 给出了完整敏感性。")
P("模型边界。全部实验基于单一后端模型。相关性参数随模型而变，而定量判据的结论直接依赖该参数。换模型需重新估计。")

H("8.3　局限",2)
P("其一，统计功效不足。按 2 个百分点的效应量、80% 检验效能计算，需约 611 道配对题，本文实做 230 道。因此主实验结论应视为探索性证据。这一局限不影响第3章方法本身，但影响第5章实证结论的强度。")
P("其二，学科池只有 85 个一级学科。像热力学这样细粒度的学科不在池中，属目录缺口；扩大候选池不能弥补，只能扩充学科目录。")
P("其三，跨源泛化不足。门控从数学题迁移到中文学科题时，前三召回从 0.967 降至 0.574。")
P("其四，分解依赖单次模型调用。同一道题两次分解可能不同，本文用冻结机制缓解，但这意味着结论部分依赖于某一次特定分解。")
P("其五，第三方审计为单案例、静态审计。结论与具体配置绑定，且未核对原作者是否已知。")

H("8.4　未来工作",2)
P("其一，补齐功效。把配对题量增至 611 道以上，并补三个基线：同成本单模型、自洽采样、全员解整题加投票。这是把探索性证据升格为确证性证据的必要条件。")
P("其二，扩展方法的验证面。在一个以上的第三方系统上做审计，特别是能在运行时验证的案例，以补足静态审计的不足。")
P("其三，扩充学科目录至细粒度学科，检验目录缺口是否为覆盖失效的真实边界。")
P("其四，把不变式自检推广为通用检查框架，使多环节系统的机制执行状态可在提交前自动化验证。")
d.add_page_break()

# ---------- 参考文献 ----------
H("参考文献",1)
refs = [
 "[1] Wei J, Wang X, Schuurmans D, et al. Chain-of-thought prompting elicits reasoning in large language models. NeurIPS, 2022.",
 "[2] Yao S, Yu D, Zhao J, et al. Tree of thoughts: deliberate problem solving with large language models. NeurIPS, 2023.",
 "[3] Du Y, Li S, Torralba A, et al. Improving factuality and reasoning in language models through multiagent debate. ICML, 2024.",
 "[4] Liang T, He Z, Jiao W, et al. Encouraging divergent thinking in large language models through multi-agent debate. EMNLP, 2024.",
 "[5] Smit A P, Duckworth P, Grinsztajn N, et al. Should we be going MAD? A look at multi-agent debate strategies for LLMs. ICML, 2024.",
 "[6] Wang X, Wei J, Schuurmans D, et al. Self-consistency improves chain of thought reasoning in language models. ICLR, 2023.",
 "[7] Huang J, Chen X, Mishra S, et al. Large language models cannot self-correct reasoning yet. ICLR, 2024.",
 "[8] Madaan A, Tandon N, Gupta P, et al. Self-refine: iterative refinement with self-feedback. NeurIPS, 2023.",
 "[9] Shazeer N, Mirhoseini A, Maziarz K, et al. Outrageously large neural networks: the sparsely-gated mixture-of-experts layer. ICLR, 2017.",
 "[10] Jacobs R A, Jordan M I, Nowlan S J, et al. Adaptive mixtures of local experts. Neural Computation, 1991.",
 "[11] Wald A. Sequential tests of statistical hypotheses. Annals of Mathematical Statistics, 1945.",
 "[12] Kish L. Survey Sampling. Wiley, 1965.",
 "[13] Efron B, Tibshirani R J. An Introduction to the Bootstrap. Chapman and Hall, 1993.",
 "[14] Pineau J, Vincent-Lamarre P, Sinha K, et al. Improving reproducibility in machine learning research. JMLR, 2021.",
 "[15] Dodge J, Gururangan S, Card D, et al. Show your work: improved reporting of experimental results. EMNLP, 2019.",
 "[16] Huang Q, Tao J, Chen Z, et al. Annoying errors in LLM evaluation: a survey. arXiv, 2024.",
 "[17] Zheng L, Chiang W L, Sheng Y, et al. Judging LLM-as-a-judge with MT-bench and Chatbot Arena. NeurIPS, 2023.",
 "[18] Chen M, Tworek J, Jun H, et al. Evaluating large language models trained on code. arXiv, 2021.",
 "[19] Srivastava A, Rastogi A, Rao A, et al. Beyond the imitation game: quantifying and extrapolating the capabilities of language models. TMLR, 2023.",
 "[20] Rein D, Hou B L, Stickland A C, et al. GPQA: a graduate-level Google-proof Q&A benchmark. arXiv, 2023.",
]
for r in refs: P(r, indent=False, size=10.5)

d.add_page_break()
H("致　谢",1)
P("本文的绝大部分内容来自失败。五个版本的系统里，有四个没有达到设计目标；十五项规格里有八项从未执行；一篇已经写好的结论在口径修正后方向翻转。把这些写下来的过程，比做出任何一个能跑的系统都更费力气。")
P("感谢指导教师在选题阶段的宽容，允许一个本科阶段的学生去做一件大概率没有正面结果的事情。感谢实验室同学在若干次讨论中指出我论证中的漏洞，其中至少三次直接导致了后续的自我推翻。")
P("感谢开源社区。本文审计的第三方实现、使用的评测数据集与推理框架均为公开成果。本文的全部代码与实验记录亦已公开，如果能对后来者节省一点重复试错的成本，这些失败就有了额外的意义。")
P("最后感谢家人一如既往的支持。")
d.save(str(DOC))
print("part5 saved:", DOC.stat().st_size, "bytes")
