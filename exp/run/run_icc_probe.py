import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
"""ICC 探针：M=4 强制全员同答，得到完整 n×4 矩阵 -> 真正的 ICC(2,1)。"""
import asyncio, json, os, sys, pathlib
os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")
os.environ.setdefault("HF_HOME", _R(r".hf_cache"))
sys.path.insert(0, _ROOT_S)
import numpy as np
from core import deepseek, verdict, extract, local, corr

OUT = pathlib.Path(_R(r"runs\icc-probe"))
CONTRACT = "\n\n第一行只写：答案：<你的答案>\n然后再写推理过程。"
AGENTS = [("a_math", "deepseek", "你是严格数学家，先给结论再补推导。"),
          ("a_phys", "deepseek", "你是物理学家，用量纲与守恒律校验结果。"),
          ("a_cs", "local", "你是算法工程师，把问题化成可计算形式并检查边界。"),
          ("a_stat", "local", "你是统计学家，注意抽样、方差与估计偏差。")]


def load_q():
    qs = []
    with open(_R(r"data\questions.jsonl"), encoding="utf-8") as f:
        for line in f:
            r = json.loads(line)
            if r["answer_type"] == "numeric" and r["split"] in ("calib", "eval"):
                qs.append(r)
    m5 = [r for r in qs if r["source"] == "math500"][:60]
    th = [r for r in qs if r["source"] == "theoremqa"][:60]
    return m5 + th


async def main():
    qs = load_q()
    dsc, loc = deepseek.DeepSeekClient(), local.LocalClient()
    sem_a, sem_l = asyncio.Semaphore(6), asyncio.Semaphore(3)

    def ca(p):
        t, u, _ = dsc.chat([{"role": "user", "content": p}], max_tokens=1000)
        return t

    def cl(p):
        t, u, _ = loc.chat([{"role": "user", "content": p}], max_tokens=800)
        return t

    async def one(cl_, p):
        sem = sem_a if cl_ == "deepseek" else sem_l
        fn = ca if cl_ == "deepseek" else cl
        async with sem:
            return await asyncio.to_thread(fn, p)

    M = np.full((len(qs), len(AGENTS)), np.nan)
    for i, q in enumerate(qs):
        f = OUT / f"{q['qid'].replace(':','_')}.json"
        if f.exists():
            j = json.loads(f.read_text(encoding="utf-8"))
            for k, v in j["correct"].items():
                M[i, [a for a, _, _ in AGENTS].index(k)] = np.nan if v is None else int(v)
            continue
        coros = [one(c, persona + "\n\n题目：" + q["question"] + CONTRACT)
                 for _, c, persona in AGENTS]
        outs = await asyncio.gather(*coros, return_exceptions=True)
        rec = {}
        for (aid, _, _), o in zip(AGENTS, outs):
            if isinstance(o, Exception):
                rec[aid] = None
                continue
            v, _ = extract.extract_answer(o, "numeric")
            if v is None:
                rec[aid] = None
                continue
            cc, _, _, _ = verdict.judge_from_text("numeric", "答案：" + str(v), q["gold"])
            rec[aid] = None if cc is None else int(cc)
            M[i, [a for a, _, _ in AGENTS].index(aid)] = np.nan if cc is None else int(cc)
        OUT.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps({"qid": q["qid"], "gold": q["gold"], "correct": rec},
                                ensure_ascii=False), encoding="utf-8")
        if (i + 1) % 10 == 0:
            print(f"  [{i+1}/{len(qs)}]", flush=True)

    dsc.close(); loc.close()
    full = M[~np.isnan(M).any(axis=1)]
    print(f"\n完整行 {len(full)}/{len(M)}")
    if len(full) >= 10:
        ci = corr.combined_upper(full)
        print(f"ICC(2,1)={ci['icc']:.4f}  boot[{ci['boot_lo']:.3f},{ci['boot_hi']:.3f}]  "
              f"jk[{ci['jack_min']:.3f},{ci['jack_max']:.3f}]  upper={ci['upper']:.4f}")
        print(f"ci_reliable={ci['ci_reliable']}")
        ph = corr.phi_matrix(full)
        names = [a for a, _, _ in AGENTS]
        print("φ 矩阵:")
        for r_ in range(len(names)):
            print("  " + " ".join(f"{ph[r_][c_]:+.3f}" for c_ in range(len(names))) + f"  {names[r_]}")
        # C-027：样本不足时必须按口径二 2.5 退回保守常量，不得直接用点估计/上界
        pick = corr.pick_icc_for_inflation(ci)
        infl = corr.inflate_boundaries(0.05, 0.10, 2.0, pick["icc_use"])
        print(f"DEFF={infl['deff']:.3f} k_inf={infl['k_inf']:.3f} "
              f"A'={infl['A_prime']:.3f} B'={infl['B_prime']:.3f} K2={infl['k2_triggered']}")
        (OUT / "icc.json").write_text(json.dumps({"ci": ci, "phi": ph, "names": names,
                                                  "inflate": infl}, ensure_ascii=False, indent=2),
                                      encoding="utf-8")
        print("saved ->", OUT / "icc.json")


asyncio.run(main())
