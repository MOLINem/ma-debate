# -*- coding: utf-8 -*-
"""第三部分：版面、目录、最终保存。"""
import sys
sys.path.insert(0, r"G:\ma-debate\docs\thesis\v2\build")
import dlib as L
from docx import Document

d = Document(str(L.V2 / "thesis_v3.docx"))

BREAKS = {"目　录", "摘　要", "Abstract",
          "第1章　绪论", "第2章　相关工作", "第3章　承重环节审计方法",
          "第4章　评测口径", "第5章　应用一：多智能体推理系统",
          "第6章　应用二：第三方实现的审计", "第7章　方法验证与可复现性",
          "第8章　结论与边界条件", "参考文献", "致　谢"}

L.layout(d, BREAKS)
n = L.build_toc(d, "目　录")
print("目录条目:", n)

# 目录后紧跟摘要，需保证摘要分页（layout 已设）；目录标题本身也要分页
for p in d.paragraphs:
    if p.text.strip() == "目　录" and not p.style.name.startswith("Heading"):
        p.paragraph_format.page_break_before = True

d.save(str(L.V2 / "thesis_v3.docx"))
print("saved")
