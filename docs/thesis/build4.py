import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
"""追加第5章"""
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
def P(t,indent=True,center=False,bold=False):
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

H('第5章　实验',1)
H('5.1　实验设置',2)
P('后端模型为 DeepSeek-flash，本地对照模型为 Qwen3-4B。题库由 C-Eval 与 MATH-500 构成，共 2947 道，其中 600 道经人工标注得到“作答所需门类”标签，188 道为跨门类（表面学科与实际所需不一致）。所有实验固定随机种子，温度设为 0，但经检验温度 0 不等于可复现，故同一配置重复运行以估计噪声量级。')
P('噪声量级是一个关键事实：同一配置在同一批 21 道题上重复运行，两次准确率分别为 90.5% 与 85.7%，差 4.8 个百分点。这意味着在 n=21 的规模下，任何 5 个百分点以内的差异都是噪声。')

H('5.2　主实验：等成本配对比较',2)
P('主实验在 230 道标注题上做配对比较。单模型臂为一次完整推理，多智能体臂为 v10 的草稿加校验加合并流程。两臂使用相同的答案抽取规则与相同的单题推理预算。')
CAP('表5-1　等成本配对比较（n=230）')
T(['分层','样本数','单模型','多智能体','差值','不一致对','符号检验 p'],
  [['同邻域','162','0.7407','0.7654','+2.5pt','12','0.194'],
   ['跨领域','68','0.9412','0.9706','+2.9pt','2','0.250'],
   ['合计','230','0.8000','0.8261','+2.6pt','14','—']],
  [2.5,2.0,2.5,2.8,2.2,2.2,2.8])
P('结论是：两层的差值方向不一，量级相近，且符号检验均不显著。跨领域层的效应方向符合“多学科覆盖在跨领域题上更有效”的预设，但该层仅有 2 个不一致对，无法支撑任何统计判断。')
P('作为对照，同一批数据在三种不同公平性设定下的结果如下表。可以看到，每修正一处不公平，差距就缩小一半以上。')
CAP('表5-2　公平性修正对效应量的影响')
T(['设定','单模型','多智能体','差距'],
  [['单模型限 12 token，抽取规则不一致','0.550','0.850','30.0pt'],
   ['统一抽取规则','0.650','0.850','20.0pt'],
   ['单模型给予同等推理预算','0.750','0.850','10.0pt'],
   ['正式口径（n=230）','0.800','0.826','+2.6pt']],
  [7.0,3.0,3.0,3.0])

H('5.3　消融实验',2)
P('消融在 24 道题的全机制版本上进行，重复运行以区分信号与噪声。')
CAP('表5-3　消融实验')
T(['配置','准确率','单题成本（token）','说明'],
  [['全机制 v7','90.5%','4128','基线'],
   ['去除人格标签','90.5%','—','第一轮完全相同，0 个不一致对'],
   ['改写输出层裁决','85.7%','—','在噪声范围内'],
   ['接入训练缺口头','85.7%','5654','触发率 18/24 升至 22/24，成本增 37%'],
   ['修正前（M 失控）','85.7%','18963','M 从 3 漂移到 14']],
  [4.0,2.5,4.0,7.0])
P('两条结论值得强调。第一，去除人格标签后第一轮答案完全不变，说明人格在单轮内不改变模型输出。第二，把缺口检测的触发率从 18/24 提升到 22/24，成本上升 37%，准确率没有任何变化，说明精度不是该机制的瓶颈。')

H('5.4　级联误差分解',2)
P('为检验“多级级联可以逐级提升”的直觉，本文构造三级分类级联（门类、一级学科、原始学科），并按域限制取最大值，以避免把跨域类别误判为域内最优。')
CAP('表5-4　三级级联的准确率与救回率')
T(['级别','Oracle','级联实测','救回率'],
  [['第一级（门类）','—','0.826','—'],
   ['第二级（一级学科）','0.899','0.754','0.000'],
   ['第三级（原始学科）','0.603','0.392','0.000']],
  [4.0,3.0,3.5,3.0])
P('救回率严格为 0，即上一级判错时下一级从未纠正。若假设各级独立，级联准确率应为各级准确率之乘积，得 0.433；实测为 0.392，低于乘性预测，说明各级误差正相关。这一结果直接否定了“增加层级可以提升整体准确率”的设计直觉。')

H('5.5　SPRT 终止的校准检验',2)
P('以真实配对数据拟合 Beta 似然后检验其校准有效性。')
CAP('表5-5　SPRT 的假接受率与功效')
T(['配置','假接受率','检验功效'],
  [['未校准','7.88%','—'],
   ['边界膨胀修正','20.60%','—'],
   ['重新校准','0.32%','16.3（原 98.6）']],
  [5.0,4.0,5.0])
P('结论是：拟合优度良好并不等于校准有效。在真实分布上假接受率放大到原假设的四点一倍；强行校准虽能压低假接受率，但代价是功效跌至 16.3，此时检验几乎无法检出真实差异。')

H('5.6　学科需求分布与候选池',2)
P('在 600 道标注题上统计每题实际所需的学科数。')
CAP('表5-6　学科需求分布与候选池召回')
T(['指标','数值'],
  [['每题所需学科数中位数','1'],
   ['单学科占比','73.8%'],
   ['双学科占比','26.0%'],
   ['三学科占比','0.2%'],
   ['表面之外额外需要学科的占比','31.3%'],
   ['候选池 K=3 / 5 / 8 / 10 的召回','0.952 / 0.981 / 0.996 / 1.000']],
  [8.0,6.0])
P('两条事实：其一，绝大多数题目只需一个学科，覆盖机制在 74% 的题目上没有工作对象；其二，K=10 时所需学科的召回已达 1.000，即候选池从未漏掉任何需要的学科。这意味着“从候选池中再取干扰项以补救漏选”的机制在本文的题库上无法被触发。')
P('进一步的敏感性实验显示，动态成员数 M 的最优点为 1：M 增大时准确率不升反降，因为引入的额外成员主要贡献干扰而非信息。')

H('5.7　学科门控的诊断与训练',2)
P('门控分两级。第一级按门类判定，第二级在域内判定具体学科。本文发现既有门控存在严重的跨域退化：在同一来源上 top-3 召回为 0.929，而在跨来源测试上仅为 0.353，低于零样本投影的 0.505。')
CAP('表5-7　第一级门控在不同测试条件下的表现')
T(['测试条件','既有门控 top-1 / top-3','零样本 top-1 / top-3'],
  [['同源（C-Eval）','0.711 / 0.929','0.397 / 0.615'],
   ['C-Eval 到其他','0.468 / 0.704','0.524 / 0.736'],
   ['其他到 C-Eval','0.089 / 0.353','0.298 / 0.505']],
  [4.5,4.5,4.5])
P('本文随后把训练目标从“题目属于哪个学科”改为“作答需要哪些学科”，在 600 条标注上重训第一级门控。同分布五折结果为 hit@1 0.832、hit@3 0.947、hit@5 0.982；关键在于跨门类子集上“命中表面之外学科”的比例达到 0.830，而直接以表面学科为预测的基线仅为 0.346。')
P('这一对比揭示了一个方法学问题：若以 hit@1 作为评价指标，表面基线的 0.875 反而高于门控的 0.832，从而得出“门控无用”的相反结论。原因是 69% 的题目表面学科即实际所需，基线在这一部分刷高了指标。因此评价第一级门控必须使用跨门类子集上的表面外命中率。')
doc.add_page_break()
doc.save(str(DOC))
print('build4 OK', DOC.stat().st_size, 'bytes')
