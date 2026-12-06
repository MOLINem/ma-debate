import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
import pathlib
p = pathlib.Path(_R(r"core\gaphead.py"))
t = p.read_text(encoding="utf-8")
t = t.replace('    def predict(self, text, top=3, thr=0.15):', '    def predict(self, text, top=3, thr=0.0):')
t = t.replace('        sel = [self.doors[i] for i in order[:top] if p[i] >= thr]',
              '        sel = [self.doors[i] for i in order[:top] if p[i] > thr]')
p.write_text(t, encoding="utf-8")

# 接进 v7：用缺口头取代 dispatch 折算的那一路
q = pathlib.Path(_R(r"exp\run\run_v7.py"))
s = q.read_text(encoding="utf-8")
s = s.replace('from core import (schema, verdict, extract, local, dispatch, project, prompt,\n                  deepseek, kimi, stop, corr, pool)',
              'from core import (schema, verdict, extract, local, dispatch, project, prompt,\n                  deepseek, kimi, stop, corr, pool)\nfrom core.gaphead import GapHead')
s = s.replace('''        need = set()
        need |= {x for x in (to_lv1(l) for l in l1) if x}          # dispatch 折算''',
'''        need = set()
        # v1.4.0: 用训练过的多标签缺口头（top-3，5折覆盖 0.947）替代精确匹配
        GH = GapHead.get() if GapHead is not None else None
        if GH is not None:
            gd, gs = GH.predict(q["question"], top=3)
            STAT["gaphead_used"] += 1
            need |= {POOL_1LV1.get(d, d) for d in gd}
        need |= {x for x in (to_lv1(l) for l in l1) if x}          # dispatch 折算''')
s = s.replace('''POOL = pool.DisciplinePool()''',
'''POOL = pool.DisciplinePool()
# 门类 -> 其下一级学科（把缺口头的门类输出映射到学科池）
from data.taxonomy import TAXONOMY as _TX, ancestors as _anc
POOL_1LV1 = {}
for _l, _p in _TX:
    _a = _anc(_l)
    if len(_a) == 1:
        POOL_1LV1.setdefault(_a[0], _l)''')
q.write_text(s, encoding="utf-8")
print("v7 已接入缺口头")
