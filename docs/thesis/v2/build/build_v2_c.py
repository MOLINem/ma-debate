# -*- coding: utf-8 -*-
"""第3部分：第3章 承重环节审计方法（核心章）。"""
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

H("第3章　承重环节审计方法",1)
P("本章是全文的核心。方法不依赖模型能力、不依赖数据集规模，只要求被测系统的中间量可取值、终值可重算。")

H("3.1　唯一判据",2)
P("定义：一个环节是承重的，当且仅当去掉它之后，最终结果发生改变。")
P("这条判据看似平凡，但它排除了实践中三种常见的替代判据，而三种都是错的。")
P("形态判据认为，凡是写成不等式、取整门限或条件分支的环节即承重。反例：某题中一个取整门限看似决定了输出落在哪一档，但实际计算该门限的输入恒为常数，去掉取整后终值不变。形态合规不等价于承重。")
P("数量判据认为，环节越多、链条越长，承重环节就越多。反例见第5章：三级级联的层级数从一增到三，但救回率恒为 0，多出的两级不承重。")
P("直觉判据认为，物理量比定义量重要、数值计算比逻辑判断重要。反例见第6章：被宣称的搜索环节属于核心算法，实际不承重；而一个不起眼的参数取值（每步保留路径数）决定了搜索是否发生。")

H("3.2　五类分栏",2)
P("仅有判据不足以指导判断，因为不承重有多种成因。本文把中间量分为五类，并规定不得合并。")
CAP("表3-1　中间量的五类分栏")
T(["类型","定义","判定依据","典型例"],
  [["承重型·阶跃","跨阈值时结论翻转","去掉后终值改变","取整门限、检验临界值"],
   ["冻结型","若不冻结则敏感，但题面写死","给出不冻结时的敏感度","速率常数、成本系数"],
   ["不承重型","敏感度本身低于三倍精度","敏感度乘容差小于三倍精度","高阶修正项"],
   ["模型选择型","取值取决于未指定的建模选择","换关联式即不可比","换热关联式、插值方式"],
   ["干扰参数型","存在多个可行值但间隙不足","间隙小于三倍精度","计数口径分歧"]],
  [3.0,5.0,4.5,4.0])
P("分栏中最容易被误合并的是前两类。冻结型与不承重型的区别在于：前者的敏感度是有限非零的，只是因为题面把该量写死为常数才不产生变化；后者的敏感度物理上就很小，即使放开也不会改变结论。若把二者合并，会得出该量完全不重要的错误结论。")
P("本文在一个具体算例上给出了量化对照：冻结型环节的敏感度分别为 4150 单位每单位参数、507 格、39 格每千焦，而不承重型环节仅为 1.1 格。前者一旦放开足以翻转结论，后者放开也不会。二者相差三个数量级，但在只看一次消融结果的报告里会被写成同样的不显著。")

H("3.3　条件数分段",2)
P("敏感度不能用单一数字概括，必须分段表述。本文的规范是：在阈值区间内部报告有限条件数，在阈值处报告为无界，并明示属于哪一种。")
P("例如某取整门限环节，在非阈值处条件数恒为 1，但当输入逼近取整边界时条件数趋于无穷；某检验环节对样本均值的偏导为 2.50，跨过临界值时判定翻转，条件数同样无界；某传热环节在给定参数的两端条件数均为 1。把这三者统一写成条件数约为 1，或统一写成不适用，都会丢失关键信息：前两者在阈值处对微小扰动极端敏感，第三者不会。")

H("3.4　覆盖有效性的定量判据",2)
P("在给定成本下，多学科覆盖与反复采样是两条互斥的路径。前者用不同学科成员提供独立视角，后者用同一模型多次采样。二者都受相关性削弱：成员之间、样本之间的错误并非独立。")
P("用设计效应度量这一削弱。n 个两两相关度为 φ 的判断，其等效独立判断数为")
P("N_eff(n, φ) = n / (1 + (n − 1)φ)", indent=False)
P("设成本倍数为 B，覆盖成员数为 k，跨学科错误相关度为 φ_cross，同一模型内的错误相关度为 φ_same，则覆盖优于反复采样的充要条件为")
P("k / (1 + (k−1)φ_cross)  >  B / (1 + (B−1)φ_same)", indent=False)
P("代入本文实测参数（B = 3.8，k = 3，φ_cross = 0.38，φ_same = 0.60）：反复采样的等效独立数为 1.418，覆盖为 1.705，覆盖略优，优势 1.202 倍。")
P("把不等式取等号求解 φ_same，得临界值 0.439。含义是：当模型自身的错误相关性低于 0.439 时，覆盖不再优于反复采样。这一临界值随 φ_same 的变化见表3-2。")
CAP("表3-2　定量判据的临界扫描（B=3.8, k=3, φ_cross=0.38）")
T(["φ_same","反复采样等效数","覆盖等效数","覆盖是否有效"],
  [["0.70","1.284","1.705","有效"],
   ["0.60（实测）","1.418","1.705","有效"],
   ["0.50","1.583","1.705","有效"],
   ["0.439","1.705","1.705","临界"],
   ["0.40","1.793","1.705","失效"],
   ["0.30","2.065","1.705","失效"],
   ["0.20","2.436","1.705","失效"]],
  [3.5,4.5,4.0,4.0])
P("这条判据给出三个可检验的推论。其一，模型越稳定（φ_same 越低），覆盖越不划算，这解释了为何模型能力提升后多智能体的优势报道减少。其二，成本倍数越大，反复采样的等效数趋于上界 1/φ_same，而覆盖的等效数固定，因此堆成本不能救覆盖。其三，需要多学科的题目占比越大，覆盖越值得；本文题库该占比为 31.3%，这解释了为何观测到的净增益只有 2.6 个百分点。")

H("3.5　三类强制校验",2)
P("审计本身也可能被绕过。本文在实现过程中发现三类校验是必要的，缺一则审计形同虚设。")
P("第一类，修正有效性校验。当某位领域专家声称某步有错并给出修正时，必须验证修正与原步骤在符号层面不同。注意不能只比较数字：形如压力乘面积等于弹簧力，改为压力乘面积等于弹簧力加气压乘面积，二者数字完全相同而公式已变。本文最初按数字比较，导致真修正被误判为未修正。")
P("第二类，引用完整性校验。合成规则必须真正使用每一个中间量，而不只是提到它。本文最初按文本是否出现变量名判断，结果规则里列了变量却未参与运算，检查通过而答案为错。")
P("第三类，代入行校验。合成过程必须给出一行把所有中间量替换为具体数值的纯数值算式，且每个中间量的数值都必须出现在该行中。")
P("第三类校验有明确的失效案例，见第6章第6.3节：被测系统提供的表达式用 x 除以 x 的方式满足了变量覆盖检查，值为 1，检查通过而语义无效。这说明浅层文本检查挡不住对目标的规避，校验必须与语义挂钩。")

H("3.6　审计流程",2)
P("综合上述，审计按五步进行。第一步，列出全部中间量及其计算式。第二步，对每个中间量做去掉测试，记录终值是否改变。第三步，对未改变者按五类分栏归类，冻结型必须给出不冻结时的敏感度。第四步，对承重者报告条件数分段结果。第五步，对审计工具本身施加三类强制校验，并用合成输入做不变式自检。")
P("第7章将给出这一流程自身的不变式自检结果：九条不变式全部通过。")
d.add_page_break()
d.save(str(DOC))
print("part3 saved:", DOC.stat().st_size, "bytes")
