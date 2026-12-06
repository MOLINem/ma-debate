import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
import pathlib, re
p = pathlib.Path(_R(r"docs\PAPER_DRAFT.md"))
t = p.read_text(encoding="utf-8")
i = t.find("\n---\n\n## Abstract (EN)")
assert i > 0
en = t[i:]
t = t[:i]
j = t.index("## 1. 引言")
t = t[:j] + en.strip() + "\n\n---\n\n" + t[j:]
p.write_text(t, encoding="utf-8")
heads = re.findall(r"^#{2,3} .*$", t, re.M)
print("前 5 个章节:", heads[:5])
