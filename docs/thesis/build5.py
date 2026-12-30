import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
"""追加第6-7章、参考文献、致谢"""
from docx import Document
from docx.shared import Pt, Cm
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn
import pathlib
DOC = pathlib.Path(_R(r"docs\thesis\thesis_draft.docx"))
doc = Document(str(DOC))

def H(t,lvl=1):
    h=doc.add_heading(t,level=lvl)
    for r in h.runs:
        r.font.name='Times New Roman'; r._element.rPr.rFonts.set(qn('w:eastAsia'),'黑体')
def P(t,indent=True,bold=False,center=False):
    p=doc.add_paragraph()
    if not indent: p.paragraph_format.first_line_indent=Pt(0)
    if center: p.alignment=WD_ALIGN_PARAGRAPH.CENTER
    r=p.add_run(t); r.font.name='Times New Roman'
    r._element.rPr.rFonts.set(qn('w:eastAsia'),'宋体')
    if bold: r.font.bold=True
def CAP(t):
    p=doc.add_paragraph(); p.alignment=WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.first_line_indent=Pt(0)
    r=p.add_run(t); r.font.size=Pt(10.5); r.font.bold=True
    r.font.name='Times New Roman'; r._element.rPr.rFonts.set(qn('w:eastAsia'),'黑体')
def T(header,rows,widths=None):
    t=doc.add_table(rows=1,cols=len(header)); t.style='Table Grid'
    t.alignment=WD_TABLE_ALIGNMENT.CENTER
    def put(c,txt,b=False):
        c.text=''; pp=c.paragraphs[0]; pp.alignment=WD_ALIGN_PARAGRAPH.CENTER
        pp.paragraph_format.first_line_indent=Pt(0)
        r=pp.add_run(str(txt)); r.font.size=Pt(10.5); r.font.bold=b
        r.font.name='Times New Roman'
        r._element.rPr.rFonts.set(qn('w:eastAsia'),'黑体' if b else '宋体')
    for i,h in enumerate(header): put(t.rows[0].cells[i],h,True)
    for row in rows:
        cs=t.add_row().cells
        for i,v in enumerate(row): put(cs[i],v)
    if widths:
        for i,w in enumerate(widths):
            for row in t.rows: row.cells[i].width=Cm(w)
    return t

H('第6章　承重环节审计方法',1)
P('本章的内容不依赖于前几章的实验结果，即使多智能体系统的结论被完全推翻，本章的方法仍然成立。其对象是：给定一道多环节推理题或一份多环节推理输出，判断哪些环节真正决定最终结论。')

H('6.1　唯一判据',2)
P('本文确立的判据只有一条：一个环节是承重的，当且仅当去掉它之后最终数值发生改变。')
P('这条判据之所以重要，是因为实践中普遍采用另外三种替代判据，而它们都是错的。第一种是形态判据，即认为凡是写成不等式或取整门限的环节即承重；第二种是数量判据，即认为环节越多、链条越长则承重越多；第三种是直觉判据，即认为物理量必然比定义量重要。三种替代判据都会把非承重环节误计为承重。')
P('本文在整理一份含十一个环节的题目时，用该判据得到的结果与用形态判据得到的结果完全相反：按形态判据有四个环节承重，按本文判据只有两个，其中一个是另一判据完全忽略的取整链内部门限。')

H('6.2　五类分栏',2)
P('仅有判据还不够，需要区分“不承重”的不同原因。本文把中间量分为五类，且规定不得合并。')
CAP('表6-1　中间量的五类分栏')
T(['类型','定义','判定依据','典型例'],
  [['承重型·阶跃','跨阈值时结论翻转','去掉后终值改变','取整门限'],
   ['冻结型','若不冻结则敏感，但题面已写死','给出不冻结时的敏感度','速率常数、成本系数'],
   ['不承重型','物理敏感度本身低于三倍精度','敏感度乘容差小于三倍精度','次要修正项'],
   ['模型选择型','取值取决于未指定的建模选择','换关联式即不可比','换热关联式'],
   ['干扰参数型','存在多个可行值但间隙不足','间隙小于三倍精度','计数口径分歧']],
  [3.5,5.5,5.0,4.0])
P('分栏中最容易被合并的是前两类。冻结型与不承重型的区别在于：前者的敏感度是有限非零的，只是因为题面把该量写死为常数才不产生变化；后者的敏感度物理上就很小，即使放开也不会改变结论。二者若合并，会得出“该量完全不重要”的错误结论。')
P('本文在一份具体题目上给出了量化对照：冻结型环节的敏感度分别为 4150 单位每单位参数、507 格、39 格每千焦，而不承重型环节仅为 1.1 格。前者放开后足以翻转结论，后者放开也不会。')

H('6.3　条件数分段',2)
P('敏感度不能用单一数字概括，必须分段表述。本文的规范是：在阈值区间内部报告有限条件数，在阈值处报告为无界，并明示属于哪一种。')
P('例如某取整门限环节，在非阈值处条件数恒为 1，但当输入逼近取整边界时条件数趋于无穷；某检验环节对样本均值的偏导为 2.50，跨过临界值时判定翻转，条件数同样无界；某传热环节在给定参数的两端条件数均为 1。把这三者统一写成“条件数约为 1”或“不适用”，都会丢失关键信息。')

H('6.4　三类强制校验',2)
P('在实现审计时，本文发现三类校验是必要的，缺一则审计形同虚设。')
P('第一类是修正有效性校验：当某位领域专家声称某步有错并给出修正时，必须验证修正与原步骤在符号层面不同。注意不能只比较数字——形如“压力乘面积等于弹簧力”改为“压力乘面积等于弹簧力加大气压乘面积”，二者数字完全相同而公式已变。本文最初按数字比较，导致真修正被误判为未修正。')
P('第二类是引用完整性校验：合成规则必须真正使用每一个中间量，而不只是提到它。本文最初按文本是否出现变量名判断，结果规则里列了变量却未参与运算，检查通过而答案为错。')
P('第三类是代入行校验：合成过程必须给出一行把所有中间量替换为具体数值的纯数值算式，且每个中间量的数值都必须出现在该行中。')

H('6.5　架构不变式自检',2)
P('为使上述校验不依赖模型输出质量，本文用合成输入构造了一组不变式测试，完全不调用模型。')
CAP('表6-2　架构不变式自检结果')
T(['编号','不变式','结果'],
  [['①','步骤解析与学科标注完整','通过'],
   ['②','分域分组与组内步号正确','通过'],
   ['③','分域隔离：专家只见本域步骤','通过'],
   ['④','修正解析正确','通过'],
   ['⑤','修正有效性：无效修正被拒','通过'],
   ['⑤b','修正有效性：有效修正通过','通过'],
   ['⑤c','仅改措辞被判无效','通过'],
   ['⑥','越界步号被识别','通过'],
   ['⑦','无修正时不进入合并','通过']],
  [2.0,9.0,3.0])
P('九项不变式全部通过。该自检的价值在于：当模型输出质量波动时，可以区分“架构失效”与“模型失误”。本文在后续实验中正是依靠它判定若干次失败属于模型侧而非架构侧。')

H('6.6　题型与结构的映射',2)
P('综合全部实验，本文得到如下映射。这是本文在工程上最直接的产出。')
CAP('表6-3　题型与推荐结构')
T(['题型特征','推荐结构','证据'],
  [['N 个独立判据，各自比阈值后汇总','分解、分工、代码合成','四判据题 3/3 稳定正确'],
   ['一条长算术链','规则直编加代码执行','直编 3/3 正确；分解版失败'],
   ['串行派生，每步依赖上一步','草稿、分域校验、合并','抓出遗漏项，偏差由 35.4 修正至 5.1'],
   ['全员解整题再投票','不推荐','同题输出错误']],
  [6.0,5.0,6.0])
P('映射的核心差别在于产出者与检查者的分工。多条独立判据宜由各学科分别产出并由代码汇总；长算术链宜由单一模型输出规则、由代码执行算术；串行派生链宜先出一份连贯草稿，再由各领域专家只检查落在自己领域内的片段。最后一种结构在本文的实验中确实捕获了草稿遗漏的物理项，使偏差从 35.4 修正到 5.1。')
doc.add_page_break()

H('第7章　结论与边界条件',1)
H('7.1　主要结论',2)
P('结论一：在等成本口径下，多学科覆盖没有可测收益。n=230 的配对实验给出 +2.6 个百分点的差值，95% 置信区间跨越零；分层后两层均不显著。该结论与既有的若干负面结果一致，但本文额外给出三项机制层面的解释。')
P('结论二：覆盖机制在本文题库上没有工作对象。每题所需学科数中位数为 1，74% 为单学科，候选池 K=10 时召回已达 1.000。因此“扩大候选池”与“加入干扰项”这两类设计在本文数据上无法产生收益。')
P('结论三：受限级联的救回率严格为 0，人格标签不改变单模型答案。这两条共同说明：多学科投票在行为层面等价于单模型，其形式上的多样性不转化为独立的错误。')
P('结论四：任务结构决定架构选择。多条独立判据、长算术链、串行派生链分别对应三种不同结构，混用会造成显著退化。')

H('7.2　边界条件',2)
P('本文结论的适用范围需要明确限定。')
P('其一，题库限制。本文使用的 C-Eval 与 MATH-500 以单学科题目为主，跨门类仅占 31.3%。在跨学科题目占比更高的题库上，覆盖机制的收益可能显著不同。本文在另一份含 1055 条多跳知识图谱问答的数据上做了补充观察：问题表层文本中不含任何路径关系词的比例为 75.5%，而语义嵌入加分类头在 top-3 上的命中率为 88.0%。这说明“表层无信息”是词法层面的现象，在语义层面并不成立，因此不能据此推断覆盖机制必然有效。')
P('其二，成本限制。本文的等成本口径以加权 token 计算，未计入延迟、并发与工程复杂度。若以墙钟时间或运维成本度量，多智能体系统的劣势会更大。')
P('其三，模型限制。本文使用单一后端模型与一个本地小模型，未包含更大规模或不同厂商的模型。若模型本身的学科覆盖更完整，覆盖机制的收益空间会进一步缩小。')

H('7.3　局限',2)
P('最主要的局限是统计功效。功效分析表明，在 9.5% 的不一致率下，要以 80% 功效检出 2 个百分点的差异需要约 611 道配对样本；本文实际完成 230 道。因此本文的所有差异均应视为探索性证据。特别是跨领域层的 68 道题仅产生 2 个不一致对，完全不足以支撑任何统计判断。')
P('第二项局限是学科粒度。本文的学科池为 85 个一级学科，而实际推理所需的细分学科远多于此。例如“热力学”在本文的学科池中并不存在，属于目录缺口而非排序缺口。此类缺口无法通过扩大候选池或加入干扰项来弥补。')
P('第三项局限是分解的稳定性。主控模型的分解结果依赖单次调用，同一题目两次分解可能不同。本文通过冻结分解结果缓解该问题，但这也意味着结论部分依赖于某一次特定分解。')
P('第四项局限是模型侧的失败难以与架构侧彻底分离。本文已通过九项不变式自检建立区分手段，但仍有若干次失败无法明确归因。')

H('7.4　未来工作',2)
P('第一，扩大配对样本至 611 道以上，以在 80% 功效下检验 2 个百分点量级的效应。若能进一步把跨领域层扩至 300 道，则可对分层假设给出确定判断。')
P('第二，把学科粒度扩展至细分学科层。本文已确认公开数据集中存在含 285 个细分学科、共 26529 道题的资源，可作为该方向的数据基础。')
P('第三，把承重环节审计方法应用于单模型输出的自动审计。本文的方法只要求中间量可取值、终值可重算，并不依赖多智能体结构，因此在单模型场景下同样适用。')
doc.add_page_break()

H('参考文献',1)
refs = [
 '[1] Du Y, Li S, Torralba A, et al. Improving Factuality and Reasoning in Language Models through Multiagent Debate. ICML, 2024.',
 '[2] Liang T, He Z, Jiao W, et al. Encouraging Divergent Thinking in Large Language Models through Multi-Agent Debate. EMNLP, 2024.',
 '[3] Wang X, Wang J, Wang Y, et al. Rethinking the Bounds of LLM Reasoning: Are Multi-Agent Discussions the Key? ACL, 2024.',
 '[4] Smit A P, Grinsztajn N, Duckworth P, et al. Should we be going MAD? A Look at Multi-Agent Debate Strategies for LLMs. ICML, 2024.',
 '[5] Chen J, Lin H, Han X, et al. Benchmarking Large Language Models in Retrieval-Augmented Generation. AAAI, 2024.',
 '[6] Huang Y, Bai Y, Zhu Z, et al. C-Eval: A Multi-Level Multi-Discipline Chinese Evaluation Suite for Foundation Models. NeurIPS, 2023.',
 '[7] Hendrycks D, Burns C, Kadavath S, et al. Measuring Mathematical Problem Solving with the MATH Dataset. NeurIPS, 2021.',
 '[8] Shazeer N, Mirhoseini A, Maziarz K, et al. Outrageously Large Neural Networks: The Sparsely-Gated Mixture-of-Experts Layer. ICLR, 2017.',
 '[9] Wald A. Sequential Tests of Statistical Hypotheses. Annals of Mathematical Statistics, 1945, 16(2): 117-186.',
 '[10] Landis J R, Koch G G. The Measurement of Observer Agreement for Categorical Data. Biometrics, 1977, 33(1): 159-174.',
 '[11] Kish L. Survey Sampling. Wiley, 1965.',
 '[12] 周志华. 机器学习. 清华大学出版社, 2016.',
]
for r in refs:
    p = doc.add_paragraph()
    p.paragraph_format.first_line_indent=Pt(0)
    p.paragraph_format.left_indent=Pt(24)
    p.paragraph_format.first_line_indent=Pt(-24)
    run = p.add_run(r); run.font.size=Pt(10.5)
    run.font.name='Times New Roman'; run._element.rPr.rFonts.set(qn('w:eastAsia'),'宋体')
doc.add_page_break()

H('致　谢',1)
P('本文的完成过程与通常的毕业设计有所不同：绝大部分时间并非用于构造系统，而是用于发现并推翻自己先前的结论。在这一过程中，指导教师与同学就评测口径、统计检验与实验设计提出了大量质疑，这些质疑是本文能够收敛的关键。')
P('同时感谢开源社区提供的评测数据集与模型接口，使本文能够在有限算力下完成数百次的对照实验。')
P('最后需要说明的是，本文的结论以否定为主，但这并不表示相关工作没有价值。恰恰相反，正是由于系统被完整地实现并逐条审计，才有可能确认哪些机制真正起作用、哪些只是形式上的存在。')
doc.save(str(DOC))
print('build5 OK', DOC.stat().st_size, 'bytes')
