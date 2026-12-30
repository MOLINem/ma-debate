# -*- coding: utf-8 -*-
"""第2部分：第1-2章。"""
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

# ================= 第1章 =================
H("第1章　绪论",1)
H("1.1　研究背景",2)
P("多环节推理系统是当前大语言模型应用的主流形态。多智能体辩论让若干智能体独立作答后聚合；思维链与树搜索把一次生成拆成多步并加以评估；级联分类器让上游模型筛掉简单样本、把难样本交给下游模型。这些系统在论文与工程报告中通常给出三样东西：一个架构描述、一个端到端准确率、以及若干条机制有效的声明。")
P("问题在于，架构描述里写了什么，与运行时真正决定输出的环节，是两件不同的事。一个环节可以存在于代码中却从不执行；可以执行却不影响结果；可以在某份文档里被称为关键，而在实际的数值链条上完全不起作用。端到端准确率无法区分这些情形，因为它只测输入到输出的映射，不测映射内部哪一段在起作用。")
P("本文在研究与实现过程中反复遇到这一现象，其中三例最能说明问题。")
P("第一例来自本文自己实现的多智能体系统。设计文档列出了十五项机制，代码里也都有对应函数。但逐条核对执行路径后发现，其中八项从未被调用——包括辩论轮数，它恒为 1，意味着在多轮辩论这件事上，系统实际上只跑了一轮。在修复之前，所有关于辩论增益的分析都建立在一个未执行的前提上。")
P("第二例来自一个第三方的树搜索实现。它的论文与代码都明确描述了广度优先的树搜索：每步展开多个候选、用模型评估、保留若干条路径。但在其官方文本生成脚本里，保留路径数被设为 1。于是每一步之后只活下来一个节点，下一步从这一个节点再展开——节点数序列恒为 1，树从未分叉。被宣称的搜索环节在这个配置下不决定任何东西。")
P("第三例来自本文的一个合成模块。它的任务是按给定规则把若干中间量算成最终答案，并带有变量覆盖检查。检查要求表达式必须用到每一个变量。模型给出的表达式确实用到了，但写法是把某个变量除以它自己——值为 1，等于塞进去凑数。检查通过，语义无效。")
P("这三件事的形态不同，病根相同：机制存在，不等于机制承重。而现有评测方法只报端到端指标，缺少一种只依赖结构、不依赖模型能力的判别手段。")

H("1.2　研究问题",2)
P("本文要回答三个问题。")
P("问题一：如何判定一个环节是否真正决定最终结果？需要一条可操作的判据，且该判据不依赖模型能力、不依赖样本量、可被第三方复核。")
P("问题二：不承重的环节是否同质？如果不承重有多种成因，判断它们的成本与含义都不同，就需要分类，否则会把本可承重的环节误判为不重要。")
P("问题三：在给定成本下，两种策略（多学科覆盖与反复采样）哪一种更值得？需要把这一比较从经验判断变成可计算的判据。")

H("1.3　本文贡献",2)
P("贡献一：提出承重环节审计方法。以唯一判据为基础，配合五类分栏、条件数分段与三类强制校验，可在不运行被测系统的前提下给出结构性结论。该方法在两个系统上应用，其中一个不是本文实现的。")
P("贡献二：给出覆盖策略有效性的定量判据。以设计效应比较两种策略的有效信息量，得到临界条件；代入实测参数后得到临界相关度为 0.439，即当模型自身的错误相关性低于该值时，覆盖策略不再优于反复采样。这解释了为何模型越强、多智能体越难体现优势。")
P("贡献三：在多智能体系统上给出等成本口径下的实证。十五项规格审计发现八项未执行；修复后的配对实验（n=230）给出 +2.6 个百分点的差值，分层后均不显著。同时给出三条机制层面的否定证据：所需学科数的中位数为 1、受限级联的救回率严格为 0、人格标签不改变单模型答案。")
P("贡献四：全部代码、实验记录与复现脚本已公开，论文中的七张表可由归档结果离线重建，不需要重新调用任何模型。")

H("1.4　论文结构",2)
P("第2章综述相关工作；第3章给出审计方法，是本文的核心；第4章说明评测口径及其修正过程；第5章为第一个应用，即本文自建的多智能体系统；第6章为第二个应用，即第三方树搜索实现；第7章给出方法验证与可复现性；第8章总结结论与边界条件。")
d.add_page_break()

# ================= 第2章 =================
H("第2章　相关工作",1)
H("2.1　多智能体辩论",2)
P("多智能体辩论的基本流程是：对同一问题实例化多个智能体，首轮各自独立作答，之后可见他人立场并修正自身答案，最后由投票或裁判聚合。相关工作表明该方法在算术推理与事实性问答上可提升准确率。")
P("但负面结果同样存在。有研究指出，在控制模型能力与提示设计后，辩论的增益大幅衰减；也有研究比较了多种辩论策略，发现多数策略并不优于简单的多次采样加投票。本文的观察补充了一条：即便在模型能力固定的条件下，观测到的增益也高度依赖是否做了成本对齐、答案抽取是否一致、单模型是否获得同等推理预算。第4章将给出量化证据：同一批数据在四种公平性设定下，效应从 30 个百分点降至 2.6 个百分点。")

H("2.2　思维链与树搜索",2)
P("思维链提示要求模型在给出答案前先输出推理过程，显著提升了多步推理的表现。树搜索在此基础上引入搜索：展开多个思路、对中间状态打分、保留较优路径继续展开。")
P("第6章将说明，搜索结构是否承重取决于一个参数：每步保留的路径数。当它等于 1 时，搜索退化为一串独立的 best-of-N，与树结构无关。这不是实现错误，而是配置后果；但它意味着在评估这类方法时，必须先确认配置是否让被宣称的机制真正生效。")

H("2.3　消融与敏感度分析",2)
P("本文方法的方法学源头是消融实验与敏感度分析。消融通过移除组件观察性能变化；敏感度分析通过扰动输入观察输出变化。二者与本文判据的共同点在于：都以改变量而非结构形态作为判断依据。")
P("本文的差别在于三点。其一，把判据收紧为单一条：只看终值是否改变，不看性能是否下降。其二，引入五类分栏，区分不改变的不同成因。其三，把审计对象从模型扩展到推理链条本身，因此不依赖数据集与训练。")

H("2.4　评测方法学",2)
P("可复现性检查表已成为机器学习会议投稿的常规要求，内容包括数据划分、随机种子、超参数与计算量的披露。本文在此基础上补充四项针对多智能体系统的控制项：成本对齐方式、答案抽取规则、单模型推理预算、采样次数。缺任一项，比较都不可复现。")

H("2.5　本文定位",2)
P("本文不提出新的推理方法，而提出一种判别方法：给定一个多环节系统，判定哪些环节真正决定结果。其价值不体现在更高的准确率，而体现在能够指出声称的机制与实际的机制之间的落差。")
d.add_page_break()
d.save(str(DOC))
print("part2 saved:", DOC.stat().st_size, "bytes")
