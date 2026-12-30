import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
from docx import Document
from docx.shared import Pt
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml.ns import qn
from docx.oxml import OxmlElement
import pathlib, copy

DOC = pathlib.Path(_R(r"docs\thesis\thesis_draft.docx"))
doc = Document(str(DOC))

# 找到「第1章」标题段，在其前插入目录页
target = None
for p in doc.paragraphs:
    if p.text.strip().startswith('第1章'):
        target = p; break
if target is None:
    raise SystemExit('未找到第1章标题')

# 目录标题
toc_h = target.insert_paragraph_before('目　录')
toc_h.style = doc.styles['Heading 1']
for r in toc_h.runs:
    r.font.name='Times New Roman'; r._element.rPr.rFonts.set(qn('w:eastAsia'),'黑体')

# TOC 域
fp = target.insert_paragraph_before('')
fp.paragraph_format.first_line_indent = Pt(0)
run = fp.add_run()
fld = OxmlElement('w:fldSimple')
fld.set(qn('w:instr'), r'TOC \o "1-2" \h \z \u')
inner = OxmlElement('w:r')
t = OxmlElement('w:t')
t.text = '（右键此处选择“更新域”以生成目录，或按 Ctrl+A 后按 F9）'
inner.append(t)
fld.append(inner)
run._r.addnext(fld)

# 分页
brk = target.insert_paragraph_before('')
brk.add_run().add_break(WD_BREAK.PAGE)
brk.paragraph_format.first_line_indent = Pt(0)

doc.save(str(DOC))
print('目录页已插入')
