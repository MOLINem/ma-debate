import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
import pathlib
for fn in ("stratum_exp.py","stratum_v10.py"):
    p=pathlib.Path(_R(r"exp\eval"))/fn
    t=p.read_text(encoding="utf-8-sig")
    t=t.replace("[q not in DONE][:20]","[q not in DONE]")
    p.write_text(t,encoding="utf-8")
print("取消 20 题限制，改为全量续跑")
