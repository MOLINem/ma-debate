"""生成「手动输入包」：题面 + JSON 要求，按题分块，可直接粘贴；附填空模板。

用法：
  python scripts\make_manual_pack.py                       # 默认取 35b 那批 30 题（三者交集）
  python scripts\make_manual_pack.py --qids-from runs\probe35b_baseline\results.jsonl
  python scripts\make_manual_pack.py --set data/sets/arm600.json   # 全量 600
输出：
  runs\probe_tianxi\manual_pack.md   题包（一题一块，复制粘贴）
  runs\probe_tianxi\manual_template.csv  填空模板（qid,answer,reason,confidence）
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.probe import PROBE_JSON_HINT
from core.prompt import render_question


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--qids-from", default="runs/probe35b_baseline/results.jsonl")
    ap.add_argument("--set", dest="set_path", default="")
    ap.add_argument("--outdir", default="runs/probe_tianxi")
    a = ap.parse_args()

    rows = {json.loads(l)["qid"]: json.loads(l)
            for l in (ROOT / "data" / "questions.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()}
    if a.set_path:
        qids = json.loads((ROOT / a.set_path).read_text(encoding="utf-8"))["qids"]
    else:
        src = ROOT / a.qids_from
        qids = [json.loads(l)["qid"] for l in src.read_text(encoding="utf-8").splitlines() if l.strip()]

    outdir = ROOT / a.outdir
    outdir.mkdir(parents=True, exist_ok=True)
    pack = outdir / "manual_pack.md"
    tpl = outdir / "manual_template.csv"

    with pack.open("w", encoding="utf-8") as f:
        f.write("# 手动输入包（异质云AI/35B 等无 API 的档）\n")
        f.write("# 用法：每题一段，整段复制进对话框；只取它回的 JSON 填进 manual_template.csv\n")
        f.write("# 每题要求：只回一个 JSON 对象 {\"answer\":..., \"reason\":\"<=120字\", \"confidence\":\"high|medium|low\"}\n\n")
        for i, qid in enumerate(qids, 1):
            g = rows.get(qid)
            if not g:
                continue
            spec = {"answer": "（选择/数值/表达式，按题面要求）", "reason": "（<=120字）", "confidence": "high|medium|low"}
            f.write(f"## 第 {i} 题  qid={qid}\n\n")
            f.write(render_question(g) + "\n\n")
            f.write("【要求】只输出一个 JSON 对象，不要任何其它文字：\n")
            f.write(json.dumps(spec, ensure_ascii=False) + "\n\n---\n\n")

    with tpl.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["qid", "answer", "reason", "confidence"])
        for q in qids:
            if q in rows:
                w.writerow([q, "", "", ""])

    print("qids:", len(qids))
    print("pack    ->", pack)
    print("template->", tpl)


if __name__ == "__main__":
    main()