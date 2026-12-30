# -*- coding: utf-8 -*-
"""把 thesis_v3_draft.md 转成 docx（用 dlib 的样式）。"""
import pathlib
import sys

ROOT = pathlib.Path(r"G:\ma-debate")
sys.path.insert(0, str(ROOT / "docs" / "thesis" / "v2" / "build"))
import dlib as D  # noqa: E402

MD = ROOT / "docs" / "thesis" / "v3" / "thesis_v3_draft.md"
OUT = ROOT / "docs" / "thesis" / "v3" / "thesis_v3_draft.docx"

lines = MD.read_text(encoding="utf-8").splitlines()
d = D.new_doc()
i = 0
while i < len(lines):
    ln = lines[i].rstrip()
    if not ln.strip():
        i += 1
        continue
    if ln.startswith("### "):
        D.H(d, ln[4:].strip(), 2); i += 1; continue
    if ln.startswith("## "):
        D.H(d, ln[3:].strip(), 1); i += 1; continue
    if ln.startswith("# "):
        p = d.add_paragraph(); p.alignment = 1
        r = p.add_run(ln[2:].strip()); r.font.size = __import__("docx").shared.Pt(16); r.bold = True
        i += 1; continue
    if ln.startswith("!["):
        import re as _re
        m = _re.match(r"!\[(.*?)\]\((.*?)\)", ln)
        if m:
            img = (MD.parent / m.group(2))
            if img.exists():
                d.add_picture(str(img), width=__import__("docx").shared.Inches(5.6))
                D.CAP(d, m.group(1))
        i += 1; continue
    if ln.startswith("|"):
        rows = []
        while i < len(lines) and lines[i].strip().startswith("|"):
            cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
            if not all(set(c) <= set("-: ") for c in cells):
                rows.append(cells)
            i += 1
        if rows:
            D.T(d, rows[0], rows[1:], fs=9.5)
        continue
    if ln.startswith("- "):
        D.P(d, "· " + ln[2:].strip(), indent=True)
        i += 1; continue
    D.P(d, ln.strip())
    i += 1

d.save(str(OUT))
print("saved:", OUT, OUT.stat().st_size)