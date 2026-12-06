import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
import pathlib
# 1) 更新题面里的判据
q = pathlib.Path(_R(r"data\design_final_q.md"))
t = q.read_text(encoding="utf-8")
t = t.replace(
"放行判据：第 i 批合格 ⇔ E_i / k ≤ 1.00（含等号），其中 k 由第 3 步的统计判定给出。",
"放行判据：第 i 批合格 ⇔ E_i ≤ k · (ΔT_w报告值 / 2.5 K)（含等号）。\n"
"其中 ΔT_w报告值 由第 2 步的逆像规则给出，k 由第 3 步的统计判定给出。")
q.write_text(t, encoding="utf-8")

# 2) 更新 v8 主环
for fn in ("v8_decompose.py", "v8_stability.py"):
    p = pathlib.Path(_R(r"exp\eval")) / fn
    s = p.read_text(encoding="utf-8-sig")
    s = s.replace('''            bad = sum(1 for e in E if e/g3 > 1.00)
            rate = 100*(25-bad)/25''',
'''            thr = g3 * (b/2.5)          # 判据: E_i <= k*(dT报告/2.5)
            bad = sum(1 for e in E if e > thr)
            rate = 100*(25-bad)/25''')
    s = s.replace('''    bad = sum(1 for e in E if e/g3 > 1.00)
    rate = 100*(25-bad)/25''',
'''    thr = g3 * (b/2.5)
    bad = sum(1 for e in E if e > thr)
    rate = 100*(25-bad)/25''')
    p.write_text(s, encoding="utf-8")
    print("updated", fn)
