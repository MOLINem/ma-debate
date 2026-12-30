# -*- coding: utf-8 -*-
"""重建论文：方法为主，两个应用案例验证。第 1 部分：封面 → 第3章。"""
from docx import Document
from docx.shared import Pt, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn
import pathlib

OUT = pathlib.Path(r"G:\ma-debate\docs\thesis\v2")
OUT.mkdir(parents=True, exist_ok=True)
DOC = OUT / "thesis_v2.docx"

def base():
    d = Document()
    st = d.styles["Normal"]
    st.font.name = "Times New Roman"; st.font.size = Pt(12)
    st._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
    st.paragraph_format.line_spacing = 1.5
    st.paragraph_format.space_after = Pt(0)
    st.paragraph_format.first_line_indent = Pt(0)
    for lvl, size in ((1,16),(2,14),(3,13)):
        h = d.styles[f"Heading {lvl}"]
        h.font.name="Times New Roman"; h.font.size=Pt(size); h.font.bold=True
        h.font.color.rgb = RGBColor(0,0,0)
        h._element.rPr.rFonts.set(qn("w:eastAsia"), "黑体")
        h.paragraph_format.space_before=Pt(12); h.paragraph_format.space_after=Pt(6)
        h.paragraph_format.first_line_indent=Pt(0)
        h.paragraph_format.left_indent=Pt(0)
    return d

def H(d, t, lvl=1):
    h = d.add_heading(t, level=lvl)
    for r in h.runs:
        r.font.name="Times New Roman"; r._element.rPr.rFonts.set(qn("w:eastAsia"), "黑体")

def P(d, t, indent=True, center=False, bold=False, size=None, italic=False):
    p = d.add_paragraph()
    p.paragraph_format.first_line_indent = Pt(24) if (indent and not center) else Pt(0)
    p.paragraph_format.left_indent = Pt(0)
    if center: p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run(t)
    r.font.name="Times New Roman"; r._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
    if bold: r.font.bold=True
    if italic: r.font.italic=True
    if size: r.font.size=Pt(size)

def CAP(d, t):
    p = d.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.first_line_indent = Pt(0)
    r = p.add_run(t); r.font.size=Pt(10.5); r.font.bold=True
    r.font.name="Times New Roman"; r._element.rPr.rFonts.set(qn("w:eastAsia"), "黑体")

def T(d, header, rows, widths=None):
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

d = base()

# ---------- 封面 ----------
for _ in range(6): P(d,"",indent=False)
P(d,"本科毕业论文（设计）",center=True,bold=True,size=22)
for _ in range(3): P(d,"",indent=False)
P(d,"多环节推理的承重环节审计方法\n及其在多智能体系统上的应用",center=True,bold=True,size=18)
for _ in range(2): P(d,"",indent=False)
P(d,"A Load-Bearing Step Audit Method for Multi-Step Reasoning,\nwith Applications to Multi-Agent Systems",center=True,italic=True,size=11)
for _ in range(6): P(d,"",indent=False)
for line in ("学    院：____________________","专    业：____________________",
             "姓    名：____________________","学    号：____________________",
             "指导教师：____________________","完成日期：____________________"):
    P(d,line,center=True,size=14)
d.add_page_break()

# ---------- 摘要 ----------
H(d,"摘　要",1)
P(d,"多环节推理系统（多智能体辩论、树搜索、级联分类器）在报告中通常给出三个东西：一个架构描述、一个端到端准确率、以及若干条“机制有效”的声明。但架构描述里写了什么，与运行时真正决定输出的环节是两件事。本文把这一区分形式化，并提出一套不依赖模型能力、只看结构的审计方法。")
P(d,"方法只有一个判据：一个环节是承重的，当且仅当去掉它之后终值发生改变。围绕这条判据给出三样配套：五类分栏，把“不改变结论”细分为冻结型、不承重型、模型选择型与干扰参数型，并论证前三类不可合并；条件数分段，区分带内有限与阈值处无界；以及三类强制校验，用于保证审计本身不被绕过。进一步给出一个定量判据，用设计效应比较两种策略的有效信息量，得到覆盖策略有效的临界条件。")
P(d,"方法在两个系统上做了应用。第一个是本文自己实现的多智能体推理系统，共五个版本。对该系统做十五项需求规格的逐条代码审计，发现其中八项从未进入执行路径——包括“辩论轮数恒为 1”，即在修复之前，所有关于辩论的结论都建立在机制未执行的前提上。修复后的等成本配对实验（n=230）给出 +2.6 个百分点的差值，分层后均不显著。第二个应用是第三方的树搜索实现。在不运行其代码的前提下，仅凭源码与脚本参数即判定：在官方文本脚本的默认参数下，节点数序列为 [1,1,1]，树从未分叉，被宣称的搜索环节不承重。该结论用 mock 复刻了其循环结构，可离线复现。")
P(d,"本文的结论是双重的。就多智能体系统而言，等成本口径下多学科覆盖无可测收益，且该结论受统计功效限制，应视为探索性证据。就方法而言，它在第三方代码上产出了可复核的结构性发现，因此其适用性不依赖本文的实验规模。")
P(d,"关键词：承重环节；多环节推理；多智能体辩论；评测口径；可复现性",indent=False,bold=True)
d.add_page_break()

H(d,"Abstract",1)
P(d,"Multi-step reasoning systems — multi-agent debate, tree search, cascaded classifiers — usually report three things: an architecture, an end-to-end accuracy, and several claims that particular mechanisms matter. What the architecture describes and what actually determines the output at run time are two different things. This thesis formalises that distinction and proposes an audit method that depends only on structure, not on model capability.")
P(d,"The method rests on a single criterion: a step is load-bearing if and only if removing it changes the final value. Three supporting devices are given: a five-way classification that separates frozen, non-load-bearing, model-choice and nuisance parameters, with an argument that the first three must not be merged; a piecewise treatment of condition numbers that distinguishes bounded-inside from unbounded-at-threshold; and three mandatory validations that keep the audit itself from being bypassed. A quantitative criterion follows, comparing the effective information of two strategies via design effect and yielding the critical condition under which coverage pays off.")
P(d,"The method is applied twice. First to our own multi-agent system, implemented in five versions. A line-by-line audit of fifteen specification items against the code shows that eight never entered the execution path — including the debate round count, which was constant at one, so that every prior conclusion about debate rested on a mechanism that never ran. After repair, an equal-cost paired experiment on n=230 gives +2.6 points, insignificant after stratification. Second, to a third-party tree-search implementation. Without running its code, source and script parameters suffice to show that under the official text-generation configuration the node count sequence is [1,1,1]: the tree never branches, so the claimed search stage is not load-bearing. The claim is reproduced offline by a mock re-implementation of its loop.")
P(d,"The conclusion is twofold. For multi-agent systems, multi-discipline coverage yields no measurable gain at equal cost, subject to statistical power and therefore exploratory. For the method, it produced a verifiable structural finding on code we did not write, so its applicability does not depend on our sample size.")
P(d,"Keywords: load-bearing step; multi-step reasoning; multi-agent debate; evaluation protocol; reproducibility",indent=False,bold=True)
d.add_page_break()
d.save(str(DOC))
print("part1 saved:", DOC.stat().st_size, "bytes")
