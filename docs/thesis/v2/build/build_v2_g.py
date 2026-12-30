# -*- coding: utf-8 -*-
"""修补：删除空页、封面不显示页码、分页改用段落属性。"""
import pathlib
from docx import Document
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

DOC = pathlib.Path(r"G:\ma-debate\docs\thesis\v2\thesis_v2.docx")
d = Document(str(DOC))

def is_pagebreak_only(p):
    """段落是否只含一个分页符。"""
    txt = p.text.strip()
    if txt:
        return False
    xml = p._p.xml
    return 'w:type="page"' in xml or '<w:br' in xml

# 1) 删除所有“只含分页符”的空段落
removed = 0
for p in list(d.paragraphs):
    if is_pagebreak_only(p):
        p._p.getparent().remove(p._p)
        removed += 1
print("删除分页段:", removed)

# 2) 找出 目录 / 摘要 / Abstract / 各章 标题，给它们加 page_break_before
targets = {"目　录","摘　要","Abstract"}
for p in d.paragraphs:
    t = p.text.strip()
    if t in targets:
        p.paragraph_format.page_break_before = True
        print("  分页前置于:", t)
    elif t.startswith("第1章") or t.startswith("参考文献") or t.startswith("致　谢"):
        p.paragraph_format.page_break_before = True
        print("  分页前置于:", t)

# 3) 删掉封面多余的顶部空段（前 6 个空段减为 3 个）
blanks = [p for p in d.paragraphs[:8] if not p.text.strip()]
for p in blanks[3:]:
    p._p.getparent().remove(p._p)
print("  封面空段精简:", len(blanks)-3)

# 4) 封面不显示页码：首页页脚独立且留空
for s in d.sections:
    s.different_first_page_header_footer = True
    if s.first_page_footer is not None:
        s.first_page_footer.is_linked_to_previous = False
        for p in list(s.first_page_footer.paragraphs):
            for r in list(p.runs):
                r._r.getparent().remove(r._r)

d.save(str(DOC))
print("saved:", DOC.stat().st_size, "bytes")
