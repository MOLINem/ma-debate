import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
import pathlib, re
s = pathlib.Path(_R(r"exp\eval\v10_verify_merge.py")).read_text(encoding="utf-8-sig")
for name in ("S1","S2","S3"):
    m = re.search(name + r' = """(.*?)"""', s, re.S)
    print("="*74); print(f"--- 脚本里的 {name} ---")
    print(m.group(1) if m else "未找到")
