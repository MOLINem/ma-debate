"""抽 600 主 / 400 复现 / 封存（PREREG §3）。

口径：
- 「用过」= 出现在 runs/**/*.jsonl 的任何记录里的 qid（任一 run 碰过就算用过）
- 未用过池 → 每个 source 抽 150（层内按 answer_type 自然比例，最大余数法）
- 余下的 shuffle 后 400 复现 / 其余封存
- seed 冻结；qids_sha256 = sha256("\n".join(qids))；逐类实际 n 写进文件
"""
from __future__ import annotations

import collections
import hashlib
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

SEED = 20261228
SOURCES = ["ceval", "theoremqa", "mmlupro", "math500"]
N_MAIN = 150          # 每源
N_REP = 400


def load_questions(path: Path) -> list:
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


def used_qids(runs_dir: Path) -> set:
    used = set()
    for p in runs_dir.glob("**/*.jsonl"):
        try:
            for line in p.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if not line.startswith("{"):
                    continue
                try:
                    d = json.loads(line)
                except Exception:
                    continue
                if isinstance(d, dict) and d.get("qid"):
                    used.add(str(d["qid"]))
        except Exception:
            continue
    return used


def _largest_remainder(counts: dict, total: int) -> dict:
    """按比例分配 total 个名额（最大余数法）。"""
    s = sum(counts.values())
    if s == 0:
        return {}
    raw = {k: total * v / s for k, v in counts.items()}
    base = {k: int(v) for k, v in raw.items()}
    rem = total - sum(base.values())
    order = sorted(raw, key=lambda k: (-(raw[k] - base[k]), k))
    for k in order[:rem]:
        base[k] += 1
    return base


def sha(qids: list) -> str:
    return hashlib.sha256("\n".join(sorted(qids)).encode("utf-8")).hexdigest()


def main():
    rng = random.Random(SEED)
    rows = load_questions(ROOT / "data" / "questions.jsonl")
    used = used_qids(ROOT / "runs")
    unused = sorted([r for r in rows if r["qid"] not in used], key=lambda r: r["qid"])

    main_qids, taken = [], set()
    for src in SOURCES:
        pool = [r for r in unused if r["source"] == src]
        by_type = collections.defaultdict(list)
        for r in pool:
            by_type[r["answer_type"]].append(r)
        alloc = _largest_remainder({k: len(v) for k, v in by_type.items()}, N_MAIN)
        for at in sorted(by_type):
            cand = sorted(by_type[at], key=lambda r: r["qid"])
            rng.shuffle(cand)
            take = cand[:alloc.get(at, 0)]
            main_qids.extend(r["qid"] for r in take)
            taken.update(r["qid"] for r in take)

    rest = [r["qid"] for r in unused if r["qid"] not in taken]
    rng.shuffle(rest)
    rep_qids = rest[:N_REP]
    sealed_qids = rest[N_REP:]

    idx = {r["qid"]: r for r in rows}

    def comp(qids):
        c = collections.Counter((idx[q]["source"], idx[q]["answer_type"]) for q in qids)
        return {f"{k[0]}|{k[1]}": v for k, v in sorted(c.items())}

    out = ROOT / "data" / "sets"
    out.mkdir(parents=True, exist_ok=True)
    for name, qids in (("arm600", main_qids), ("rep400", rep_qids), ("sealed", sealed_qids)):
        obj = {"name": name, "seed": SEED, "n": len(qids),
               "qids": sorted(qids), "qids_sha256": sha(qids),
               "composition": comp(qids),
               "note": "未用过池 = questions.jsonl 里不出现在 runs/**/*.jsonl 任何 qid 的题"}
        (out / f"{name}.json").write_text(json.dumps(obj, ensure_ascii=False, indent=1),
                                          encoding="utf-8")
        print(name, len(qids), obj["qids_sha256"][:16])
    print("unused pool", len(unused), "sources", dict(collections.Counter(r["source"] for r in unused)))
    print("main comp", comp(main_qids))


if __name__ == "__main__":
    main()