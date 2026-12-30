# -*- coding: utf-8 -*-
"""修复：把 bookmarkStart 移到 w:pPr 之后，并补回段落属性。"""
import pathlib
from docx import Document
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

DOC = pathlib.Path(r"G:\ma-debate\docs\thesis\v2\thesis_v2.docx")
d = Document(str(DOC))

moved = 0
for p in d.paragraphs:
    pel = p._p
    pPr = pel.find(qn("w:pPr"))
    if pPr is None:
        continue
    # 收集出现在 pPr 之前的 bookmarkStart
    pre = []
    for child in list(pel):
        if child is pPr:
            break
        if child.tag == qn("w:bookmarkStart"):
            pre.append(child)
    for bs in pre:
        pel.remove(bs)
        pPr.addnext(bs)
        moved += 1
print("书签位置修复:", moved)

# 补回分页属性
targets = {"摘　要","Abstract","第1章　绪论","第2章　相关工作","第3章　承重环节审计方法",
           "第4章　评测口径","第5章　应用一：多智能体推理系统",
           "第6章　应用二：第三方实现的审计","第7章　方法验证与可复现性",
           "第8章　结论与边界条件","参考文献","致　谢"}
fixed = 0
for p in d.paragraphs:
    if p.text.strip() in targets and not p.paragraph_format.page_break_before:
        p.paragraph_format.page_break_before = True
        fixed += 1
        print("  补分页:", p.text.strip())
print("补分页数:", fixed)

d.save(str(DOC))
print("saved:", DOC.stat().st_size)
