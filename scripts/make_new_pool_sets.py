"""从 data/new_pool.jsonl 抽 5000–6000 题：按 source 配额、去重（对旧池）、确定性打乱选项、切三份。

用法：
  python scripts\make_new_pool_sets.py --dry-run
  python scripts\make_new_pool_sets.py                # 写 data/sets/new_pool_*.jsonl / .json

产出：
  data/sets/new_pool_5600.jsonl   抽样全量（每行含 qid/source/question/choices/gold/answer_type/meta/split）
  data/sets/newpool_a.json {}     三份 qid 列表（A 主用 / B 复验 / C 封存）
  data/sets/newpool_b.json
  data/sets/newpool_c.json
规则：
  - 排除 answer_type=choice_multi（现有 judge 不支持多选）
  - 与旧池 data/questions.jsonl 按「归一化题干」去重
  - choice 题：对选项做确定性置换（按 qid 的 sha 作种子），gold 字母随之重算
  - 三份切分：60% / 20% / 20%（随机种子固定）
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NEW = ROOT / "data" / "new_pool.jsonl"
OLD = ROOT / "data" / "questions.jsonl"
OUTDIR = ROOT / "data" / "sets"

LETTERS = "ABCDEFGHIJ"

# 每个 source 的抽样配额（合计 5630）
QUOTA = {
    "mmlupro": 1500, "cmmlu": 1500, "math": 800, "olympiadbench": 500,
    "bbh": 400, "agieval": 400, "gpqa": 300, "gsm8k": 100,
    "logiqa-en": 50, "logiqa-zh": 50, "aime": 30,
}


def _norm_q(s):
    return re.sub(r"\s+", " ", str(s or "")).strip().lower()


def jl(p):
    # 注意：不能 str.splitlines()——题干里可能有 U+2028/U+2029 等，splitlines 会把一行切断
    out = []
    for l in p.read_text(encoding="utf-8").split("\n"):
        l = l.strip("\r\n")
        if l.strip():
            out.append(json.loads(l))
    return out


def qkey(qid):
    return int(hashlib.sha1(qid.encode("utf-8")).hexdigest(), 16)


def shuffle_choice(r, seed=20261231):
    """确定性打乱 choices；gold 字母重算。"""
    ch = list(r.get("choices") or [])
    if not ch or r.get("answer_type") != "choice":
        return r
    g = str(r.get("gold") or "").strip().upper()[:1]
    if g not in LETTERS[:len(ch)]:
        return r
    gi = LETTERS.index(g)
    rnd = random.Random((qkey(r["qid"]) ^ seed) & 0xFFFFFFFF)
    order = list(range(len(ch)))
    rnd.shuffle(order)
    new_ch = [ch[i] for i in order]
    new_gi = order.index(gi)
    r2 = dict(r); r2["choices"] = new_ch; r2["gold"] = LETTERS[new_gi]
    return r2


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    new = jl(NEW)
    old_norm = {_norm_q(r.get("question")) for r in jl(OLD)}
    # 过滤
    pool = [r for r in new if r.get("answer_type") != "choice_multi"]
    pool2 = [r for r in pool if _norm_q(r.get("question")) not in old_norm]
    print(f"new_pool {len(new)} | drop choice_multi {len(new)-len(pool)} | drop overlap old {len(pool)-len(pool2)} | usable {len(pool2)}")
    by = defaultdict(list)
    for r in pool2:
        by[r["source"]].append(r)

    sampled = []
    for src, n in QUOTA.items():
        rows = by.get(src, [])
        if len(rows) < n:
            print(f"  WARN {src}: want {n} have {len(rows)}")
            n = len(rows)
        # 按 answer_type 分层抽样：轮流取各 type，尽量保持比例
        rnd = random.Random(20261231 + hash(src) % 1000)
        buckets = defaultdict(list)
        for r in rows:
            buckets[r.get("answer_type")].append(r)
        for b in buckets.values():
            rnd.shuffle(b)
        picked = []
        bu = {k: list(v) for k, v in buckets.items()}
        while len(picked) < n and any(bu.values()):
            for k in sorted(bu):
                if not bu[k] or len(picked) >= n:
                    continue
                picked.append(bu[k].pop())
        sampled.extend(picked)
        print(f"  {src:14s} want {n:5d} picked {len(picked):5d} types {dict(Counter(r['answer_type'] for r in picked))}")

    # 选项统一打乱
    sampled = [shuffle_choice(r) for r in sampled]

    # 三份切分
    rnd = random.Random(20261231)
    idx = list(range(len(sampled))); rnd.shuffle(idx)
    n = len(sampled); nA = int(round(n * 0.6)); nB = int(round(n * 0.2))
    splits = {}
    for k, i in enumerate(idx):
        splits[sampled[i]["qid"]] = "a" if k < nA else ("b" if k < nA + nB else "c")
    for r in sampled:
        r["split"] = splits[r["qid"]]

    print("total", n, Counter(r["split"] for r in sampled))
    print("by type", Counter(r["answer_type"] for r in sampled))
    if a.dry_run:
        return

    OUTDIR.mkdir(parents=True, exist_ok=True)
    outp = OUTDIR / "new_pool_5600.jsonl"
    with outp.open("w", encoding="utf-8") as f:
        for r in sampled:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    for s in ("a", "b", "c"):
        q = sorted(r["qid"] for r in sampled if r["split"] == s)
        (OUTDIR / f"newpool_{s}.json").write_text(
            json.dumps({"split": s, "n": len(q), "qids": q}, ensure_ascii=False, indent=1), encoding="utf-8")
    print("saved ->", outp)


if __name__ == "__main__":
    main()