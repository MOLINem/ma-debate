# -*- coding: utf-8 -*-
"""把 TOC 域替换为「书签 + PAGEREF 域」的静态目录。"""
import pathlib
from docx import Document
from docx.shared import Pt
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT, WD_TAB_LEADER
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

DOC = pathlib.Path(r"G:\ma-debate\docs\thesis\v2\thesis_v2.docx")
d = Document(str(DOC))

# ---------- 1) 给标题加书签 ----------
entries = []   # (level, text, bookmark)
bid = 1000
for p in d.paragraphs:
    t = p.text.strip()
    if not t or t == "目　录":
        continue
    is_h = p.style.name.startswith("Heading")
    if not is_h:
        # 摘要/Abstract 是 Heading1，已覆盖；跳过正文
        continue
    lvl = int(p.style.name.split()[-1])
    if lvl > 2:
        continue
    name = f"_Toc{bid}"
    bs = OxmlElement("w:bookmarkStart"); bs.set(qn("w:id"), str(bid)); bs.set(qn("w:name"), name)
    be = OxmlElement("w:bookmarkEnd"); be.set(qn("w:id"), str(bid))
    p._p.insert(0, bs)
    p._p.append(be)
    entries.append((lvl, t, name))
    bid += 1

print("书签数:", len(entries))

# ---------- 2) 删除旧的 TOC 域段与说明段 ----------
dead = []
for p in d.paragraphs:
    x = p._p.xml
    if 'TOC \\o' in x or "更新域" in p.text:
        dead.append(p)
for p in dead:
    p._p.getparent().remove(p._p)
print("删除旧 TOC 段:", len(dead))

# ---------- 3) 重建目录内容（插到“目　录”标题之后） ----------
toc_head = None
for p in d.paragraphs:
    if p.text.strip() == "目　录":
        toc_head = p; break
if toc_head is None:
    raise SystemExit("找不到目录标题")

built = []
for lvl, text, bm in entries:
    p = d.add_paragraph()
    pf = p.paragraph_format
    pf.first_line_indent = Pt(0)
    pf.left_indent = Pt(0) if lvl == 1 else Pt(21)
    pf.space_after = Pt(2)
    pf.tab_stops.add_tab_stop(Pt(425), WD_TAB_ALIGNMENT.RIGHT, WD_TAB_LEADER.DOTS)

    r1 = p.add_run(text)
    r1.font.name = "Times New Roman"
    r1._element.rPr.rFonts.set(qn("w:eastAsia"), "黑体" if lvl == 1 else "宋体")
    r1.font.size = Pt(12) if lvl == 1 else Pt(11)
    if lvl == 1: r1.font.bold = True

    rt = p.add_run("\t"); rt.font.size = Pt(12)

    fld = OxmlElement("w:fldSimple"); fld.set(qn("w:instr"), f" PAGEREF {bm} \\h ")
    inner = OxmlElement("w:r")
    rPr = OxmlElement("w:rPr")
    sz = OxmlElement("w:sz"); sz.set(qn("w:val"), "24"); rPr.append(sz)
    rf = OxmlElement("w:rFonts"); rf.set(qn("w:ascii"), "Times New Roman"); rPr.append(rf)
    inner.append(rPr)
    tx = OxmlElement("w:t"); tx.text = " "; inner.append(tx)
    fld.append(inner)
    p._p.append(fld)
    built.append(p)

for p in built:
    toc_head._p.addnext(p._p)
    toc_head = p

d.save(str(DOC))
print("目录条目:", len(built), " saved:", DOC.stat().st_size)
