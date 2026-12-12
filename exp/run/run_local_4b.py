# -*- coding: utf-8 -*-
"""本地 4B 试点运行器（单臂、单 round，与既有臂不混算）。

用法：
    MODEL_ID=[LOCAL_4B_MODEL] BASE_URL=[LOCAL_OPENAI_COMPATIBLE_ENDPOINT] \
    OPENAI_API_KEY=... python exp/run/run_local_4b.py --questions Q.json --out runs/local4b

边界：不重改 gold/key；三份独立运行同一 prompt；主判分按各题声明政策，
legacy RTOL 只作诊断；失败样本记运行失败、判定保持 None；描述性试点，不作显著性结论。
"""
import argparse, hashlib, json, os, pathlib, re, sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from core.openai_compat import AdapterError, complete          # noqa: E402
from core.judge import judge_majority                           # noqa: E402
from exp.eval.key_schema import score_with_policy               # noqa: E402

PROMPT = ("解答下面的题目。先写推导过程，最后单独一行输出一个 JSON 对象，"
          '形如 {{"work": "推导摘要", "final_answer": "最终答案"}}，不要加代码块标记。\n\n题目：{q}')


def sha(p):
    return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()


def extract_json(text):
    """最后一个 {...} 块；缺失或损坏返回 None（不猜）。"""
    blocks = re.findall(r"\{.*?\}", text, re.S)
    for b in reversed(blocks):
        try:
            d = json.loads(b)
            if isinstance(d, dict) and "final_answer" in d:
                return {"work": str(d.get("work", "")), "final_answer": str(d["final_answer"])}
        except json.JSONDecodeError:
            continue
    return None


def check_invariants(records, runs, n_questions=1):
    """报告不变式：条数、三类和、请求数。违反即抛错，不静默出报告。"""
    n_valid = sum(1 for x in records if x["stage"] == "ok")
    n_parse = sum(1 for x in records if x["stage"] == "parse_fail")
    n_run = sum(1 for x in records if x["stage"].startswith("run_fail"))
    expected = runs * n_questions
    assert len(records) == expected, (len(records), expected)
    assert n_valid + n_parse + n_run == expected, (n_valid, n_parse, n_run, expected)
    requests = sum(int(x.get("attempts") or 0) for x in records)
    covered = sorted({x["stage"] for x in records})
    return dict(n_valid=n_valid, n_parse_fail=n_parse, n_run_fail=n_run,
                requests=requests, covered_scenarios=covered)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--questions", required=True)
    ap.add_argument("--key", default=None)
    ap.add_argument("--out", default="runs/local4b")
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--model", default=None)
    ap.add_argument("--base-url", default=None)
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--timeout", type=float, default=None)
    ap.add_argument("--max-tokens", type=int, default=2048)
    a = ap.parse_args()

    qs = json.loads(pathlib.Path(a.questions).read_text(encoding="utf-8"))
    key = json.loads(pathlib.Path(a.key).read_text(encoding="utf-8")) if a.key else {}
    out = pathlib.Path(a.out)
    out.mkdir(parents=True, exist_ok=True)

    records, failures, parse_fails = [], 0, 0
    for rid in range(a.runs):
        for qid, q in qs.items():
            entry = {"qid": qid, "run": rid, "stage": "ok"}
            try:
                c = complete([{"role": "user", "content": PROMPT.format(q=q["question"])}],
                             model=a.model, base_url=a.base_url, seed=a.seed,
                             timeout=a.timeout, max_tokens=a.max_tokens)
                entry.update(c.to_dict())
                parsed = extract_json(c.raw_text)
                if parsed is None:
                    parse_fails += 1
                    entry.update(stage="parse_fail", work=None, final_answer=None)
                else:
                    entry.update(parsed)
            except AdapterError as e:
                failures += 1
                entry.update(stage=f"run_fail:{e.kind}", work=None, final_answer=None,
                             attempts=e.attempts, status=e.status)
            records.append(entry)

    # 判分：每题按声明政策（主），legacy 只诊断；失败样本 final_answer=None -> None
    scored = {}
    for qid, q in qs.items():
        vals = [r.get("final_answer") for r in records if r["qid"] == qid]
        k = key.get(qid) or {}
        gold, spec = k.get("gold"), k.get("expected_precision") or q.get("expected_precision")
        row = {"answers": vals}
        if gold is None:
            row["note"] = "题库无 gold，未判分"
        else:
            for pol in ("exact_keys", "complete_link"):
                if spec:
                    rep_ok = [score_with_policy(v, gold, k)[0] for v in vals]
                    row[f"per_arm_{pol}"] = rep_ok
                v, ok, rs = judge_majority(
                    vals, gold,
                    answer_type=(k.get("answer_type") or q.get("answer_type") or "numeric"),
                    answer_format=(k.get("answer_format") or q.get("answer_format")),
                    vote_policy=pol, precision=spec)
                row[pol] = {"representative": v.representative, "ok": ok, "reason": rs,
                            "counts": {str(x): n for x, n in v.counts.items()}}
        scored[qid] = row

    inv = check_invariants(records, a.runs, len(qs))
    assert inv["requests"] == sum(int(x.get("attempts") or 0) for x in records)
    report = {"adapter": "openai_compat", "runs": a.runs, "invariants": inv,
              "config": {"model": a.model or os.environ.get("MODEL_ID"),
                         "base_url": a.base_url or os.environ.get("BASE_URL"),
                         "seed": a.seed, "temperature": 0.0},
              "inputs": {"questions_sha256": sha(a.questions),
                         "key_sha256": sha(a.key) if a.key else None},
              "n_records": len(records), "n_failures": failures, "n_parse_fail": parse_fails,
              "scored": scored, "records": records,
              "vote_labels": {"exact_keys": "默认主投票（判定器 RTOL 并桶）",
                              "complete_link": "声明政策等价并桶（描述性对照，非默认）"},
              "caveat": "描述性单臂试点，不作显著性结论；不与既有臂混算；"
                        "rc=0 只代表报告生成成功，不代表所有调用成功"}
    (out / "local4b_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1),
                                            encoding="utf-8")
    print(f"记录 {len(records)} 条，运行失败 {failures} 条，解析失败 {parse_fails} 条 -> {out/'local4b_report.json'}")


if __name__ == "__main__":
    main()
