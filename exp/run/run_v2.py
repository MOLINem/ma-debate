# -*- coding: utf-8 -*-
"""run-v2：120 题，双簇（deepseek:flash + local:qwen7b），E2 vs E3 等成本配对。

输出：runs/v2/<mode>/<qid>.json（可断点续跑）+ runs/v2/summary.json
"""
from __future__ import annotations
import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
import asyncio, json, os, re, sys, pathlib, time
os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")
os.environ.setdefault("HF_HOME", _R(r".hf_cache"))
sys.path.insert(0, _ROOT_S)

import numpy as np
from collections import Counter
from core import deepseek, verdict, extract, route, debate, project, local

OUT = pathlib.Path(_R(r"runs\v2"))
N_Q = 120
CONTRACT = "\n\n第一行只写：答案：<你的答案>\n然后再写推理过程。"

AGENTS = [
    ("a_math",   "deepseek", ["数学", "数理逻辑", "statistics"]),
    ("a_phys",   "deepseek", ["物理学", "统计力学", "化学"]),
    ("a_cs",     "local",    ["计算机科学与技术", "cs.AI", "软件工程"]),
    ("a_stat",   "local",    ["统计学", "概率与统计", "运筹学"]),
]
PERSONA = {
    "a_math": "你是严格数学家，先给结论再补推导。",
    "a_phys": "你是物理学家，用量纲与守恒律校验结果。",
    "a_cs":   "你是算法工程师，把问题化成可计算形式并检查边界。",
    "a_stat": "你是统计学家，注意抽样、方差与估计偏差。",
}


def load_questions():
    qs = []
    with open(_R(r"data\questions.jsonl"), encoding="utf-8") as f:
        for line in f:
            r = json.loads(line)
            if r["answer_type"] != "numeric":
                continue
            if r["split"] not in ("calib", "eval"):
                continue
            qs.append(r)
    # 分层：math500 与 theoremqa 各半
    m5 = [r for r in qs if r["source"] == "math500"][:N_Q // 2]
    th = [r for r in qs if r["source"] == "theoremqa"][:N_Q - len(m5)]
    return m5 + th


def tok_cost(pt, ct):
    """价格无关：输入 token + 2*输出 token（gamma=2，见 METRICS 口径一）"""
    return pt + 2 * ct


async def run():
    qs = load_questions()
    print(f"题目 {len(qs)}（math500 {sum(1 for q in qs if q['source']=='math500')} / "
          f"theoremqa {sum(1 for q in qs if q['source']=='theoremqa')}）", flush=True)
    dsc = deepseek.DeepSeekClient()
    loc = local.LocalClient()

    sem_api = asyncio.Semaphore(6)
    sem_loc = asyncio.Semaphore(2)
    lock = asyncio.Lock()
    STAT = Counter()

    def call_api(prompt, max_tokens=1500):
        txt, us, _ = dsc.chat([{"role": "user", "content": prompt}], max_tokens=max_tokens)
        return txt, us.prompt_tokens, us.completion_tokens

    def call_loc(prompt, max_tokens=1500):
        txt, us, _ = loc.chat([{"role": "user", "content": prompt}], max_tokens=max_tokens)
        return txt, us["prompt_tokens"], us["completion_tokens"]

    async def one(cluster, prompt, mt):
        sem = sem_api if cluster == "deepseek" else sem_loc
        fn = call_api if cluster == "deepseek" else call_loc
        async with sem:
            return await asyncio.to_thread(fn, prompt, mt)

    profiles = [route.AgentProfile(a, f"{c}:x", d) for a, c, d in AGENTS]
    labels_per_agent = {a: d for a, c, d in AGENTS}
    scorer = project.make_embedding_scorer(labels_per_agent)
    st = route.RoutingState()
    router = route.Router(profiles, st, scorer=scorer)

    for q in qs:
        qid = q["qid"]
        p2 = OUT / "e2" / f"{qid.replace(':','_')}.json"
        p3 = OUT / "e3" / f"{qid.replace(':','_')}.json"
        tags = project.project_tags(q["question"], k=4, thresh=0.55)

        # ---------- E2 自一致性 N=3（主模型，同 E1 提示） ----------
        if not p2.exists():
            prompt = q["question"] + CONTRACT
            outs = await asyncio.gather(*[one("deepseek", prompt, 1500) for _ in range(3)])
            vals, toks = [], 0
            for txt, pt, ct in outs:
                toks += tok_cost(pt, ct)
                v, _ = extract.extract_answer(txt, "numeric")
                if v is not None:
                    vals.append(v)
            pick = Counter(vals).most_common(1)[0][0] if vals else None
            cc = None
            if pick is not None:
                cc, _, _, _ = verdict.judge_from_text("numeric", "答案：" + str(pick), q["gold"])
            p2.parent.mkdir(parents=True, exist_ok=True)
            p2.write_text(json.dumps({"qid": qid, "gold": q["gold"], "pick": pick,
                                      "correct": cc, "wtokens": toks, "n": 3,
                                      "per_sample": vals}, ensure_ascii=False), encoding="utf-8")

        # ---------- E3 架构 M=冷启动（双簇） ----------
        if not p3.exists():
            r = router.route(q["question"], K=len(AGENTS), question_tags=tags)
            ids = r["selected"]
            members = []
            for a in ids:
                cl = "deepseek" if a.startswith("a_math") or a.startswith("a_phys") else "local"
                mk = deepseek.MODEL_FLASH if cl == "deepseek" else local.MODEL
                members.append(debate.Member(a, f"{cl}:{'flash' if cl=='deepseek' else 'qwen7b'}",
                                             mk, "agent"))
            prompts = {m.agent_id: PERSONA[m.agent_id] + "\n\n题目：" + q["question"] + CONTRACT
                       for m in members}
            coros = []
            for m in members:
                cl = m.cluster_id.split(":")[0]
                coros.append(one(cl, prompts[m.agent_id], 1500))
            outs = await asyncio.gather(*coros, return_exceptions=True)
            per_agent, toks = {}, 0
            for m, o in zip(members, outs):
                if isinstance(o, Exception):
                    per_agent[m.agent_id] = {"val": None, "correct": None, "err": str(o)[:80]}
                    continue
                txt, pt, ct = o
                toks += tok_cost(pt, ct)
                v, _ = extract.extract_answer(txt, "numeric")
                cc = None
                if v is not None:
                    cc, _, _, _ = verdict.judge_from_text("numeric", "答案：" + str(v), q["gold"])
                per_agent[m.agent_id] = {"val": v, "correct": cc}
            vals = [d["val"] for d in per_agent.values() if d.get("val") is not None]
            pick = Counter(vals).most_common(1)[0][0] if vals else None
            cc = None
            if pick is not None:
                cc, _, _, _ = verdict.judge_from_text("numeric", "答案：" + str(pick), q["gold"])
            p3.parent.mkdir(parents=True, exist_ok=True)
            st.update_coverage({m.agent_id: tags for m in members[:2]})
            p3.write_text(json.dumps({"qid": qid, "gold": q["gold"], "pick": pick,
                                      "correct": cc, "wtokens": toks, "M": r["M"],
                                      "selected": ids, "tags": tags,
                                      "gap_pulled": r["gap_pulled"],
                                      "coverage_hit": r["coverage_hit"],
                                      "per_agent": per_agent}, ensure_ascii=False),
                          encoding="utf-8")
        async with lock:
            STAT["done"] += 1
            if STAT["done"] % 10 == 0:
                print(f"  [{STAT['done']}/{len(qs)}]", flush=True)

    dsc.close(); loc.close()
    print("完成", dict(STAT))


asyncio.run(run())

