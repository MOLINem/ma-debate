"""把 data/raw/ 下 10 个数据集统一成 data/new_pool.jsonl（去重、answer_type 统一）。

用法: python scripts\ingest_new_pool.py
输出: data/new_pool.jsonl   data/new_pool_stats.json
schema: qid, source, question, choices, gold, answer_type, meta
"""
from __future__ import annotations

import csv
import hashlib
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
OUT = ROOT / "data" / "new_pool.jsonl"

LETTERS = "ABCDEFGHIJ"


def njsonl(p):
    out = []
    with p.open(encoding="utf-8", errors="ignore") as f:
        for l in f:
            if l.strip():
                out.append(json.loads(l))
    return out


def boxed(s: str):
    """取最后一个 \\boxed{...}（括号配对）。"""
    i = s.rfind("\\boxed{")
    if i < 0:
        return None
    j = i + len("\\boxed{"); depth = 1
    k = j
    while k < len(s) and depth > 0:
        if s[k] == "{": depth += 1
        elif s[k] == "}": depth -= 1
        k += 1
    return s[j:k - 1].strip() if depth == 0 else None


def is_num(g):
    s = str(g).strip().replace(",", "").replace("%", "")
    return bool(re.fullmatch(r"[-+]?\d+(\.\d+)?([eE][-+]?\d+)?", s)) or \
           bool(re.fullmatch(r"[-+]?\d+\s*/\s*[-+]?\d+", s))


def rotate_options(opts, rot):
    """把正确项（首位）左旋 rot 位，返回 (新选项, 正确字母)。"""
    n = len(opts)
    rot = rot % n
    new = list(opts[rot:]) + list(opts[:rot])
    return new, LETTERS[(n - rot) % n]


def mk(source, qid, question, choices, gold, answer_type, meta=None):
    return {"qid": f"new:{source}:{qid}", "source": source, "question": question,
            "choices": choices or [], "gold": str(gold), "answer_type": answer_type,
            "meta": meta or {}}


def parse_math(rows):
    out = []
    for i, r in enumerate(rows):
        sol = r.get("solution") or ""
        g = boxed(sol)
        if g is None:
            continue
        out.append(mk("math", r.get("unique_id") or i, r.get("problem", ""), [], g,
                      "numeric" if is_num(g) else "symbolic",
                      {"subject": r.get("subject"), "level": r.get("level")}))
    return out


def parse_gpqa():
    out = []
    p = RAW / "gpqa" / "gpqa_main.csv"
    with p.open(encoding="utf-8", errors="ignore", newline="") as f:
        for i, r in enumerate(csv.DictReader(f)):
            q = (r.get("Question") or "").strip()
            cor = (r.get("Correct Answer") or "").strip()
            opts = [cor] + [(r.get(f"Incorrect Answer {k}") or "").strip() for k in (1, 2, 3)]
            if not q or not cor:
                continue
            # 固定顺序：正确答案放 A 的话有位置偏；用 hash 定一个轮换
            rot = int(hashlib.sha1(q.encode("utf-8")).hexdigest(), 16) % 4
            opts, gold_letter = rotate_options(opts, rot)
            out.append(mk("gpqa", i, q, opts, gold_letter,
                          "choice", {"domain": r.get("High-level domain")}))
    return out


def parse_gsm8k():
    out = []
    for i, r in enumerate(njsonl(RAW / "gsm8k" / "test.jsonl")):
        a = r.get("answer", "")
        g = a.split("####")[-1].strip() if "####" in a else a.strip()
        out.append(mk("gsm8k", i, r.get("question", ""), [], g, "numeric", {}))
    return out


def parse_logiqa():
    out = []
    for tag, fn in (("en", "Test.txt"), ("zh", "zh_test.txt")):
        p = RAW / "LogiQA" / fn
        lines = p.read_text(encoding="utf-8", errors="ignore").splitlines()
        # 8 行一条: '', label, passage, question, A..., B..., C..., D...
        for s in range(0, len(lines) - 7, 8):
            blk = lines[s:s + 8]
            lab = blk[1].strip().lower()
            if lab not in ("a", "b", "c", "d"):
                continue
            passage = blk[2].strip(); question = blk[3].strip()
            opts = []
            for k in range(4):
                o = blk[4 + k].strip()
                o = re.sub(r"^[A-DＡ-Ｄ][\.、．:：\s]*", "", o).strip()
                opts.append(o)
            q = (passage + "\n" + question).strip()
            out.append(mk(f"logiqa-{tag}", f"{s//8}", q, opts, lab.upper(), "choice", {}))
    return out


def parse_agieval():
    out = []
    for f in sorted((RAW / "AGIEval").rglob("*.jsonl")):
        name = f.stem
        for i, r in enumerate(njsonl(f)):
            q = r.get("question") or ""
            passage = r.get("passage")
            if passage:
                q = str(passage) + "\n" + q
            opts = r.get("options") or []
            opts = [re.sub(r"^\s*[（(]?[A-Ea-e][)）.、]\s*", "", str(o)).strip() for o in opts]
            lab = r.get("label")
            ans = r.get("answer")
            if opts and lab:
                if isinstance(lab, (list, tuple)):
                    g = "".join(sorted(str(x).strip().upper()[:1] for x in lab))
                    at = "choice_multi"
                else:
                    g = str(lab).strip().upper()[:1]
                    at = "choice"
                if any(c not in LETTERS[:len(opts)] for c in g):
                    continue
                out.append(mk("agieval", f"{name}:{i}", q, opts, g, at, {"file": name}))
            elif ans is not None and str(ans).strip():
                out.append(mk("agieval", f"{name}:{i}", q, [], str(ans).strip(), "text", {"file": name}))
            else:
                continue
    return out


def parse_bbh():
    out = []
    for f in sorted((RAW / "BBH" / "data").glob("*.json")):
        j = json.loads(f.read_text(encoding="utf-8", errors="ignore"))
        for i, ex in enumerate(j.get("examples", [])):
            q = (ex.get("input") or "").strip(); g = (ex.get("target") or "").strip()
            if not q:
                continue
            out.append(mk("bbh", f"{f.stem}:{i}", q, [], g, "text", {"task": f.stem}))
    return out


def parse_olympiad():
    out = []
    for f in sorted((RAW / "OlympiadBench").glob("*.json")):
        j = json.loads(f.read_text(encoding="utf-8", errors="ignore"))
        for i, r in enumerate(j):
            fa = r.get("final_answer")
            if isinstance(fa, list):
                g = fa[0] if fa else ""
            else:
                g = str(fa or "")
            g = str(g).strip().strip("'\"[]")
            if not g:
                continue
            out.append(mk("olympiadbench", r.get("id", i), r.get("question", ""), [], g,
                          "numeric" if is_num(g) else "symbolic",
                          {"lang": r.get("language"), "subject": r.get("subject"),
                           "type": r.get("question_type"), "difficulty": r.get("difficulty")}))
    return out


def parse_cmmlu():
    out = []
    for sub in ("test", "dev"):
        d = RAW / "cmmlu" / sub
        if not d.exists():
            continue
        for f in sorted(d.glob("*.csv")):
            with f.open(encoding="utf-8", errors="ignore", newline="") as fh:
                for i, r in enumerate(csv.DictReader(fh)):
                    q = (r.get("Question") or "").strip()
                    opts = [str(r.get(k) or "").strip() for k in ("A", "B", "C", "D")]
                    g = (r.get("Answer") or "").strip().upper()[:1]
                    if not q or g not in "ABCD":
                        continue
                    out.append(mk("cmmlu", f"{sub}:{f.stem}:{i}", q, opts, g, "choice", {"subject": f.stem}))
    return out


def parse_mmlupro():
    import pandas as pd
    out = []
    for sub in ("test", "validation"):
        fs = list((RAW / "mmlu_pro").glob(f"{sub}-*.parquet"))
        if not fs:
            continue
        df = pd.read_parquet(fs[0])
        for i, r in df.iterrows():
            opts = [str(x) for x in list(r["options"])]
            g = str(r.get("answer") or "").strip().upper()[:1]
            if not opts or g not in LETTERS[:len(opts)]:
                continue
            out.append(mk("mmlupro", f"{sub}:{r.get('question_id', i)}", str(r.get("question") or ""),
                          opts, g, "choice", {"category": r.get("category"), "src": r.get("src")}))
    return out


def parse_aime():
    out = []
    for i, r in enumerate(njsonl(RAW / "aime" / "aime.jsonl")):
        q = (r.get("origin_prompt") or "").strip()
        g = str(r.get("gold_answer") or "").strip()
        out.append(mk("aime", f"{r.get('source','aime')}:{r.get('index', i)}", q, [], g, "numeric", {}))
    return out


def _norm_q(s):
    return re.sub(r"\s+", " ", str(s or "")).strip().lower()


def main():
    parsers = {
        "math": lambda: parse_math(njsonl(RAW / "math" / "test.jsonl")),
        "gpqa": parse_gpqa, "gsm8k": parse_gsm8k, "logiqa": parse_logiqa,
        "agieval": parse_agieval, "bbh": parse_bbh, "olympiadbench": parse_olympiad,
        "cmmlu": parse_cmmlu, "mmlupro": parse_mmlupro, "aime": parse_aime,
    }
    all_rows = []
    per = {}
    for name, fn in parsers.items():
        try:
            rows = fn()
        except Exception as e:
            print("ERR", name, type(e).__name__, e); rows = []
        per[name] = len(rows)
        print(f"{name:14s} {len(rows):6d}")
        all_rows.extend(rows)

    # 去重：_norm_q(question) + '|' + _norm_q(sorted(choices))
    seen = {}
    uniq = []
    for r in all_rows:
        h = hashlib.sha1((_norm_q(r["question"]) + "|" + _norm_q("||".join(sorted(r["choices"])))).encode("utf-8")).hexdigest()
        if h in seen:
            continue
        seen[h] = r["qid"]; uniq.append(r)

    with OUT.open("w", encoding="utf-8") as f:
        for r in uniq:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    stats = {"total_raw": len(all_rows), "total_unique": len(uniq),
             "per_source_raw": per,
             "per_source_unique": dict(Counter(r["source"] for r in uniq)),
             "by_answer_type": dict(Counter(r["answer_type"] for r in uniq)),
             "by_source_xtype": {f"{s}|{t}": n for (s, t), n in
                                 sorted(Counter((r["source"], r["answer_type"]) for r in uniq).items())}}
    (ROOT / "data" / "new_pool_stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=1), encoding="utf-8")
    print("unique", len(uniq), "->", OUT)
    print("by type", stats["by_answer_type"])
    print(json.dumps(stats["by_source_xtype"], ensure_ascii=False))


if __name__ == "__main__":
    main()