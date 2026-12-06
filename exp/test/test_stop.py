import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
import sys, asyncio, random, math
sys.path.insert(0, _ROOT_S)
from core import stop, corr

random.seed(7)

print("=" * 70)
print("1. 合成校准数据：离散 vote_share -> Beta 拟合是否如预测般退化")
print("=" * 70)
# 真实关系：一致率越高越可能正确
P = {1.0: 0.95, 0.6667: 0.72, 0.3333: 0.30}
recs = []
for _ in range(300):
    vs = random.choice([1.0, 0.6667, 0.3333])
    u = 1 if random.random() < P[vs] else 0
    recs.append({"vote_share": vs, "useful": u})
print(f"  n={len(recs)}  useful 比例={sum(r['useful'] for r in recs)/len(recs):.2f}")
bl = stop.fit_from_records(recs)
print(f"  Beta 拟合: fitted={bl.fitted} reason={bl.reason}")
lr, kind = stop.choose_lr(recs)
print(f"  choose_lr -> kind={kind}")
if kind == "empirical":
    print(f"  经验似然比表: " + ", ".join(f"{k:.4f}:{v:+.3f}" for k, v in sorted(lr.table.items())))
    print(f"  （解读：一致率 1/3 时 LLR 为负 -> 倾向 reject；一致率 1 时为正 -> 倾向 accept）")

print("\n" + "=" * 70)
print("2. SPRT 行为：有似然比 vs 无似然比")
print("=" * 70)
infl = corr.inflate_boundaries(0.05, 0.10, 2.0, corr.CONSERVATIVE_ICC)
print(f"  膨胀边界 A'={infl['A_prime']:.3f} B'={infl['B_prime']:.3f}")
for name, lr_obj in (("enabled", lr), ("disabled", None)):
    s = stop.SPRT(beta_lr=lr_obj, round_cap=3)
    seq = [1.0, 1.0, 1.0]
    print(f"\n  [{name}] enabled={s.enabled}")
    for i, cs in enumerate(seq):
        out = s.step(cs, i)
        print(f"    round{i} cs={cs} llr={out['llr_cum']:+.3f} "
              f"decision={out['decision']} mode={out['mode']}")
        if out["decision"] != "continue":
            break
    s2 = stop.SPRT(beta_lr=lr_obj, round_cap=3)
    print(f"    低一致率序列 0.333,0.333:")
    for i, cs in enumerate([0.3333, 0.3333]):
        out = s2.step(cs, i)
        print(f"    round{i} cs={cs} llr={out['llr_cum']:+.3f} decision={out['decision']}")

print("\n" + "=" * 70)
print("3. 校准曲线函数（P3-2）")
print("=" * 70)
scores = [r["vote_share"] for r in recs]
labels = [r["useful"] for r in recs]
for b in stop.calibration_curve(scores, labels, bins=3):
    ms = "n/a" if b["mean_score"] is None else f"{b['mean_score']:.3f}"
    ac = "n/a" if b["acc"] is None else f"{b['acc']:.1%}"
    print(f"  [{b['lo']:.2f},{b['hi']:.2f}) n={b['n']:3d} mean_score={ms} acc={ac}")
ece = sum((b["n"] / len(recs)) * abs(b["acc"] - b["mean_score"]) for b in
          stop.calibration_curve(scores, labels, bins=3) if b["n"])
print(f"  ECE = {ece:.4f}  （一致性分数是否可信的直接度量）")

print("\n" + "=" * 70)
print("4. 同步屏障的超时降级")
print("=" * 70)
from core import debate

async def slow(model_key, prompt):
    await asyncio.sleep(2.0)
    return ("答案：1",)

async def fast(model_key, prompt):
    return ("答案：1",)

async def t():
    members = [debate.Member("m_fast", "c1", "k"), debate.Member("m_slow", "c2", "k")]
    calls = {"m_fast": fast, "m_slow": slow}
    async def dispatch_fn(mk, prompt):
        return await calls[mk](mk, prompt)
    async def run_with(fn):
        sem = asyncio.Semaphore(2)
        tasks = []
        for m in members:
            async def g(m=m):
                async with sem:
                    return await debate._one(lambda mk, p, m=m: asyncio.run(fn(mk, p)) if False else None,
                                             m, "q", 0, "p", 0.5)
            tasks.append(g())
        return await asyncio.gather(*tasks)

    # 直接用 _one 的语义：同步函数 in thread + wait_for
    def sync_fast(mk, prompt):
        return ("答案：1",)
    import time
    def sync_slow(mk, prompt):
        time.sleep(2.0); return ("答案：1",)
    f = {"m_fast": sync_fast, "m_slow": sync_slow}
    outs = await asyncio.gather(*[
        debate._one(lambda mk, p, m=m: f[m.agent_id](mk, p), m, "q", 0, "p", timeout_s=0.5)
        for m in members])
    for o in outs:
        print(f"  {o['agent_id']}: timed_out={o['timed_out']} text={o['text']!r}")
    pos = debate.to_positions(outs, lambda t: (("1", "ok")))
    print(f"  to_positions -> {[(p['agent_id'], p['timed_out']) for p in pos]}")
    print(f"  voting_ids = {debate.voting_ids(pos)}（超时成员仍在投票名单，但答案为空）")

asyncio.run(t())
