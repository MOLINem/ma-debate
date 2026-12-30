import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
"""追加第3-4章"""
from docx import Document
from docx.shared import Pt, Cm
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn
import pathlib

DOC = pathlib.Path(_R(r"docs\thesis\thesis_draft.docx"))
doc = Document(str(DOC))

def H(text, lvl=1):
    h = doc.add_heading(text, level=lvl)
    for r in h.runs:
        r.font.name='Times New Roman'
        r._element.rPr.rFonts.set(qn('w:eastAsia'), '黑体')

def P(text, indent=True, center=False, bold=False):
    p = doc.add_paragraph()
    if not indent: p.paragraph_format.first_line_indent=Pt(0)
    if center: p.alignment=WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run(text)
    r.font.name='Times New Roman'; r._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
    if bold: r.font.bold=True

def CAP(text):
    p = doc.add_paragraph(); p.alignment=WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.first_line_indent=Pt(0)
    r = p.add_run(text); r.font.size=Pt(10.5); r.font.bold=True
    r.font.name='Times New Roman'; r._element.rPr.rFonts.set(qn('w:eastAsia'), '黑体')

def T(header, rows, widths=None):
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

# ==================== 第3章 ====================
H('第3章　系统设计',1)
H('3.1　总体架构',2)
P('系统由四层构成：路由层、讨论层、终止层、输出层。路由层依据问题文本选出参与讨论的学科成员；讨论层令各成员独立生成立场后进入互评；终止层依据序贯检验决定是否停止；输出层做归总与合规判断。')
P('系统共实现五个版本，本文的对照实验分别使用其中的不同版本。各版本的差异集中在组织方式而非模型：v7 为全员解整题后投票；v8 为主控固定分解后分工合成；v9 由主控模型自主分解并做依赖闭合；v10 为先出草稿再分域校验后合并；v9d 为纯算术题的直编路径。五个版本使用同一后端模型（DeepSeek-flash）与同一学科池。')
CAP('表3-1  五个版本的組織方式对照')
T(['版本','产出者','检查者','聚合方式','适用题型'],
  [['v7','每个智能体','投票','多数投票','（已验证不适用）'],
   ['v8','各学科分工','无','确定性合成','多判据汇总'],
   ['v9','各学科分工','依赖闭合','代码执行','多判据汇总'],
   ['v10','一份草稿','分域专家','合并修正','串行派生链'],
   ['v9d','规则直编','无','代码执行','纯算术链']],
  [2.0,3.0,3.0,3.5,4.0])

H('3.2　三层学科路由',2)
P('路由分为三层：门类级（13 类）、一级学科级（85 个学科槽位）、原始学科级。第一层用门类分类器确定领域归属，第二层在域内做细粒度判别，第三层映射回分类法词表。每一层都记录实际走过的层级，以便事后区分路由失误与讨论失误。')
P('学科池中的每个学科对应一个智能体槽位，槽位内以嵌入相似度选择具体成员。候选池上限记为 K，实际参与者数记为 M。')
H('3.3　动态成员数 M',2)
P('M 的取法经历了一次重要修正。最初以与多数派一致的成员数作为有效成员数，结果 M 从 3 单调漂移到 14，因为成员越多越容易产生多数派。改为逆辛普森指数（1 除以各立场占比的平方和）后，M 稳定在 2 至 3 之间。该修正使单题成本从 18963 token 降至 4128 token，准确率由 85.7% 升至 90.5%。')
P('需要强调的是，这一修正带来的收益是成本而非精度：准确率的变化来自 M 变小从而减少了错误成员的干扰，而不是机制本身变强。')
H('3.4　概念覆盖缺口检测',2)
P('缺口检测的原始设想是令每个智能体声明未覆盖的相邻概念，由主控判断这些概念是否被他人闭合。实现时改为两类信号并行：一是语义扩散（题库近邻加学科提名），二是训练一个多标签分类头直接预测题目需要哪些门类。')
P('分类头在 600 条人工标注（其中 188 条为跨门类）上做五折交叉验证，hit@1 = 0.832，hit@3 = 0.947，hit@5 = 0.982。按二值化覆盖率计算，top-3 全覆盖率为 0.853。')
H('3.5　SPRT 终止',2)
P('终止判据采用序贯概率比检验。以成员一致率作为观测量，用 Beta 似然从真实配对数据拟合，得到边界 A 与 B。检验的设计效应按 DEFF 等于 1 加（k 减 1）乘 ICC 计算，再取平方根作为信息量放大因子，用以修正边界。')
H('3.6　需求规格审计',2)
P('本文对系统做了十五项需求规格的逐条代码核对，即对每一条设计文档中的要求，检查代码中是否存在对应的执行路径。这一审计发现了此前所有实验都未能发现的问题：十五项规格中有八项从未进入执行路径。')
CAP('表3-2　十五项规格的审计结果')
T(['规格项','设计要求','代码状态'],
  [['R（轮数）','至少两轮辩论','恒为 1，辩论从未发生'],
   ['干扰项','从候选池中取两个','阈值条件下恒为空'],
   ['缺口拉入','缺口触发后定向拉人','触发 38 次但未生效'],
   ['上下文配额','每成员最低配额','未实现'],
   ['依赖闭合','检测前提是否被闭合','只有 schema 字段，无判定'],
   ['输出合规','归总后做合规判断','格式校验有，语义无'],
   ['其余 9 项','见附录','均已实现']],
  [3.0,5.5,7.0])
P('审计的意义在于：在修复之前，本文所有关于辩论与覆盖的结论都建立在“机制已被执行”的错误前提上。修复后的对照实验表明，即使把八项全部修好，核心结论不变；但若不修，这些结论本身是不可信的。')
doc.add_page_break()

# ==================== 第4章 ====================
H('第4章　评测口径',1)
H('4.1　等成本口径',2)
P('比较两个系统的推理能力时，若一方使用了更多计算量，则比较无效。本文采用加权 token 作为成本度量：输入 token 数加二倍输出 token 数。系数二的理由是输出 token 的自回归生成成本高于输入 token 的并行编码成本。')
P('关键在于，等成本必须在两侧同时施加。本文最初的做法是把多智能体系统的平均成本反推为单模型的采样次数 N，得到 N 等于 3。这一做法存在严重缺陷：它假设单模型每次调用消耗 600 token，而实测为 1078 至 4744 token，误差达数倍。用真实 token 数重算，公平的 N 应为 11 而非 3。')
H('4.2　相关性聚类与设计效应',2)
P('多智能体系统的成员之间并非独立，其错误存在正相关。本文以同源（同一厂商同一模型族）作为聚类单位，用组内相关系数 ICC(2,1) 度量相关性，得 0.336。按设计效应公式，k 个相关成员的有效信息量相当于 k 的平方根乘以单成员信息量。')
P('该估计的置信区间较宽，故本文在报告中同时给出“相关性可信”与“相关性不可信”两种情形下的结论，以免结论依赖单一估计。')
H('4.3　答错三值判定',2)
P('把答案判定为“正确”或“错误”会掩盖第三种情况：无法解析或无法判定。本文采用三值判定：真、假、不可判。不可判不等价于假，二者在统计中分开计数。这一区分在本研究中是必要的：早期版本的判定器在真实模型输出上的解析失败率高达 87.5%，若把失败计入错误，会得出完全相反的结论。')
H('4.4　口径修正史',2)
P('本文在评测口径上做过四次重要修正，每一次都改变了结论的量级甚至方向。列出这些修正，是因为它们本身构成了本研究最有价值的方法学发现。')
CAP('表4-1　口径修正对结论的影响')
T(['修正','修正前','修正后','对结论的影响'],
  [['等成本 N 的取法','N=3，单模型 1078 tok','N=11，单模型 4744 tok','效应由 0 变为 +4.8pt，方向翻转'],
   ['答案抽取口径','两臂不同抽取规则','统一抽取','两臂差距由 30pt 降至 20pt'],
   ['单模型推理预算','限 12 token','与草稿同预算','差距由 20pt 降至 10pt'],
   ['缓存计费','未计入','计入','成本差 3.9 倍']],
  [3.5,4.0,4.0,6.0])
P('其中第三项修正的启示最为直接：若单模型只被允许输出一个字母，而多智能体系统被允许输出完整推理，则任何比较都会呈现巨大差距。本文最初的三次尝试分别得到 30、20、10 个百分点的差距，全部由这一类不公平造成。')
P('因此本文建议：任何多智能体与单模型的比较，必须同时报告四项控制——成本对齐方式、答案抽取规则、单模型推理预算、采样次数，缺一项则结论不可复现。')
doc.add_page_break()
doc.save(str(DOC))
print('build3 OK', DOC.stat().st_size, 'bytes')
