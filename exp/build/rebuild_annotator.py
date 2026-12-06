import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
"""用健壮的 CSV 状态机重新生成 annotator.html（修正 BOM 与引号解析）。"""
import json, pathlib, sys
sys.path.insert(0, _ROOT_S)
from data.taxonomy import TAXONOMY

ANN = pathlib.Path(_R(r"ann"))
tax = {p: [] for p, pp in TAXONOMY if pp is None}
for lab, par in TAXONOMY:
    if par:
        tax.setdefault(par, []).append(lab)

JS = r"""
function parseCSV(t){
  if(t.charCodeAt(0)===0xFEFF) t=t.slice(1);
  const rows=[]; let row=[], cur='', q=false;
  for(let k=0;k<t.length;k++){
    const ch=t[k];
    if(q){
      if(ch==='"'){ if(t[k+1]==='"'){cur+='"';k++;} else q=false; }
      else cur+=ch;
    } else {
      if(ch==='"') q=true;
      else if(ch===','){ row.push(cur); cur=''; }
      else if(ch==='\n'){ row.push(cur); cur=''; rows.push(row); row=[]; }
      else if(ch==='\r'){ }
      else cur+=ch;
    }
  }
  if(cur!==''||row.length){ row.push(cur); rows.push(row); }
  const h=rows.shift().map(s=>s.trim());
  return rows.filter(r=>r.join('').trim()).map(r=>{const o={};h.forEach((k,j)=>o[k]=r[j]||'');return o;});
}
"""

HTML = """<!doctype html><html lang="zh"><head><meta charset="utf-8">
<title>necessary_domains 标注</title>
<style>
body{font:14px/1.7 system-ui,"Microsoft YaHei";margin:0;background:#f6f7f9}
header{position:sticky;top:0;background:#fff;border-bottom:1px solid #ddd;padding:10px 16px;z-index:9}
.card{background:#fff;margin:16px;padding:16px 20px;border-radius:8px;box-shadow:0 1px 3px #0001;max-width:1100px}
.q{font-size:15px;white-space:pre-wrap;margin:10px 0;background:#fafbfc;padding:10px;border-radius:6px}
.gold{color:#0a7;font-weight:600}
.door{margin:10px 0 2px;font-weight:600;color:#345;border-left:3px solid #0a7;padding-left:8px}
label.chk{display:inline-block;margin:2px 12px 2px 0;white-space:nowrap}
.tip{color:#888;font-size:12px}
input[type=text],textarea{width:100%;box-sizing:border-box;font:inherit}
button{padding:6px 14px;margin-right:8px;cursor:pointer;font:inherit}
.pill{display:inline-block;background:#eef;border-radius:10px;padding:1px 8px;margin:2px}
kbd{background:#eee;border-radius:3px;padding:0 4px}
</style></head><body>
<header>
<b>necessary_domains 标注</b>
<span class="tip">　问自己：<b>答对这道题真正需要哪些学科？</b>（不是"看起来像哪个学科"）</span><br>
<input type="file" id="f" accept=".csv">
<button id="prev">← 上一题</button><button id="next">下一题 →</button>
<span id="pos"></span>
<button id="exp" style="float:right;background:#0a7;color:#fff;border:0">导出 CSV</button>
</header>
<div id="app"></div>
<script>
const TAX=__TAX__;
let rows=[], i=0, state={};
const $=s=>document.querySelector(s);
__JS__
function esc(s){return String(s==null?'':s).replace(/[&<>]/g,m=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[m]));}
function render(){
  const r=rows[i];
  if(!r){ $('#app').innerHTML='<div class="card">先选择 annotate.csv</div>'; return; }
  const st = state[r.qid] || (state[r.qid]={doms:[],conf:'mid',note:'',extra:''});
  let h='<div class="card"><div class="tip">'+esc(r.qid)+' · '+esc(r.source)+' · 表面学科: <b>'+esc(r.surface_domain)+'</b></div>';
  h+='<div class="q">'+esc(r.question)+'</div>';
  h+='<div>标准答案：<span class="gold">'+esc(r.gold)+'</span></div>';
  h+='<div class="tip" style="margin-top:12px">勾选「真正需要」的学科（可多选、可跨门类）：</div>';
  for(const door in TAX){
    h+='<div class="door">'+door+'</div><div>';
    for(const leaf of TAX[door]){
      const on = st.doms.includes(leaf)?' checked':'';
      h+='<label class="chk"><input type="checkbox" data-l="'+esc(leaf)+'"'+on+'>'+esc(leaf)+'</label>';
    }
    h+='</div>';
  }
  h+='<div class="door">其它（手填，分号分隔，可填分类法里没有的）</div><input type="text" id="extra" value="'+esc(st.extra)+'">';
  h+='<div class="door">置信度</div>';
  for(const v of ['high','mid','low']){
    h+='<label class="chk"><input type="radio" name="conf" value="'+v+'"'+(st.conf===v?' checked':'')+'>'+v+'</label>';
  }
  h+='<div class="door">备注</div><textarea id="note" rows="2">'+esc(st.note)+'</textarea>';
  h+='<div style="margin-top:12px">已选：'+(st.doms.map(d=>'<span class="pill">'+esc(d)+'</span>').join('')||'<span class="tip">无</span>')+'</div></div>';
  $('#app').innerHTML=h;
  document.querySelectorAll('input[data-l]').forEach(cb=>cb.onchange=e=>{
    const l=e.target.dataset.l, a=state[r.qid];
    if(e.target.checked){ if(!a.doms.includes(l)) a.doms.push(l); } else { a.doms=a.doms.filter(x=>x!==l); }
    save(); render();
  });
  document.querySelectorAll('input[name=conf]').forEach(rb=>rb.onchange=e=>{state[r.qid].conf=e.target.value;save();});
  $('#extra').onchange=e=>{state[r.qid].extra=e.target.value;save();};
  $('#note').onchange=e=>{state[r.qid].note=e.target.value;save();};
  $('#pos').textContent=' '+esc(r.qid)+'　'+(i+1)+' / '+rows.length+'　已标 '+Object.keys(state).length;
}
function save(){ try{ localStorage.setItem('ann_state', JSON.stringify(state)); }catch(e){} }
function load(){ try{ const s=localStorage.getItem('ann_state'); if(s) state=JSON.parse(s); }catch(e){ state={}; } }
$('#f').onchange=e=>{
  const fr=new FileReader();
  fr.onload=()=>{ rows=parseCSV(fr.result); load(); i=0; render(); if(!rows.length) alert('CSV 解析为空，检查文件'); };
  fr.readAsText(e.target.files[0],'utf-8');
};
$('#next').onclick=()=>{ if(i<rows.length-1){ i++; render(); } };
$('#prev').onclick=()=>{ if(i>0){ i--; render(); } };
document.addEventListener('keydown',e=>{
  if(e.key==='ArrowRight'){ $('#next').click(); }
  if(e.key==='ArrowLeft'){ $('#prev').click(); }
});
$('#exp').onclick=()=>{
  save();
  const H=['qid','source','answer_type','surface_domain','question','gold','necessary_domains','is_hidden','confidence','note'];
  const q=s=>'"'+String(s==null?'':s).replace(/"/g,'""')+'"';
  let out=H.join(',')+'\\n';
  rows.forEach(r=>{
    const st=state[r.qid]||{doms:[],conf:'',note:'',extra:''};
    const doms=[...st.doms];
    if(st.extra) st.extra.split(/[;；]/).forEach(x=>{x=x.trim(); if(x) doms.push(x);});
    const surf=String(r.surface_domain||'').replace(/\\s+/g,'_');
    const hid = doms.length ? (doms.some(d=>d!==surf)?'true':'false') : '';
    out+=[q(r.qid),q(r.source),q(r.answer_type),q(r.surface_domain),q(r.question),q(r.gold),
          q(doms.join(';')),q(hid),q(st.conf),q(st.note)].join(',')+'\\n';
  });
  const b=new Blob([out],{type:'text/csv;charset=utf-8'});
  const a=document.createElement('a');
  a.href=URL.createObjectURL(b); a.download='annotate.done.csv'; a.click();
};
</script></body></html>"""

html = (HTML.replace("__TAX__", json.dumps(tax, ensure_ascii=False))
            .replace("__JS__", JS))
(ANN / "annotator.html").write_text(html, encoding="utf-8")
print(f"annotator.html 重写完成 {len(html)} 字节，含 {len(tax)} 门类 {sum(len(v) for v in tax.values())} 学科")
