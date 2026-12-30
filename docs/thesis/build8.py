import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
from docx import Document
from docx.shared import Pt
from docx.enum.text import WD_ALIGN_PARAGRAPH
import pathlib
DOC = pathlib.Path(_R(r"docs\thesis\thesis_draft.docx"))
doc = Document(str(DOC))

# 1) 样式层清零
st = doc.styles['Normal']
st.paragraph_format.first_line_indent = Pt(0)
st.paragraph_format.left_indent = Pt(0)

# 2) 标题样式清零
for name in ('Heading 1','Heading 2','Heading 3'):
    hs = doc.styles[name]
    hs.paragraph_format.first_line_indent = Pt(0)
    hs.paragraph_format.left_indent = Pt(0)

# 3) 逐段：正文加 24pt 缩进；居中/标题/表格说明不加
n_body = n_zero = 0
for p in doc.paragraphs:
    if p.alignment == WD_ALIGN_PARAGRAPH.CENTER:
        p.paragraph_format.first_line_indent = Pt(0)
        p.paragraph_format.left_indent = Pt(0); n_zero += 1
        continue
    if p.style.name.startswith('Heading'):
        p.paragraph_format.first_line_indent = Pt(0)
        p.paragraph_format.left_indent = Pt(0); n_zero += 1
        continue
    txt = p.text.strip()
    if not txt:
        p.paragraph_format.first_line_indent = Pt(0); n_zero += 1
        continue
    if p.paragraph_format.left_indent and p.paragraph_format.left_indent.pt > 0:
        continue  # 参考文献悬挂缩进，保留
    p.paragraph_format.first_line_indent = Pt(24); n_body += 1

print('正文缩进段落', n_body, '  零缩进段落', n_zero)
doc.save(str(DOC))
