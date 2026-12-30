# -*- coding: utf-8 -*-
"""收尾：A4、页脚页码、摘要前插入目录域。"""
import pathlib
from docx import Document
from docx.shared import Pt, Cm
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

DOC = pathlib.Path(r"G:\ma-debate\docs\thesis\v2\thesis_v2.docx")
d = Document(str(DOC))

# --- A4 与页边距 ---
for s in d.sections:
    s.page_width  = Cm(21.0); s.page_height = Cm(29.7)
    s.top_margin = Cm(2.54); s.bottom_margin = Cm(2.54)
    s.left_margin = Cm(3.17); s.right_margin = Cm(3.17)

# --- 页脚页码 ---
def add_page_number(par):
    par.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = par.add_run()
    f1 = OxmlElement("w:fldChar"); f1.set(qn("w:fldCharType"), "begin"); run._r.append(f1)
    t = OxmlElement("w:instrText"); t.set(qn("xml:space"), "preserve"); t.text = " PAGE "
    run._r.append(t)
    f2 = OxmlElement("w:fldChar"); f2.set(qn("w:fldCharType"), "end"); run._r.append(f2)
    run.font.size = Pt(10.5)

for s in d.sections:
    s.footer.is_linked_to_previous = False
    p = s.footer.paragraphs[0] if s.footer.paragraphs else s.footer.add_paragraph()
    add_page_number(p)

# --- 目录块：在文末创建，再整体搬到“摘　要”之前 ---
anchor = None
for par in d.paragraphs:
    if par.text.strip() == "摘　要":
        anchor = par; break

if anchor is None:
    raise SystemExit("找不到 摘要 标题")

new_pars = []

h = d.add_paragraph(); h.alignment = WD_ALIGN_PARAGRAPH.CENTER
hr = h.add_run("目　录"); hr.font.size = Pt(16); hr.font.bold = True
hr.font.name = "Times New Roman"; hr._element.rPr.rFonts.set(qn("w:eastAsia"), "黑体")
new_pars.append(h)

toc = d.add_paragraph()
r = toc.add_run()
f1 = OxmlElement("w:fldChar"); f1.set(qn("w:fldCharType"), "begin"); r._r.append(f1)
it = OxmlElement("w:instrText"); it.set(qn("xml:space"), "preserve")
it.text = r' TOC \o "1-2" \h \z \u '; r._r.append(it)
f2 = OxmlElement("w:fldChar"); f2.set(qn("w:fldCharType"), "separate"); r._r.append(f2)
f3 = OxmlElement("w:fldChar"); f3.set(qn("w:fldCharType"), "end"); r._r.append(f3)
new_pars.append(toc)

note = d.add_paragraph()
nr = note.add_run("（在 Word 中右键此处选「更新域」生成页码；LibreOffice 用「工具—更新—索引」）")
nr.font.size = Pt(9)
nr.font.name = "Times New Roman"; nr._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
new_pars.append(note)

pb = d.add_paragraph(); pb.add_run().add_break(WD_BREAK.PAGE)
new_pars.append(pb)

# 搬到 anchor 之前
for p in new_pars:
    anchor._p.addprevious(p._p)

d.save(str(DOC))
print("finalized:", DOC.stat().st_size, "bytes")
