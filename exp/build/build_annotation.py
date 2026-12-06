import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
"""生成 necessary_domains 标注包：CSV + 离线单文件 HTML + 指南。"""
import json, csv, sys, pathlib, collections
sys.path.insert(0, _ROOT_S)
from data.taxonomy import TAXONOMY, ALL_LABELS, PARENT

ANN = pathlib.Path(_R(r"ann")); ANN.mkdir(parents=True, exist_ok=True)
qmap = {}
for line in open(_R(r"data\questions.jsonl"), encoding="utf-8"):
    r = json.loads(line); qmap[r["qid"]] = r

# 选样：强成员 a_math 答错的题（隐藏维度候选）+ 答对的题（对照）
cand_fail, cand_ok = [], []
for f in pathlib.Path(_R(r"runs\v2\e3")).glob("*.json"):
    j = json.loads(f.read_text(encoding="utf-8"))
    qid = j["qid"]; q = qmap.get(qid)
    if not q:
        continue
    d = (j.get("per_agent") or {}).get("a_math") or {}
    ok = d.get("correct")
    rec = {"qid": qid, "question": q["question"].replace("\n", " ")[:600],
           "gold": str(q["gold"]), "surface_domain": q.get("surface_domain") or "",
           "source": q["source"], "answer_type": q["answer_type"]}
    (cand_fail if ok is False else cand_ok).append(rec)

# 更细的三组选样：单强模型错 / 多成员同时错（更难的隐藏维度候选） / 全对（对照）
gA, gB, gC = [], [], []
for f in pathlib.Path(_R(r"runs\v2\e3")).glob("*.json"):
    j = json.loads(f.read_text(encoding="utf-8"))
    qid = j["qid"]; q = qmap.get(qid)
    if not q:
        continue
    pas = j.get("per_agent") or {}
    if not pas:
        continue
    n_wrong = sum(1 for d in pas.values() if d.get("correct") is False)
    n_known = sum(1 for d in pas.values() if d.get("correct") is not None)
    a_math = (pas.get("a_math") or {}).get("correct")
    rec = {"qid": qid, "question": q["question"].replace("\n", " ")[:600],
           "gold": str(q["gold"]), "surface_domain": q.get("surface_domain") or "",
           "source": q["source"], "answer_type": q["answer_type"],
           "_n_wrong": n_wrong, "_n_known": n_known, "_a_math": a_math}
    if a_math is False:
        gA.append(rec)
    elif n_known >= 2 and n_wrong >= 2:
        gB.append(rec)
    elif n_known >= 2 and n_wrong == 0:
        gC.append(rec)
for g in (gA, gB, gC):
    g.sort(key=lambda x: x["qid"])
print(f"分组：A 强模型错={len(gA)}  B 多成员同错={len(gB)}  C 全对={len(gC)}")
pick = gA[:30] + gB[:20] + gC[:20]
print(f"选取 {len(pick)} 题（A {min(30,len(gA))} / B {min(20,len(gB))} / C {min(20,len(gC))}）")
print(f"候选：强模型答错 {len(cand_fail)}，答对 {len(cand_ok)}；选取 {len(pick)} 题")

FIELDS = ["qid", "source", "answer_type", "surface_domain", "question", "gold",
          "necessary_domains", "is_hidden", "confidence", "note"]
with (ANN / "annotate.csv").open("w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=FIELDS)
    w.writeheader()
    for r in pick:
        row = {k: r.get(k, "") for k in FIELDS}
        row["necessary_domains"] = ""; row["is_hidden"] = ""
        row["confidence"] = ""; row["note"] = ""
        w.writerow(row)

# 已有进展（若之前标过一部分）
prev = {}
if (ANN / "annotate.done.csv").exists():
    for row in csv.DictReader((ANN / "annotate.done.csv").open(encoding="utf-8-sig")):
        prev[row["qid"]] = row

tax = {p: [] for p in [l for l, pp in TAXONOMY if pp is None]}
for lab, par in TAXONOMY:
    if par:
        tax.setdefault(par, []).append(lab)

HTML = """<!doctype html><html lang="zh"><meta charset="utf-8">
<title>necessary_domains 标注</title>
<style>
body{font:14px/1.6 system-ui,"Microsoft YaHei";margin:0;background:#f6f7f9}
header{position:sticky;top:0;background:#fff;border-bottom:1px solid #ddd;padding:10px 16px;z-index:9}
.card{background:#fff;margin:16px;padding:16px;border-radius:8px;box-shadow:0 1px 3px #0001}
.q{font-size:15px;white-space:pre-wrap;margin:8px 0}
.gold{color:#0a7;font-weight:600}
.door{margin:8px 0 2px;font-weight:600;color:#345}
label.chk{display:inline-block;margin:2px 10px 2px 0;white-space:nowrap}
.tip{color:#888;font-size:12px}
textarea,input[type=text]{width:100%;box-sizing:border-box}
button{padding:6px 14px;margin-right:8px;cursor:pointer}
.pill{display:inline-block;background:#eef;border-radius:10px;padding:1px 8px;margin:2px}
</style>
<header>
<b>necessary_domains 标注</b>
<span class="tip">　目标：标注「答对这道题真正需要哪些学科」。不确定就写 confidence=low，不要猜。</span><br>
<input type="file" id="f" accept=".csv"> 
<button id="prev">上一题</button><button id="next">下一题</button>
<span id="pos"></span>
<button id="exp" style="float:right;background:#0a7;color:#fff;border:0">导出 CSV</button>
</header>
<div id="app"></div>
<script>
const TAX=__TAX__;
let rows=[],i=0,state={};
const $=s=>document.querySelector(s);
function parseCSV(t){const L=t.replace(/\\r/g,'').split('\\n').filter(x=>x);
 const h=L[0].split(',');return L.slice(1).map(l=>{const c=l.match(/("([^"]|"")*"|[^,]*)(,|$)/g).slice(0,h.length).map(x=>x.replace(/,$/,'').replace(/^"|"$/g,'').replace(/""/g,'"'));
 const o={};h.forEach((k,j)=>o[k.trim()]=c[j]||'');return o;});}
function esc(s){return (s||'').replace(/[&<>]/g,m=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[m]));}
function render(){
 const r=rows[i];if(!r){$('#app').innerHTML='<div class="card">没有数据，先选 CSV</div>';return;}
 const st=state[r.qid]||(state[r.qid]={doms:[],conf:'mid',note:''});
 let h='<div class="card"><div class="tip">'+esc(r.qid)+' · '+esc(r.source)+' · 表面学科: '+esc(r.surface_domain)+'</div>';
 h+='<div class="q">'+esc(r.question)+'</div>';
 h+='<div>标准答案：<span class="gold">'+esc(r.gold)+'</span></div>';
 h+='<div class="tip" style="margin-top:10px">勾选「答对本题真正需要」的学科（可多选，可跨门类）：</div>';
 for(const door in TAX){
  h+='<div class="door">'+door+'</div><div>';
  for(const leaf of TAX[door]){
   const on=st.doms.includes(leaf)?' checked':'';
   h+='<label class="chk"><input type="checkbox" data-l="'+leaf+'"'+on+'>'+leaf+'</label>';
  }
  h+='</div>';
 }
 h+='<div class="door">其它（手填，分号分隔）</div><input type="text" id="extra" value="'+esc((st.extra||''))+'">';
 h+='<div class="door">置信度</div>';
 for(const v of ['high','mid','low']){
  h+='<label class="chk"><input type="radio" name="conf" value="'+v+'"'+(st.conf===v?' checked':'')+'>'+v+'</label>';
 }
 h+='<div class="door">备注</div><textarea id="note" rows="2">'+esc(st.note||'')+'</textarea>';
 h+='<div style="margin-top:10px">已选：'+(st.doms.map(d=>'<span class="pill">'+d+'</span>').join('')||'<span class="tip">无</span>')+'</div></div>';
 $('#app').innerHTML=h;
 document.querySelectorAll('input[data-l]').forEach(cb=>cb.onchange=e=>{
  const l=e.target.dataset.l;const a=state[r.qid];
  if(e.target.checked){if(!a.doms.includes(l))a.doms.push(l);}else{a.doms=a.doms.filter(x=>x!==l);}
  render();});
 document.querySelectorAll('input[name=conf]').forEach(rb=>rb.onchange=e=>{state[rows[i].qid].conf=e.target.value;});
 $('#extra').onchange=e=>{state[rows[i].qid].extra=e.target.value;};
 $('#note').onchange=e=>{state[rows[i].qid].note=e.target.value;};
 $('#pos').textContent=' '+(i+1)+' / '+rows.length+'　已标 '+Object.keys(state).length;
}
$('#f').onchange=e=>{const fr=new FileReader();fr.onload=()=>{rows=parseCSV(fr.result);
 const saved=localStorage.getItem('ann_state');if(saved)state=JSON.parse(saved);i=0;render();};
 fr.readAsText(e.target.files[0],'utf-8');};
$('#next').onclick=()=>{if(i<rows.length-1){i++;render();}};
$('#prev').onclick=()=>{if(i>0){i--;render();}};
$('#exp').onclick=()=>{
 localStorage.setItem('ann_state',JSON.stringify(state));
 const H=['qid','source','answer_type','surface_domain','question','gold','necessary_domains','is_hidden','confidence','note'];
 const q=s=>'"'+String(s||'').replace(/"/g,'""')+'"';
 let out=H.join(',')+'\\n';
 rows.forEach(r=>{const st=state[r.qid]||{doms:[],conf:'',note:'',extra:''};
  const doms=[...st.doms];if(st.extra)st.extra.split(/[;；]/).forEach(x=>{x=x.trim();if(x)doms.push(x);});
  const surf=(r.surface_domain||'').replace(/\\s+/g,'_');
  const hid=doms.some(d=>d!==surf)?'true':'false';
  out+=[q(r.qid),q(r.source),q(r.answer_type),q(r.surface_domain),q(r.question),q(r.gold),
        q(doms.join(';')),q(doms.length?hid:''),q(st.conf),q(st.note)].join(',')+'\\n';});
 const b=new Blob([out],{type:'text/csv;charset=utf-8'});const a=document.createElement('a');
 a.href=URL.createObjectURL(b);a.download='annotate.done.csv';a.click();};
</script></html>"""
(ANN / "annotator.html").write_text(
    HTML.replace("__TAX__", json.dumps(tax, ensure_ascii=False)), encoding="utf-8")

guide = """# necessary_domains 标注指南

## 你要回答的唯一问题

> **答对这道题，真正需要哪些学科的知识？**

注意：不是"这题看起来像哪个学科"（那是 `surface_domain`），而是**做对它所必需的**。

## 三步

1. 双击 `annotator.html`（纯离线，不联网，进度存浏览器本地）
2. 选择 `annotate.csv`
3. 逐题勾选学科 → 点右上「导出 CSV」得到 `annotate.done.csv`

## 判断规则

| 情况 | 怎么标 |
|---|---|
| 只需题面学科 | 只勾 surface_domain 对应项 → `is_hidden=false` |
| 还需别的学科（隐藏维度） | 同时勾上 → `is_hidden=true`（脚本自动算） |
| 跨门类（如物理题需统计力学） | 勾两个门类下的项 |
| 拿不准 | 勾最可能的两项，`confidence=low`，备注写疑点 |
| 完全看不懂 | 不勾任何项，`confidence=low`，备注写"无法判断" |

## 已选样本构成

- **50 题：强模型答错的** —— 隐藏维度的高概率候选
- **30 题：强模型答对的** —— 对照组，防止把所有题都标成 hidden

两组都必须标。只标错的会让 `is_hidden` 系统性偏高。

## 不要做的事

- 不要按答案反推（"答案是 3 所以是数学"）——要看**求解过程需要什么**
- 不要全选（等于没标）
- 不要改 `qid` / `question` / `gold` 列

## 完成后

把 `annotate.done.csv` 放回 `G:\\ma-debate\\ann\\`，我会自动算 Cohen's κ 并接入：
- 门控 L2/L3 的训练标签
- 缺口检测的精度评测
- 隐藏维度专项集（E5）
"""
(ANN / "GUIDE.md").write_text(guide, encoding="utf-8")
print(f"生成完毕：{ANN}")
for f in sorted(ANN.iterdir()):
    print(f"  {f.name:20s} {f.stat().st_size:>8} B")
