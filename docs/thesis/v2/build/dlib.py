# -*- coding: utf-8 -*-
"""论文构建工具：标题、段落、表格、插图、OMML 公式、目录、版面。"""
import pathlib
from docx import Document
from docx.shared import Pt, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT, WD_TAB_LEADER
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn, nsdecls
from docx.oxml import OxmlElement, parse_xml

V2 = pathlib.Path(r"G:\ma-debate\docs\thesis\v2")
FIGDIR = V2 / "figs"


def new_doc():
    d = Document()
    st = d.styles["Normal"]
    st.font.name = "Times New Roman"
    st.font.size = Pt(12)
    st._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
    st.paragraph_format.line_spacing = 1.5
    st.paragraph_format.space_after = Pt(0)
    st.paragraph_format.first_line_indent = Pt(0)
    for lvl, size in ((1, 16), (2, 14), (3, 13)):
        h = d.styles[f"Heading {lvl}"]
        h.font.name = "Times New Roman"
        h.font.size = Pt(size)
        h.font.bold = True
        h.font.color.rgb = RGBColor(0, 0, 0)
        h._element.rPr.rFonts.set(qn("w:eastAsia"), "黑体")
        h.paragraph_format.space_before = Pt(12)
        h.paragraph_format.space_after = Pt(6)
        h.paragraph_format.first_line_indent = Pt(0)
        h.paragraph_format.left_indent = Pt(0)
    for s in d.sections:
        s.page_width, s.page_height = Cm(21.0), Cm(29.7)
        s.top_margin = s.bottom_margin = Cm(2.54)
        s.left_margin = s.right_margin = Cm(3.17)
    return d


def H(d, t, lvl=1):
    h = d.add_heading(t, level=lvl)
    for r in h.runs:
        r.font.name = "Times New Roman"
        r._element.rPr.rFonts.set(qn("w:eastAsia"), "黑体")
    return h


def P(d, t, indent=True, center=False, bold=False, size=None, italic=False, keep_next=False):
    p = d.add_paragraph()
    pf = p.paragraph_format
    pf.first_line_indent = Pt(24) if (indent and not center) else Pt(0)
    pf.left_indent = Pt(0)
    if keep_next:
        pf.keep_with_next = True
    if center:
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run(t)
    r.font.name = "Times New Roman"
    r._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
    if bold:
        r.font.bold = True
    if italic:
        r.font.italic = True
    if size:
        r.font.size = Pt(size)
    return p


def CAP(d, t):
    p = d.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    pf = p.paragraph_format
    pf.first_line_indent = Pt(0)
    pf.keep_with_next = True
    pf.space_before = Pt(8) if t.startswith("图") else Pt(2)
    pf.space_after = Pt(3)
    r = p.add_run(t)
    r.font.size = Pt(10.5)
    r.font.bold = True
    r.font.name = "Times New Roman"
    r._element.rPr.rFonts.set(qn("w:eastAsia"), "黑体")
    return p


def T(d, header, rows, widths=None, fs=10.5):
    tb = d.add_table(rows=1, cols=len(header))
    tb.style = "Table Grid"
    tb.alignment = WD_TABLE_ALIGNMENT.CENTER

    def put(c, txt, b=False):
        c.text = ""
        pp = c.paragraphs[0]
        pp.alignment = WD_ALIGN_PARAGRAPH.CENTER
        pp.paragraph_format.first_line_indent = Pt(0)
        pp.paragraph_format.space_after = Pt(0)
        r = pp.add_run(str(txt))
        r.font.size = Pt(fs)
        r.font.bold = b
        r.font.name = "Times New Roman"
        r._element.rPr.rFonts.set(qn("w:eastAsia"), "黑体" if b else "宋体")

    for i, h in enumerate(header):
        put(tb.rows[0].cells[i], h, True)
    for row in rows:
        cs = tb.add_row().cells
        for i, v in enumerate(row):
            put(cs[i], v)
    if widths:
        for i, w in enumerate(widths):
            for row in tb.rows:
                row.cells[i].width = Cm(w)
    for i, row in enumerate(tb.rows):
        trPr = row._tr.get_or_add_trPr()
        trPr.append(OxmlElement("w:cantSplit"))
        if i == 0:
            trPr.append(OxmlElement("w:tblHeader"))
    return tb


def FIG(d, name, caption, width_cm=14.2):
    p = d.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.first_line_indent = Pt(0)
    p.paragraph_format.keep_with_next = True
    p.paragraph_format.space_before = Pt(8)
    p.add_run().add_picture(str(FIGDIR / name), width=Cm(width_cm))
    CAP(d, caption)


# ------------------------------------------------------------ OMML 公式片段
def _run(t):
    return f'<m:r><m:t xml:space="preserve">{t}</m:t></m:r>'


def _frac(n, dd):
    return f"<m:f><m:num>{n}</m:num><m:den>{dd}</m:den></m:f>"


def _sup(b, s):
    return f"<m:sSup><m:e>{b}</m:e><m:sup>{s}</m:sup></m:sSup>"


def _sub(b, s):
    return f"<m:sSub><m:e>{b}</m:e><m:sub>{s}</m:sub></m:sSub>"


def _subsup(b, sb, sp):
    return f"<m:sSubSup><m:e>{b}</m:e><m:sub>{sb}</m:sub><m:sup>{sp}</m:sup></m:sSubSup>"


def _nary(upper, body, lower="i=1"):
    return ('<m:nary><m:naryPr><m:chr m:val="&#8721;"/>'
            '<m:limLoc m:val="undOvr"/></m:naryPr>'
            f'<m:sub>{_run(lower)}</m:sub><m:sup>{upper}</m:sup>'
            f"<m:e>{body}</m:e></m:nary>")


def EQ(d, body_xml, number):
    p = d.add_paragraph()
    pf = p.paragraph_format
    pf.first_line_indent = Pt(0)
    pf.space_before = Pt(6)
    pf.space_after = Pt(6)
    text_w = Cm(21.0 - 3.17 * 2)
    pf.tab_stops.add_tab_stop(int(text_w / 2), WD_TAB_ALIGNMENT.CENTER)
    pf.tab_stops.add_tab_stop(text_w, WD_TAB_ALIGNMENT.RIGHT)
    r = p.add_run("\t")
    r.font.size = Pt(12)
    xml = f'<m:oMath {nsdecls("m", "w")}>{body_xml}</m:oMath>'
    p._p.append(parse_xml(xml))
    r2 = p.add_run(f"\t({number})")
    r2.font.name = "Times New Roman"
    r2.font.size = Pt(12)
    return p


# ------------------------------------------------------------ 版面与目录
def _page_field(par):
    par.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = par.add_run()
    f1 = OxmlElement("w:fldChar"); f1.set(qn("w:fldCharType"), "begin")
    run._r.append(f1)
    it = OxmlElement("w:instrText"); it.set(qn("xml:space"), "preserve")
    it.text = " PAGE "; run._r.append(it)
    f2 = OxmlElement("w:fldChar"); f2.set(qn("w:fldCharType"), "end")
    run._r.append(f2)
    run.font.size = Pt(10.5)


def layout(d, break_titles):
    for s in d.sections:
        s.page_width, s.page_height = Cm(21.0), Cm(29.7)
        s.top_margin = s.bottom_margin = Cm(2.54)
        s.left_margin = s.right_margin = Cm(3.17)
        s.different_first_page_header_footer = True
        s.footer.is_linked_to_previous = False
        fp = s.footer.paragraphs[0] if s.footer.paragraphs else s.footer.add_paragraph()
        _page_field(fp)
        if s.first_page_footer is not None:
            s.first_page_footer.is_linked_to_previous = False
            for pp in list(s.first_page_footer.paragraphs):
                for r in list(pp.runs):
                    r._r.getparent().remove(r._r)
    for p in d.paragraphs:
        if p.text.strip() in break_titles:
            p.paragraph_format.page_break_before = True


def build_toc(d, toc_title):
    entries = []
    bid = 2000
    for p in d.paragraphs:
        t = p.text.strip()
        if not t or t == toc_title or not p.style.name.startswith("Heading"):
            continue
        lvl = int(p.style.name.split()[-1])
        if lvl > 2:
            continue
        name = f"_Toc{bid}"
        bs = OxmlElement("w:bookmarkStart")
        bs.set(qn("w:id"), str(bid)); bs.set(qn("w:name"), name)
        be = OxmlElement("w:bookmarkEnd"); be.set(qn("w:id"), str(bid))
        pPr = p._p.find(qn("w:pPr"))
        if pPr is not None:
            pPr.addnext(bs)
        else:
            p._p.insert(0, bs)
        p._p.append(be)
        entries.append((lvl, t, name))
        bid += 1

    head = None
    for p in d.paragraphs:
        if p.text.strip() == toc_title and not p.style.name.startswith("Heading"):
            head = p
            break
    if head is None:
        raise RuntimeError("找不到目录标题")

    made = []
    for lvl, text, bm in entries:
        p = d.add_paragraph()
        pf = p.paragraph_format
        pf.first_line_indent = Pt(0)
        pf.left_indent = Pt(0) if lvl == 1 else Pt(21)
        pf.line_spacing = 1.2
        pf.space_after = Pt(3)
        pf.tab_stops.add_tab_stop(Pt(415), WD_TAB_ALIGNMENT.RIGHT, WD_TAB_LEADER.DOTS)
        r1 = p.add_run(text)
        r1.font.name = "Times New Roman"
        r1._element.rPr.rFonts.set(qn("w:eastAsia"), "黑体" if lvl == 1 else "宋体")
        r1.font.size = Pt(12) if lvl == 1 else Pt(11)
        r1.font.bold = (lvl == 1)
        p.add_run("\t").font.size = Pt(12)
        fld = parse_xml(
            f'<w:fldSimple {nsdecls("w")} w:instr=" PAGEREF {bm} \\h ">'
            '<w:r><w:rPr><w:rFonts w:ascii="Times New Roman"/>'
            '<w:sz w:val="24"/></w:rPr><w:t> </w:t></w:r></w:fldSimple>')
        p._p.append(fld)
        made.append(p)

    for p in made:
        head._p.addnext(p._p)
        head = p
    return len(made)
