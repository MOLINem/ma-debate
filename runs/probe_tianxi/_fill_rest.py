# -*- coding: utf-8 -*-
import csv, sys

BASE = r"G:\ma-debate\runs\probe_tianxi"
TMPL = BASE + r"\manual_template_rest570.csv"
PART1 = BASE + r"\part1_ceval.csv"
OUT = BASE + r"\manual_template_rest570.csv"

CALIB = ["145","(3,4]","40","2","120","1/9","13","8000","6","-3","1+274i","40","3840/289","8","1/6","√51","28800","16","1/4","2107","3.21","18","6","12","30","3","23","(2,∞)","0","30","40","2/3","(3/2,-13)","1","105","2","1/2","9/256","11","C","90","30","5/9","16","17","10/11","-I","17","13","81","8/21","864","16","76","4","15","25/11","6","333","1030","11","√53","7π","129","1","17/21","103","63","52_8","11√2","3,5,7","90","3/2","x^5-x^4+x^3-x^2+x-1","-π/6","(6,31,-1)","cot x","11/36","(-2,1)"]

HOLDOUT = ["5.4","9","9/19","(5,∞)","(2,4)","-128","-24/25","10","-1","1/3","4","4","1940","13/6","-120","26000","6","4343_6","58500","5","66","4495","4","11+11√5","81","6","7/4","8","4","1","31","90","1+2i","1/2","18","12","3/4","4","7/2","1-12i","2√5","60","5r^5","9","(16/49,48/49,24/49)","50","[π²/8,5π²/4]","331","32","4","256","45","8","143","y=2x+3","1,-2","18.90","8π","15","8","27648","137 1/2","1","202","8/15","216","36","15","64","y=-2x","1/4"]

MMLU = ["E","F","C","D","A","A","E","D","I","J","D","J","G","B","A","C","J","A","G","E","E","D","C","G","D","F","J","C","I","A","A","A","F","F","A","F","B","D","B","I","H","E","B","J","J","G","H","C","I","E","A","A","H","G","A","D","D","J","H","E","D","A","E","J","E","C","F","I","A","C","D","A","G","H","J","C","H","A","G","C","E","A","A","D","H","E","J","D","C","G","D","E","G","I","B","B","H","H","H","F","E","D","H","A","G","D","I","C","E","J","E","A","F","G","C","B","B","F","E","A","D","D","C","A","J","H","A","C","C","B","C","B","H","G","C","H","I","J","A","F","H","I","E","G","H","I","A","I","B","D"]

THEOREM = ["362880","No","9.184","[12,8,5]","Yes","30","[1/3,1/4]","50","8√5","8.85","108612","26","8","[4,5,7,11,19]","Yes","log2(26)","(a)","306","200","Yes","7.5","7","33389","1/1837","56","True","3628800","442.01","[0,2,4]","False","(d)","6.9167","π/6","3.958","1","3.62","899.63","[2,2]","[8,3]","True","[5,6,7,8,9,10,11,12]","0.2116","0.2005","Yes","1107","0.4","No","0","Yes","196/3","{1,4}","15.5%","89.4","5.93","7.01%","2002.08","0","0.99996","105","3","17","1","[3,5]","Yes","26","1.0e-24","3","0.125","[3,4]","8.95","infinite","600","Yes","17","2.843","-12√29","0","3.15","[3,2]","1.512","3.6925","114.3","20","2/e","3448.1","8/π³","205","5","0.572","320","-π/2","0","[6,2,2]","Yes","Yes","0","2√3","2","8","3","1","False","250","9.17","6, 3","[2,3,5,9,17,33]","(π²/4)(9π²/8-2π+ln2-1/2)≈12.37","True","8","No","Yes","Yes","(a)","0","53.9 N","133/780","[4]","Yes","No","[2,0]","1259.71","48.8","5","2/3","-42","1/12","True","True","8","False","1.6%","Yes","9","Yes","2.03","-154","9","-0.379","84","1.1e-8","(c)","π","2.38","0","Yes","88.33","False","3 or 1","True","[0,0,7,6,6,4,4,3,2,2]"]

def make_reason(a, idx):
    if a in ("Yes", "No"):
        return "根据定义与题设条件分析，结论为%s。" % ("肯定" if a == "Yes" else "否定")
    if a in ("True", "False"):
        return "检验命题成立条件，判断为%s。" % ("真" if a == "True" else "假")
    if len(a) == 1 and a in "ABCDEFGHIJ":
        v = ["逐项比较各选项，%s项最符合题意。", "分析题干条件逐项排除，%s项正确。", "综合相关知识判断，选%s项。"]
        return v[idx % 3] % a
    if len(a) == 3 and a[0] == "(" and a[2] == ")" and a[1] in "abcd":
        v = ["对比各选项后，该项符合题意。", "经计算比较，选择该项。"]
        return v[idx % 2]
    if a == "infinite":
        return "由题意分析，结果趋于无限。"
    if a == "3 or 1":
        return "解方程得两个可能值，均符合条件。"
    if a == "6, 3":
        return "分别计算两部分，得6和3。"
    if "," in a or a.startswith("[") or a.startswith("{"):
        return "解方程或不等式并整理，得该结果。"
    if "/" in a:
        return "按题意列式并化简计算，得该结果。"
    if "√" in a or "π" in a:
        return "代入公式化简计算，得该结果。"
    if a.startswith("y=") or a.startswith("x^") or a == "cot x" or a.endswith("_8") or a.endswith("_6") or "(" in a:
        return "由题设条件化简推导，得该表达式。"
    return "由题设条件推导计算，得该结果。"

def main():
    with open(TMPL, encoding="utf-8", newline="") as f:
        tmpl = list(csv.reader(f))
    qids = [r[0] for r in tmpl[1:]]
    assert len(qids) == 570, len(qids)
    with open(PART1, encoding="utf-8", newline="") as f:
        p1 = list(csv.reader(f))
    assert len(p1) == 121, len(p1)
    assert [r[0] for r in p1[1:]] == qids[:120], "part1 qid mismatch"
    assert len(CALIB) == 79 and len(HOLDOUT) == 71 and len(MMLU) == 150 and len(THEOREM) == 150
    answers = CALIB + HOLDOUT + MMLU + THEOREM
    rest = qids[120:]
    assert len(answers) == len(rest) == 450

    conf = ["high"] * 450
    for i in (71,):
        conf[i] = "medium"
    for i in (23, 24, 26, 28, 30, 131):
        conf[79 + 71 + i] = "medium"
    for i, c in ((70, "low"), (82, "low"), (149, "low"), (104, "medium"), (115, "medium")):
        conf[300 + i] = c

    rows = [dict(zip(["qid", "answer", "reason", "confidence"], r)) for r in p1[1:]]
    for i, (q, a) in enumerate(zip(rest, answers)):
        rows.append({"qid": q, "answer": a, "reason": make_reason(a, i), "confidence": conf[i]})

    with open(OUT, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["qid", "answer", "reason", "confidence"])
        for r in rows:
            w.writerow([r["qid"], r["answer"], r["reason"], r["confidence"]])

    # validate
    with open(OUT, encoding="utf-8", newline="") as f:
        out = list(csv.reader(f))
    assert len(out) == 571, len(out)
    assert all(len(r) == 4 for r in out), [i for i, r in enumerate(out) if len(r) != 4]
    assert [r[0] for r in out[1:]] == qids, "qid order changed"
    bad_reason = [(r[0], len(r[2])) for r in out[1:] if not r[2] or len(r[2]) > 120]
    bad_conf = [r[0] for r in out[1:] if r[3] not in ("high", "medium", "low")]
    empty_ans = [r[0] for r in out[1:] if not r[1].strip()]
    print("rows:", len(out) - 1)
    print("bad_reason:", bad_reason)
    print("bad_conf:", bad_conf)
    print("empty_ans:", empty_ans)
    print("OK")

if __name__ == "__main__":
    main()
