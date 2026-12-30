"""C1 / C2 运行器（PREREG §2/§5；用户实跑，不代跑）。

用法（用户）：
  python exp/run/run_arm.py --arm c1 --budget 8 --out runs/arm600-c1-k8
  python exp/run/run_arm.py --arm c2 --budget 8 --out runs/arm600-c2-k8
  python exp/run/run_arm.py --arm c1 --budget 8 --dry-run --limit 3   # 无网络冒烟

写：chains/<qid_safe>/<call_id>.json、rounds.jsonl、samples.jsonl、ties.jsonl、
    questions.jsonl、meta.json（PREREG §11 思想链落盘契约）。
断言：Σwtok <= B_k；rounds == R；M 非退化；first_round_agreement 必记。
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Optional

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from core import budget as B                         # noqa: E402
from core import personas as P                       # noqa: E402
from core.aggregate import vote                      # noqa: E402
from core.extract import extract_answer, extract_choice   # noqa: E402
from core.judge import JUDGE_VERSION, judge          # noqa: E402
from core.prompt import render_question              # noqa: E402
from core.schema import SCHEMA_VERSION               # noqa: E402

ROUND2_INSTR = ("\n\n其他成员刚才的回答如下（仅供参照，可维持也可修改）：\n{sb}\n\n"
                "请给出你的最终答案（先写「答案：」，再给不超过 120 字的理由）。")


def _qid_safe(qid: str) -> str:
    return "".join(ch if (ch.isalnum() or ch in "-_.") else "_" for ch in qid)


def _extract(text: str, answer_type: str, n_choices: Optional[int]):
    if answer_type == "choice":
        v, why = extract_choice(text, n_choices)
        if v:
            return v, why
    v, why = extract_answer(text, answer_type, n_choices)
    return v, why


class Writer:
    """输出两层：
      1) per_q/<qid_safe>/   —— 一道题一个文件夹，题目/结果/每轮/样本/平票/链 全在这里
      2) 根下 *.jsonl        —— 聚合索引（脚本用：bootstrap / probe queue / audit）
    """

    def __init__(self, out: Path):
        self.out = out
        self.out.mkdir(parents=True, exist_ok=True)
        (out / "per_q").mkdir(exist_ok=True)
        self._fh = {n: (out / f"{n}.jsonl").open("a", encoding="utf-8")
                    for n in ("rounds", "samples", "ties", "questions")}

    def qdir(self, qid: str) -> Path:
        d = self.out / "per_q" / _qid_safe(qid)
        d.mkdir(parents=True, exist_ok=True)
        return d

    def append(self, name: str, rec: dict):
        self._fh[name].write(json.dumps(rec, ensure_ascii=False) + "\n")
        self._fh[name].flush()

    def chain(self, rec: dict):
        d = self.qdir(rec["qid"]) / "chains"
        d.mkdir(parents=True, exist_ok=True)
        (d / f"{_qid_safe(rec['call_id'])}.json").write_text(
            json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")

    def bundle(self, qid: str, payload: dict):
        d = self.qdir(qid)
        for name, obj in payload.items():
            (d / f"{name}.json").write_text(
                json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")

    def close(self):
        for f in self._fh.values():
            f.close()


class Caller:
    """统一调用口：dry_run 走 core.llm 占位符；真实走 DeepSeekClient。

    B1 异质接口（2026-12-28）：
      models 为 8 槽位的模型名列表（core.personas.model_map）。
      槽位模型 = "deepseek-flash" -> DeepSeekClient；
      槽位模型形如 "ollama:<name>" -> 本地 /api/chat（需 --ollama-endpoint）。
      未给 --models 时全槽位同源 deepseek-flash（当前 B1 冻结边界）。
    """

    def __init__(self, dry_run: bool, model: str = "deepseek-flash",
                 max_tokens: int = 1024, timeout: float = 180.0,
                 models=None, ollama_endpoint: str = ""):
        self.dry = dry_run
        self.max_tokens = max_tokens
        self.models = models or ([model] * P.N_SLOTS)
        self.ollama_endpoint = (ollama_endpoint or "").rstrip("/")
        self.timeout = timeout
        self._clients = {}
        if dry_run:
            from core.llm import LLM
            self.llm = LLM(run_id="dry", latency_ms=1)
            self.stub = True
        else:
            self.stub = False

    def _deepseek(self, model: str):
        if model not in self._clients:
            from core.deepseek import DeepSeekClient
            self._clients[model] = DeepSeekClient(model=model, timeout=self.timeout)
        return self._clients[model]

    def _ollama(self, name: str, prompt: str, temp: float):
        import urllib.request
        if not self.ollama_endpoint:
            raise RuntimeError("ollama model requested but --ollama-endpoint is empty")
        body = {"model": name, "messages": [{"role": "user", "content": prompt}],
                "stream": False,
                "options": {"temperature": float(temp), "num_predict": int(self.max_tokens)}}
        req = urllib.request.Request(self.ollama_endpoint + "/api/chat",
                                     data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=self.timeout) as r:
            j = json.loads(r.read().decode("utf-8"))
        msg = (j.get("message") or {}).get("content") or ""
        return msg, int(j.get("prompt_eval_count", 0) or 0), int(j.get("eval_count", 0) or 0)

    def call(self, qid: str, role: str, round_: int, slot: int, prompt: str) -> dict:
        t0 = time.time()
        model = self.models[int(slot)] if int(slot) < len(self.models) else P.DEFAULT_MODEL
        if self.dry:
            r = self.llm.call(qid=qid, role=role, round_=round_, model_key="PLACEHOLDER_PRIMARY",
                              prompt=prompt)
            rec = r.rec
            return {"text": r.text, "ok": bool(rec.ok), "error": rec.error,
                    "in_tokens": rec.in_tokens, "out_tokens": rec.out_tokens,
                    "reasoning_tokens": 0, "cache_hit_tokens": 0,
                    "latency_ms": rec.latency_ms, "finish_reason": "stop",
                    "reasoning_text": "", "ts": rec.ts, "model_key": rec.model_key}
        msgs = [{"role": "user", "content": prompt}]
        if str(model).startswith("ollama:"):
            name = str(model).split(":", 1)[1]
            txt, pin, pout = self._ollama(name, prompt, P.slot(slot)["temp"])
            return {"text": txt, "ok": True, "error": None,
                    "in_tokens": pin, "out_tokens": pout,
                    "reasoning_tokens": 0, "cache_hit_tokens": 0,
                    "latency_ms": int((time.time() - t0) * 1000), "finish_reason": "stop",
                    "reasoning_text": "", "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                    "model_key": model, "cost_usd": 0.0}
        client = self._deepseek(model)
        txt, us, cost = client.chat(msgs, temperature=P.slot(slot)["temp"],
                                    max_tokens=self.max_tokens)
        return {"text": txt, "ok": True, "error": None,
                "in_tokens": us.prompt_tokens, "out_tokens": us.completion_tokens,
                "reasoning_tokens": us.reasoning_tokens,
                "cache_hit_tokens": us.cache_hit_tokens,
                "latency_ms": int((time.time() - t0) * 1000),
                "finish_reason": client.last_finish_reason,
                "reasoning_text": "", "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "model_key": client.model, "cost_usd": cost}


def _load_set(path: Path):
    obj = json.loads(path.read_text(encoding="utf-8"))
    qids = [str(q) for q in obj["qids"]]
    rows = {}
    for line in (ROOT / "data" / "questions.jsonl").read_text(encoding="utf-8").splitlines():
        if line.strip():
            r = json.loads(line)
            rows[r["qid"]] = r
    return obj, [rows[q] for q in qids if q in rows]


def run_question(row: dict, arm: str, caller: Caller, writer: Writer,
                 B_k: float, run_id: str, tag: str, budget_k: int = B.MAIN_TIER,
                 target_wtok: float = 0.0, n_max: int = 0) -> dict:
    qid = row["qid"]
    at = row.get("answer_type") or "numeric"
    n_choices = len(row.get("choices") or []) or None
    if at == "choice" and not n_choices:
        at = "text"          # 数据修：choice 却无 choices（theoremqa 的 True/False 题）
    qtext = render_question(row)
    gold = row.get("gold")
    _bool_gold = str(gold).strip() in ("True", "False")

    def _fix(v):
        """布尔题：把 yes/no/True/False 折叠成 True/False，否则 text tier 只会判 None。"""
        if not _bool_gold:
            return v
        from core.boolean import canon_bool
        return canon_bool(v) if v is not None else v

    calls: list = []
    samples: list = []

    def do_call(role: str, round_: int, slot: int, prompt: str, itag: str = "") -> dict:
        cid = f"{qid}:{role}:{round_}:{slot}" + (f":{itag}" if itag else "")
        res = caller.call(qid, role, round_, slot, prompt)
        c = dict(res)
        c.update({"call_id": cid, "qid": qid, "round": round_, "role": role,
                  "slot": slot, "persona": P.slot(slot)["persona"],
                  "temp": P.slot(slot)["temp"], "prompt": prompt,
                  "ctx": "fresh", "n_msgs": 1})   # 每次调用都是全新上下文（无跨题/跨样本历史）
        c["wtok"] = B.wtok(c["in_tokens"], c["out_tokens"])
        writer.chain(c)
        calls.append(c)
        return c

    if arm == "c1":
        # 等预算：若给了 target（同题 C2 的实测 wtok），就按预算逐样本采样到 ≥target 为止（N 自适应）；
        # 否则按预注册固定 N = 8（无 target 时）。
        n_max = int(n_max) if n_max else (32 if target_wtok else P.N_C1)
        if target_wtok:
            s_list = []
            cum = 0.0
            i = 0
            while cum < float(target_wtok) and i < n_max:
                s_list.append(i)
                s = i % P.N_SLOTS
                prompt = P.prefix(s) + qtext
                c = do_call("agent", 1, s, prompt, itag=str(i))
                cum += c["wtok"]
                i += 1
            n_used = len(s_list)
        else:
            n_used = P.N_C1
            s_list = list(range(n_used))
            for i in s_list:
                s = i % P.N_SLOTS
                prompt = P.prefix(s) + qtext
                do_call("agent", 1, s, prompt, itag=str(i))
        for i in range(n_used):
            c = calls[i]
            v, why = _extract(c["text"], at, n_choices)
            v = _fix(v)
            ok, reason = judge(v, gold, answer_type=at, n_choices=n_choices) if gold is not None else (None, "")
            samples.append({"qid": qid, "arm": "c1", "idx": i, "slot": c["slot"],
                            "persona": c["persona"], "temp": c["temp"], "raw": c["text"],
                            "extracted": v, "extract": why, "ok": ok, "reason": reason,
                            "wtok": c["wtok"]})
        votes = [s["extracted"] for s in samples]
        vres = vote(votes, at, gold=gold, n_choices=n_choices)
        rounds = [{"qid": qid, "round": 1, "arm": "c1", "positions": [
            {"agent_id": f"s{s['idx']}", "slot": s["slot"], "persona": s["persona"],
             "answer": s["raw"], "stance_label": s["extracted"]} for s in samples],
            "voting_ids": [f"s{s['idx']}" for s in samples]}]
        first_agree = (len(vres["counts"]) == 1)   # 全部票同才算一致
    else:  # c2 light: M=4 same-source + persona + R=2
        m = P.M_C2
        r1 = []
        for s in range(m):
            prompt = P.prefix(s) + qtext
            c = do_call("agent", 1, s, prompt)
            v, why = _extract(c["text"], at, n_choices)
            v = _fix(v)
            r1.append({"slot": s, "raw": c["text"], "extracted": v, "extract": why,
                       "persona": P.slot(s)["persona"]})
        rounds = [{"qid": qid, "round": 1, "arm": "c2",
                   "positions": [{"agent_id": f"slot{x['slot']}", "slot": x["slot"],
                                  "persona": x["persona"], "answer": x["raw"],
                                  "stance_label": x["extracted"]} for x in r1],
                   "voting_ids": [f"slot{x['slot']}" for x in r1]}]
        # 首轮一致率（全一致题占比的分子）
        v1 = vote([x["extracted"] for x in r1], at, gold=gold, n_choices=n_choices)
        first_agree = (v1["tie"] is False and len(v1["counts"]) == 1)

        r2 = []
        for s in range(m):
            sb = "\n".join(f"- 成员{other['persona']}：{other['extracted'] or other['raw'][:60]}"
                           for other in r1 if other["slot"] != s)
            prompt = P.prefix(s) + qtext + ROUND2_INSTR.format(sb=sb)
            c = do_call("agent", 2, s, prompt)
            v, why = _extract(c["text"], at, n_choices)
            v = _fix(v)
            r2.append({"slot": s, "raw": c["text"], "extracted": v, "extract": why,
                       "persona": P.slot(s)["persona"]})
            samples.append({"qid": qid, "arm": "c2", "slot": s, "round": 2,
                            "persona": P.slot(s)["persona"], "temp": P.slot(s)["temp"],
                            "raw": c["text"], "extracted": v, "extract": why,
                            "wtok": c["wtok"]})
        for x in r1:
            samples.append({"qid": qid, "arm": "c2", "slot": x["slot"], "round": 1,
                            "persona": x["persona"], "temp": P.slot(x["slot"])["temp"],
                            "raw": x["raw"], "extracted": x["extracted"],
                            "extract": x["extract"], "wtok": 0.0})
        rounds.append({"qid": qid, "round": 2, "arm": "c2",
                       "positions": [{"agent_id": f"slot{x['slot']}", "slot": x["slot"],
                                      "persona": x["persona"], "answer": x["raw"],
                                      "stance_label": x["extracted"]} for x in r2],
                       "voting_ids": [f"slot{x['slot']}" for x in r2]})
        vres = vote([x["extracted"] for x in r2], at, gold=gold, n_choices=n_choices)

    total = sum(c["wtok"] for c in calls)
    # 参考预算：C1 给了 target（同题 C2 实测 wtok）就对齐 target；否则对齐 B_k。
    # C2 本身就是「系统臂」＝参考，quality 记 "reference"（不按 B_k 判，避免被误剔）。
    ref = float(target_wtok) if (arm == "c1" and target_wtok) else B_k
    over_budget = False
    try:
        bchk = B.check(total, B_k, raise_on_over=True)
    except AssertionError:
        bchk = B.check(total, B_k, raise_on_over=False)
        over_budget = True
    rg = B.rel_gap(total, ref)
    if arm == "c2" and not target_wtok:
        bchk = dict(bchk); bchk["rel_gap"] = rg; bchk["quality"] = "reference"
    else:
        bchk = dict(bchk); bchk["rel_gap"] = rg; bchk["quality"] = B.quality_of(rg)

    for sm in samples:
        writer.append("samples", sm)
    for rd in rounds:
        writer.append("rounds", rd)
    tie_rec = None
    if vres["tie"]:
        tie_rec = {"qid": qid, "arm": arm, "k": len(vres["counts"]),
                   "tie": True, "tie_type": vres["tie_type"],
                   "counts": vres["counts"],
                   "equiv_merges": vres["equiv_merges"],
                   "chosen": vres["rep"], "earliest_idx": vres["earliest_idx"],
                   "gold": gold, "tie_contains_correct": vres["tie_contains_correct"]}
        writer.append("ties", tie_rec)
    qrec = {"qid": qid, "arm": arm, "answer_type": at, "final_answer": vres["rep"],
            "correct": vres["ok"], "reason": vres["reason"], "tie": vres["tie"],
            "tie_type": vres["tie_type"], "calls_n": len(calls), "wtok": total,
            "budget_k": budget_k, "B": B_k, "rel_gap": bchk["rel_gap"],
            "equal_cost_quality": bchk["quality"], "first_round_agreement": bool(first_agree),
            "rounds_n": len(rounds), "over_budget": over_budget,
            "ref_wtok": ref, "n_samples": len(samples),
            "cost_usd_total": float(sum(float(c.get("cost_usd") or 0.0) for c in calls)),
            "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    writer.append("questions", qrec)
    # 一题一个文件夹：题目 + 结果 + 每轮 + 样本 + 平票（链在 per_q/<qid>/chains/）
    writer.bundle(qid, {
        "question": {"qid": qid, "source": row.get("source"), "answer_type": at,
                     "question": row.get("question"), "choices": row.get("choices"),
                     "gold": gold, "surface_domain": row.get("surface_domain"),
                     "rendered_prompt": qtext},
        "result": qrec,
        "rounds": rounds,
        "samples": samples,
        "tie": tie_rec,
    })
    return qrec


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--arm", required=True, choices=["c1", "c2"])
    ap.add_argument("--struct", default="light", choices=["light", "full"])
    ap.add_argument("--budget", type=int, default=B.MAIN_TIER)
    ap.add_argument("--set", dest="set_path", default="data/sets/arm600.json")
    ap.add_argument("--out", required=True)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--offset", type=int, default=0)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--wref", type=float, default=B.WREF_DEFAULT)
    ap.add_argument("--max-tokens", type=int, default=1024)
    ap.add_argument("--models", default="",
                    help="B1 异质接口：空=全槽位 deepseek-flash；1 个=全部同模型；"
                         "8 个逗号分隔=逐槽位；本地用 ollama:<name> 需 --ollama-endpoint")
    ap.add_argument("--ollama-endpoint", default="")
    ap.add_argument("--match-from", default="",
                    help="C1 等预算匹配：给 C2 的 run 目录，按同题 C2 实测 wtok 逐样本采样到预算（N 自适应）")
    ap.add_argument("--n-max", type=int, default=0)
    args = ap.parse_args(argv)

    if args.struct == "full":
        raise SystemExit("--struct full 尚未实现（PREREG §2 接口预留）；主表用 light")

    models = P.model_map(args.models)
    setobj, rows = _load_set(ROOT / args.set_path)
    out = ROOT / args.out
    done = set()
    qfile = out / "questions.jsonl"
    if qfile.exists():
        for line in qfile.read_text(encoding="utf-8").splitlines():
            if line.strip():
                done.add(json.loads(line)["qid"])
    rows = [r for r in rows if r["qid"] not in done]
    rows = rows[args.offset: args.offset + args.limit] if args.limit else rows[args.offset:]

    targets = {}
    if args.match_from:
        tgt_path = ROOT / args.match_from / "questions.jsonl"
        if tgt_path.exists():
            for line in tgt_path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    d = json.loads(line)
                    targets[d["qid"]] = float(d.get("wtok") or 0.0)
    B_k = B.Budget(args.budget, args.wref).B
    writer = Writer(out)
    caller = Caller(dry_run=args.dry_run, max_tokens=args.max_tokens,
                    models=models, ollama_endpoint=args.ollama_endpoint)
    meta = {"run_id": out.name, "arm": args.arm, "struct": args.struct,
            "budget_k": args.budget, "wref": args.wref, "B": B_k,
            "schema_version": SCHEMA_VERSION, "judge_version": JUDGE_VERSION,
            "set": setobj["name"], "qids_sha256": setobj["qids_sha256"],
            "slots": P.SLOTS, "models_by_slot": models,
            "model": (models[0] if len(set(models)) == 1 else "mixed"),
            "heterogeneous": len(set(models)) > 1,
            "match_from": args.match_from or None,
            "answer_mode": "short", "thinking": "off",
            "dry_run": bool(args.dry_run)}
    (out / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")

    for i, row in enumerate(rows):
        rec = run_question(row, args.arm, caller, writer, B_k, out.name, "",
                           budget_k=args.budget, target_wtok=targets.get(row["qid"], 0.0),
                           n_max=args.n_max)
        if i % 10 == 0:
            print(f"[{i+1}/{len(rows)}] {row['qid']} ok={rec['correct']} wtok={rec['wtok']:.0f}")
    writer.close()
    print("done:", len(rows), "->", out)


if __name__ == "__main__":
    main()