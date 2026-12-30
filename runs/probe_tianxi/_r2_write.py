import json,sys,os
fn='_r2_answers.json'
data=json.load(open(fn,encoding='utf-8')) if os.path.exists(fn) else {}
rows=json.loads(sys.argv[1])
for r in rows:
    data[r[0]]={'answer':r[1],'reason':r[2],'confidence':r[3]}
json.dump(data,open(fn,'w',encoding='utf-8'),ensure_ascii=False,indent=0)
print(len(data))
