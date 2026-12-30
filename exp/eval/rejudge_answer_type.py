"""修 answer_type：answer_type=choice 但没有 choices（theoremqa 的 True/False 题）→ text，
并用已存的答案离线重判（C1/C2/4b/35b/异质云AI），不调用任何模型。

用法：
  python exp/eval/rejudge_answer_type.py            # 只重判+报告
  python exp/eval/rejudge_answer_type.py --write    # 同时把 data/questions.jsonl 的 answer_type 改掉
输出：runs/analysis/answer_type_fix.json
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from core.boolean import canon_bool
from core.judge import judge


def jl(p):
    p = Path(p)
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()] if p.exists() else []


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", dest="set_path", default="data/sets/arm600.json")
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--out", default="runs/analysis/answer_type_fix.json")
    a = ap.parse_args()

    bank_path = ROOT / "data" / "questions.jsonl"
    bank = {r["qid"]: r for r in jl(bank_path)}
    qids = json.loads((ROOT / a.set_path).read_text(encoding="utf-8"))["qids"]
    bad = [q for q in qids if bank[q].get("answer_type") == "choice" and not (bank[q].get("choices") or [])]
    print("anomalous (choice without choices):", len(bad))

    def fixed_at(q):
        return "text" if q in bad else bank[q].get("answer_type")

    def pred_norm(q, pred):
        if str(bank[q].get("gold")).strip() in ("True", "False"):
            return canon_bool(pred) or pred
        return pred

    tiers = {
        "c1": ("runs/arm600-c1-k8/questions.jsonl", "final_answer", "correct"),
        "c2": ("runs/arm600-c2-k8/questions.jsonl", "final_answer", "correct"),
        "4b": ("runs/probe4b_baseline/results.jsonl", "norm_answer", "correct"),
        "35b": ("runs/probe35b_baseline/results.jsonl", "norm_answer", "correct"),
        "tianxi": ("runs/probe_tianxi/results.jsonl", "norm_answer", "correct"),
    }
    rep = {"anomalous_n": len(bad), "qids": bad, "tiers": {}}
    for name, (path, pred_key, cor_key) in tiers.items():
        rows = {d["qid"]: d for d in jl(ROOT / path)}
        sub = [q for q in bad if q in rows]
        before_ok = sum(1 for q in sub if rows[q].get(cor_key) is True)
        before_none = sum(1 for q in sub if rows[q].get(cor_key) is None)
        after_ok = 0; changed = []
        for q in sub:
            at = fixed_at(q); g = bank[q]
            nc = len(g.get("choices") or []) or None
            pred = pred_norm(q, rows[q].get(pred_key))
            c, reason = judge(pred, g.get("gold"), answer_type=at, n_choices=nc)
            if c is True:
                after_ok += 1
            old = rows[q].get(cor_key)
            if (c is True) != (old is True):
                changed.append({"qid": q, "old": old, "new": c, "pred": pred, "reason": reason})
        rep["tiers"][name] = {"n": len(sub), "before_ok": before_ok, "before_none": before_none,
                              "after_ok": after_ok, "changed": changed}
        print(f"{name}: n={len(sub)} ok {before_ok}->{after_ok} (none {before_none})")
        if a.write and sub:
            fp = ROOT / path
            news = []
            for l in fp.read_text(encoding="utf-8").splitlines():
                if l.strip():
                    d = json.loads(l)
                    if d["qid"] in set(sub):
                        g = bank[d["qid"]]
                        nc = len(g.get("choices") or []) or None
                        pred = pred_norm(d["qid"], d.get(pred_key))
                        c, reason = judge(pred, g.get("gold"), answer_type=fixed_at(d["qid"]), n_choices=nc)
                        d[cor_key] = c
                        d["reason"] = reason
                        d["answer_type"] = fixed_at(d["qid"])
                        l = json.dumps(d, ensure_ascii=False)
                news.append(l)
            fp.write_text("\n".join(news) + "\n", encoding="utf-8")
            print("  patched", fp)

    out = ROOT / a.out
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
    print("saved ->", out)

    if a.write and bad:
        lines = bank_path.read_text(encoding="utf-8").splitlines()
        new = []
        for l in lines:
            if l.strip():
                d = json.loads(l)
                if d["qid"] in set(bad):
                    d["answer_type"] = "text"
                    l = json.dumps(d, ensure_ascii=False)
            new.append(l)
        bank_path.write_text("\n".join(new) + "\n", encoding="utf-8")
        print("patched answer_type in", bank_path)


if __name__ == "__main__":
    main()