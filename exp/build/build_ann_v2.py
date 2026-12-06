import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
"""标注集 v2：以跨学科题为主，并新增必填字段「这道题表面属于哪个学科」。"""
import json, csv, pathlib, sys, collections
sys.path.insert(0, _ROOT_S)
from data.taxonomy import TAXONOMY, ancestors

ANN = pathlib.Path(_R(r"ann"))
allq = [json.loads(l) for l in open(_R(r"data\questions.jsonl"), encoding="utf-8")]

# TheoremQA 天然跨学科（题干常是物理/工程，需要数学工具）
th = [q for q in allq if q["source"] == "theoremqa" and q["answer_type"] == "numeric"]
m5 = [q for q in allq if q["source"] == "math500" and q["split"] == "holdout"
      and q["answer_type"] == "numeric"]
mp = [q for q in allq if q["source"] == "mmlupro"]

# 用已有 emoji-free 证据挑：TheoremQA 里同时命中数学+其他学科标签的优先
from core import project
scored = []
for q in th[:400]:
    tags = project.project_scores(q["question"], k=8)
    labs = [t for t, s in tags]
    other = [l for l in labs if l not in ("数学", "数理逻辑", "理学", "统计学")]
    if other:
        scored.append((len(other), q))
scored.sort(key=lambda x: -x[0])
pick_th = [q for _, q in scored[:40]]
print(f"TheoremQA 跨学科候选 {len(scored)} 道，选 {len(pick_th)}")

pick_m5 = m5[:12]
pick_mp = mp[:8]
SEL = pick_th + pick_m5 + pick_mp
print(f"v2 标注集：TheoremQA {len(pick_th)} / MATH-500 {len(pick_m5)} / MMLU-Pro {len(pick_mp)}"
      f" = {len(SEL)} 题")
print("题型:", dict(collections.Counter(q['answer_type'] for q in SEL)))

FIELDS = ["qid", "source", "answer_type", "surface_domain_auto", "question", "gold",
          "surface_domain_你判断", "necessary_domains", "is_hidden", "confidence", "note"]
with (ANN / "annotate_v2.csv").open("w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=FIELDS)
    w.writeheader()
    for q in SEL:
        row = {k: "" for k in FIELDS}
        row.update(qid=q["qid"], source=q["source"], answer_type=q["answer_type"],
                   surface_domain_auto=q.get("surface_domain") or "",
                   question=(q["question"] or "").replace("\n", " ")[:700],
                   gold=str(q["gold"]))
        w.writerow(row)

tasks = [{"data": {"qid": q["qid"], "question": (q["question"] or "").replace("\n", " ")[:700],
                   "gold": str(q["gold"]), "surface_auto": q.get("surface_domain") or "",
                   "source": q["source"], "answer_type": q["answer_type"], "idx": i + 1}}
         for i, q in enumerate(SEL)]
(ANN / "ls_tasks_v2.json").write_text(json.dumps(tasks, ensure_ascii=False, indent=1),
                                      encoding="utf-8")

# 模板 v2：新增 surface 判定
roots = [l for l, p in TAXONOMY if p is None]
def root_of(lab):
    a = ancestors(lab)
    return a[-1] if a else lab
groups = {r: [] for r in roots}
for lab, par in TAXONOMY:
    if par:
        groups.setdefault(root_of(lab), []).append(lab)

def esc(s):
    return (str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace('"', "&quot;"))

P = ['<View>']
P.append('  <Style>.q{font-size:16px;line-height:1.7}.meta{color:#888;font-size:12px}'
         '.gold{color:#0a7;font-weight:600}.door{margin-top:12px;font-weight:600;color:#345}'
         '</Style>')
P.append('  <View style="padding:16px">')
P.append('    <Text name="meta" value="$idx / $source / $answer_type / 数据集原标签: $surface_auto" className="meta"/>')
P.append('    <Text name="question" value="$question" className="q"/>')
P.append('    <Text name="gold" value="标准答案：$gold" className="gold"/>')
P.append('  </View>')
P.append('  <Header value="第 1 步：这道题【表面】属于哪个学科？（做题人第一眼看它属于哪个领域）"/>')
P.append('  <Choices name="surface_l1" toName="question" choice="single" showInline="true">')
for r in roots:
    P.append(f'    <Choice value="{esc(r)}"/>')
P.append('  </Choices>')
P.append('  <Header value="第 2 步：答对这道题【真正需要】哪些学科？（可多选，可跨门类）"/>')
for r in roots:
    if not groups.get(r):
        continue
    P.append('  <View>')
    P.append(f'    <Header value="{esc(r)}" className="door"/>')
    P.append(f'    <Choices name="doms_{roots.index(r)}" toName="question" choice="multiple" showInline="true">')
    for lf in groups[r]:
        P.append(f'      <Choice value="{esc(lf)}"/>')
    P.append('    </Choices>')
    P.append('  </View>')
P.append('  <View style="margin-top:16px">')
P.append('    <TextArea name="extra" toName="question" placeholder="其它学科（分号分隔）" rows="1" maxSubmissions="1"/>')
P.append('  </View>')
P.append('  <Header value="置信度"/>')
P.append('  <Choices name="confidence" toName="question" choice="single" showInline="true">')
for v in ("high", "mid", "low"):
    P.append(f'    <Choice value="{v}"/>')
P.append('  </Choices>')
P.append('  <View style="margin-top:12px">')
P.append('    <TextArea name="note" toName="question" placeholder="备注" rows="2" maxSubmissions="1"/>')
P.append('  </View>')
P.append('</View>')
xml = "\n".join(P)
import xml.etree.ElementTree as ET
ET.fromstring(xml)
(ANN / "labeling_config_v2.xml").write_text(xml, encoding="utf-8")
print(f"labeling_config_v2.xml well-formed, {len(xml)} 字节")
print("\n关键变化：新增「第 1 步 表面学科」单选，解决 TheoremQA 无法判定 hidden 的问题")
