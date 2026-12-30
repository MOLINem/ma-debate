import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
from docx import Document
from docx.shared import Pt, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn
import pathlib

OUT = pathlib.Path(_R(r"docs\thesis"))
DOC = OUT/'thesis_draft.docx'

def base():
    doc = Document()
    st = doc.styles['Normal']
    st.font.name = 'Times New Roman'; st.font.size = Pt(12)
    st._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
    st.paragraph_format.line_spacing = 1.5
    st.paragraph_format.space_after = Pt(0)
    st.paragraph_format.first_line_indent = Pt(24)
    for lvl, size in ((1,16),(2,14),(3,13)):
        h = doc.styles['Heading %d' % lvl]
        h.font.name='Times New Roman'; h.font.size=Pt(size); h.font.bold=True
        h.font.color.rgb = RGBColor(0,0,0)
        h._element.rPr.rFonts.set(qn('w:eastAsia'), '黑体')
        h.paragraph_format.space_before=Pt(12); h.paragraph_format.space_after=Pt(6)
        h.paragraph_format.first_line_indent=Pt(0)
    return doc

def H(doc, text, lvl=1):
    h = doc.add_heading(text, level=lvl)
    for r in h.runs:
        r.font.name='Times New Roman'
        r._element.rPr.rFonts.set(qn('w:eastAsia'), '黑体')
    return h

def P(doc, text, indent=True, center=False, bold=False, size=None, italic=False):
    p = doc.add_paragraph()
    if not indent: p.paragraph_format.first_line_indent=Pt(0)
    if center: p.alignment=WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run(text)
    r.font.name='Times New Roman'; r._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
    if bold: r.font.bold=True
    if italic: r.font.italic=True
    if size: r.font.size=Pt(size)
    return p

def CAP(doc, text):
    p = doc.add_paragraph(); p.alignment=WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.first_line_indent=Pt(0)
    r = p.add_run(text); r.font.size=Pt(10.5); r.font.bold=True
    r.font.name='Times New Roman'; r._element.rPr.rFonts.set(qn('w:eastAsia'), '黑体')

def T(doc, header, rows, widths=None):
    t = doc.add_table(rows=1, cols=len(header)); t.style='Table Grid'
    t.alignment=WD_TABLE_ALIGNMENT.CENTER
    def put(cell, txt, bold=False):
        cell.text=''
        pp=cell.paragraphs[0]; pp.alignment=WD_ALIGN_PARAGRAPH.CENTER
        pp.paragraph_format.first_line_indent=Pt(0)
        r=pp.add_run(str(txt)); r.font.size=Pt(10.5); r.font.bold=bold
        r.font.name='Times New Roman'
        r._element.rPr.rFonts.set(qn('w:eastAsia'), '黑体' if bold else '宋体')
    for i,h in enumerate(header): put(t.rows[0].cells[i], h, True)
    for row in rows:
        cs=t.add_row().cells
        for i,v in enumerate(row): put(cs[i], v)
    if widths:
        for i,w in enumerate(widths):
            for row in t.rows: row.cells[i].width=Cm(w)
    return t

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
doc.save(DOC)
print('build1 OK', DOC.stat().st_size, 'bytes')
