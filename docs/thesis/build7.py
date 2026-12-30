import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
from docx import Document
from docx.shared import Pt, Cm
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.section import WD_ORIENT
import pathlib

DOC = pathlib.Path(_R(r"docs\thesis\thesis_draft.docx"))
doc = Document(str(DOC))

# A4 + 中文论文常用页边距
for sec in doc.sections:
    sec.page_width  = Cm(21.0)
    sec.page_height = Cm(29.7)
    sec.top_margin    = Cm(2.5)
    sec.bottom_margin = Cm(2.5)
    sec.left_margin   = Cm(3.0)
    sec.right_margin  = Cm(2.5)

# 所有居中段落：清掉缩进
fixed = 0
for p in doc.paragraphs:
    if p.alignment == WD_ALIGN_PARAGRAPH.CENTER:
        p.paragraph_format.first_line_indent = Pt(0)
        p.paragraph_format.left_indent = Pt(0)
        p.paragraph_format.right_indent = Pt(0)
        fixed += 1
print('居中段落清零缩进:', fixed)

# 封面标题字号下调，确保不溢出（正文宽 15.5cm）
for p in doc.paragraphs[:40]:
    if p.alignment == WD_ALIGN_PARAGRAPH.CENTER:
        for r in p.runs:
            if r.font.size and r.font.size.pt >= 22:
                r.font.size = Pt(18)
            elif r.font.size and r.font.size.pt >= 18:
                r.font.size = Pt(16)

doc.save(str(DOC))
print('版面已修')
