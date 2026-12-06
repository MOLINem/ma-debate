import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
"""解析 Label Studio 导出 -> necessary_domains / is_hidden，并做质量检查。"""
import json, pathlib, collections, csv, sys
sys.path.insert(0, _ROOT_S)
from data.taxonomy import ALL_LABELS

P = pathlib.Path(_R(r"ann\ls_export.json"))
raw = json.loads(P.read_text(encoding="utf-8"))
print(f"任务 {len(raw)} 条")

def parse(task):
    anns = task.get("annotations") or []
    if not anns:
        return None
    r = anns[0].get("result") or []
    doms, extra, conf, note = [], [], None, None
    for item in r:
        fn = item.get("from_name", "")
        v = item.get("value") or {}
        if fn.startswith("doms_"):
            doms.extend(v.get("choices") or [])
        elif fn == "extra":
            extra.extend(v.get("text") or [])
        elif fn == "confidence":
            ch = v.get("choices") or []
            conf = ch[0] if ch else None
        elif fn == "note":
            note = " ".join(v.get("text") or [])
    for e in extra:
        for x in str(e).replace("；", ";").split(";"):
            x = x.strip()
            if x:
                doms.append(x)
    seen, dd = set(), []
    for d in doms:
        if d not in seen:
            seen.add(d); dd.append(d)
    return {"doms": dd, "conf": conf, "note": note}

rows = []
for t in raw:
    d = t.get("data") or {}
    a = parse(t)
    if a is None:
        continue
    surf = (d.get("surface_domain") or "").replace(" ", "_")
    hid = bool(a["doms"]) and any(x != surf for x in a["doms"])
    rows.append({"qid": d.get("qid"), "source": d.get("source"),
                 "surface_domain": d.get("surface_domain"),
                 "necessary_domains": ";".join(a["doms"]),
                 "is_hidden": hid if a["doms"] else "",
                 "confidence": a["conf"] or "", "note": a["note"] or ""})

print(f"已标注 {len(rows)}/{len(raw)}")

out = pathlib.Path(_R(r"ann\necessary_domains.csv"))
with out.open("w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
    w.writeheader(); w.writerows(rows)
print(f"写出 {out}")

n = len(rows)
empty = sum(1 for r in rows if not r["necessary_domains"])
hid = sum(1 for r in rows if r["is_hidden"] is True)
confs = collections.Counter(r["confidence"] for r in rows)
print("\n质量检查")
print(f"  空白（未勾任何学科）: {empty}  ({empty/max(n,1):.1%})")
print(f"  is_hidden=True      : {hid}  ({hid/max(n,1):.1%})")
print(f"  置信度分布           : {dict(confs)}")

cnt = collections.Counter()
for r in rows:
    for d in r["necessary_domains"].split(";"):
        if d: cnt[d] += 1
print(f"\n被标最多的学科（前 15）:")
for k, v in cnt.most_common(15):
    print(f"  {k:22s} {v}")
notin = [k for k in cnt if k not in ALL_LABELS]
print(f"\n不在 176 节点分类法内的标注: {len(notin)} 个 -> {notin[:8]}")

by_src = collections.Counter(r["source"] for r in rows)
print(f"\n按来源: {dict(by_src)}")
print(f"按题型: ", end="")
import json as J
qmap = {}
for line in open(_R(r"data\questions.jsonl"), encoding="utf-8"):
    q = J.loads(line); qmap[q["qid"]] = q
tc = collections.Counter(qmap.get(r["qid"], {}).get("answer_type") for r in rows)
print(dict(tc))
