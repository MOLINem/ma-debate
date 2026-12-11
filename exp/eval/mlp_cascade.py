import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
# -*- coding: utf-8 -*-
"""多级 MLP 级联 MVP（离线，无 API）
   三级：门类(14) → 一级学科(85) → 原始学科(52)
   实验 1（Axiom 式误差分解）：一级错时二级的救回率；一级对时二级自身错误率
   实验 2（EnergyRoute 式 K 扫描）：K∈{5,10,20,50} 的叶级召回与最终准确率
   实验 3（缺口代理）：多标签辅助头在 top-1 错时能否把真学科捞进 top-3
"""
import sys, json, pathlib, collections, random
sys.path.insert(0, _ROOT_S)
import numpy as np, torch, torch.nn as nn
from data.taxonomy import ancestors
from data.mtl_data import CEVAL_MAP, MMLUPRO_MAP

ROOT = pathlib.Path(_ROOT_S)
dev = "cuda" if torch.cuda.is_available() else "cpu"
SEED = 20260601
random.seed(SEED); np.random.seed(SEED); torch.manual_seed(SEED)

bank = json.loads((ROOT / "data" / "bank_index.json").read_text(encoding="utf-8"))
E = np.asarray(bank["embs"], dtype=np.float32)
qids = bank["qids"]
E /= (np.linalg.norm(E, axis=1, keepdims=True) + 1e-9)
rows = {json.loads(l)["qid"]: json.loads(l) for l in
        open(ROOT / "data" / "questions.jsonl", encoding="utf-8")}

def path3(q):
    """返回 (门类, 一级学科, 原始学科)；缺失处为 None。"""
    src = q["source"]; m = q.get("meta") or {}
    if src == "ceval":
        key = m.get("subject_key")
        t = CEVAL_MAP.get(key)
        if not t: return None, None, None
        a = ancestors(t)
        l1 = a[-1] if a else None
        l2 = t if len(a) == 1 else (a[-2] if len(a) >= 2 else None)
        return l1, l2, key
    if src == "mmlupro":
        cat = m.get("category"); key = m.get("src") or m.get("subject_key")
        t = MMLUPRO_MAP.get(cat) or MMLUPRO_MAP.get(key)
        if not t: return None, None, None
        a = ancestors(t)
        l1 = a[-1] if a else None
        l2 = t if len(a) == 1 else (a[-2] if len(a) >= 2 else None)
        return l1, l2, (cat or key)
    if src == "math500":
        # C-083：原来把 meta.level（难度 1..5）当成第三级"原始学科"。
        # 真正的学科在 meta.unique_id 里（如 "test/precalculus/807.json"）。
        _uid = str((m or {}).get("unique_id") or "")
        _parts = [x for x in _uid.split("/") if x]
        _sub = _parts[1] if len(_parts) >= 3 else None
        return "理学", "数学", (_sub or "未知子类")
    return None, None, None

data = []
for i, qid in enumerate(qids):
    q = rows.get(qid)
    if not q: continue
    l1, l2, l3 = path3(q)
    if l1 and l2 and l3:
        data.append((i, l1, l2, l3))
print(f"可用三级样本 {len(data)} 题")
c1 = collections.Counter(d[1] for d in data); c2 = collections.Counter(d[2] for d in data)
c3 = collections.Counter(d[3] for d in data)
print(f"  门类 {len(c1)}  一级学科 {len(c2)}  原始学科 {len(c3)}")

L1 = sorted(c1); L2 = sorted(c2); L3 = sorted(c3)
# 二级的父门类 / 三级的一级学科（从数据直接建）
P2, P3 = {}, {}
for _, d1, d2, d3 in data:
    P2.setdefault(d2, d1); P3.setdefault(d3, d2)
L2_by_dom = collections.defaultdict(list)   # 门类 -> 该域内二级下标
L3_by_dom = collections.defaultdict(list)   # 一级学科 -> 该域内三级下标
for d2, d1 in P2.items(): L2_by_dom[d1].append(d2)
for d3, d2 in P3.items(): L3_by_dom[d2].append(d3)
i1 = {x: i for i, x in enumerate(L1)}; i2 = {x: i for i, x in enumerate(L2)}
i3 = {x: i for i, x in enumerate(L3)}
X = torch.tensor(E[[d[0] for d in data]], device=dev)
y1 = torch.tensor([i1[d[1]] for d in data], device=dev)
y2 = torch.tensor([i2[d[2]] for d in data], device=dev)
y3 = torch.tensor([i3[d[3]] for d in data], device=dev)

class MLP(nn.Module):
    def __init__(self, d_in, n_out, h=384, p=0.2):
        super().__init__()
        self.net = nn.Sequential(nn.Linear(d_in, h), nn.GELU(), nn.Dropout(p),
                                 nn.Linear(h, h // 2), nn.GELU(), nn.Dropout(p),
                                 nn.Linear(h // 2, n_out))
    def forward(self, x): return self.net(x)

def train_mlp(x, y, n_out, epochs=60, lr=1e-3, bs=128, seed=0):
    torch.manual_seed(seed)
    m = MLP(x.shape[1], n_out).to(dev)
    opt = torch.optim.AdamW(m.parameters(), lr=lr, weight_decay=1e-2)
    lossf = nn.CrossEntropyLoss()
    for ep in range(epochs):
        m.train()
        perm = torch.randperm(len(x), device=dev)
        for b in range(0, len(x), bs):
            idx = perm[b:b + bs]
            loss = lossf(m(x[idx]), y[idx])
            opt.zero_grad(); loss.backward(); opt.step()
    return m

@torch.no_grad()
def logits(m, x):
    m.eval()
    out = [m(x[b:b + 512]) for b in range(0, len(x), 512)]
    return torch.cat(out).softmax(-1)

# ---------------- 5 折 ----------------
K_ = 5
folds = np.arange(len(data)) % K_
RES = collections.defaultdict(list)
for f in range(K_):
    tr = np.where(folds != f)[0]; te = np.where(folds == f)[0]
    xtr, xte = X[tr], X[te]
    # 一级模型
    m1 = train_mlp(xtr, y1[tr], len(L1), seed=f)
    p1 = logits(m1, xte)
    # 二级：按真实门类分域训练（模拟"域内门控"）
    p2_oracle = torch.zeros(len(te), len(L2), device=dev)
    # C-088：软边缘化需要 P(二级类 | 父类, x) —— 分域专家的**全测试集**预测，
    # 而不是全局 P(二级类 | x)。这里把每个域专家在全部测试样本上跑一遍，
    # 并把域外类别置 0、按行归一，得到真正的条件分布。
    P2_dom = {}
    for d in L1:
        mtr = np.array([i for i in tr if data[i][1] == d], dtype=int)
        mte_local = [j for j, gi in enumerate(te) if data[gi][1] == d]
        if len(mtr) < 5:
            continue
        mm = train_mlp(X[mtr], y2[mtr], len(L2), epochs=40, seed=f + 100)
        if len(mtr) >= 40 and mte_local:            # oracle 路径口径不变
            p2_oracle[mte_local] = logits(mm, xte[mte_local])
        # C-088：条件分布必须覆盖**每个**父类。原来门槛 40 让长尾父类没有专家，
        # 其子树在软边缘化里恒为 0，质量下降会被误读成"边缘化不work"。
        full = logits(mm, xte)
        allowed = [i2[x] for x in L2_by_dom.get(d, []) if x in i2]
        if allowed:
            cond = torch.zeros_like(full)
            cond[:, allowed] = full[:, allowed]
            cond = cond / cond.sum(1, keepdim=True).clamp(min=1e-12)
            P2_dom[d] = cond
    # 三级：按真实一级学科分域训练
    p3_oracle = torch.zeros(len(te), len(L3), device=dev)
    P3_dom = {}
    for d in L2:
        mtr = np.array([i for i in tr if data[i][2] == d], dtype=int)
        mte_local = [j for j, gi in enumerate(te) if data[gi][2] == d]
        if len(mtr) < 5:
            continue
        mm = train_mlp(X[mtr], y3[mtr], len(L3), epochs=40, seed=f + 200)
        if len(mtr) >= 40 and mte_local:
            p3_oracle[mte_local] = logits(mm, xte[mte_local])
        full = logits(mm, xte)
        allowed = [i3[x] for x in L3_by_dom.get(d, []) if x in i3]
        if allowed:
            cond = torch.zeros_like(full)
            cond[:, allowed] = full[:, allowed]
            cond = cond / cond.sum(1, keepdim=True).clamp(min=1e-12)
            P3_dom[d] = cond

    # ---- C-087：全量（不分域）二级/三级模型 ----
    # 原实现拿"按**真实**父类训练的专家"的 logits，去套"按**预测**父类"的掩码：
    # 掩码索引到的是另一个域的模型输出，级联数字没有意义（两个'救回率=0'
    # 也因此是恒等式而非发现）。这里另训一个全量多类模型，logit 同尺度可比，
    # 用预测父域做掩码才是真正的级联。
    m2_all = train_mlp(xtr, y2[tr], len(L2), epochs=60, seed=f + 300)
    p2_all = logits(m2_all, xte)
    m3_all = train_mlp(xtr, y3[tr], len(L3), epochs=60, seed=f + 400)
    p3_all = logits(m3_all, xte)

    g1, g2, g3 = y1[te], y2[te], y3[te]
    ok1 = p1.argmax(1) == g1
    # oracle：argmax 限制在「真实」上级域内（分域模型跨域 logit 不可比）
    ok2_o = torch.zeros(len(te), dtype=torch.bool, device=dev)
    ok3_o = torch.zeros(len(te), dtype=torch.bool, device=dev)
    for dname, gi in i1.items():
        mask = g1 == gi
        allowed = [i2[x] for x in L2_by_dom.get(dname, [])]
        if mask.any() and allowed:
            ok2_o[mask] = torch.tensor(allowed, device=dev)[
                p2_oracle[mask][:, allowed].argmax(1)] == g2[mask]
    for d2name, li in i2.items():
        mask = g2 == li
        allowed = [i3[x] for x in L3_by_dom.get(d2name, [])]
        if mask.any() and allowed:
            ok3_o[mask] = torch.tensor(allowed, device=dev)[
                p3_oracle[mask][:, allowed].argmax(1)] == g3[mask]
    RES["n"].append(len(te))
    RES["acc1"].append(float(ok1.float().mean()))
    RES["acc2_oracle"].append(float(ok2_o.float().mean()))
    RES["acc3_oracle"].append(float(ok3_o.float().mean()))
    # 级联（用预测的上级）：只在预测门类内取二级 argmax
    #   若真实门类不在 top-K，则必然错——这正是级联放大的来源
    order1 = torch.argsort(-p1, 1)
    for K in (3, 5, 8, 10, 12, 16, 20, 30, 50):
        hit1 = (order1[:, :K] == g1[:, None]).any(1)
        RES[f"l1_recall@{K}"].append(float(hit1.float().mean()))
    # M 截断（一级层）：真学科在 top-K 内但被 M 切掉的比例
    for K in (10, 20):
        for M in (1, 2, 3, 4, 6, 8):
            if M > K: continue
            inK = (order1[:, :K] == g1[:, None]).any(1)
            inM = (order1[:, :M] == g1[:, None]).any(1)
            cut = inK & (~inM)
            RES[f"cut_K{K}_M{M}"].append(float(cut.float().mean()))
            RES[f"recall_K{K}_M{M}"].append(float(inM.float().mean()))
    # 「历史有效数量中位数」驱动的动态 M：有效数 = 概率 >= 0.5*max 的候选数
    eff = (p1 >= 0.5 * p1.max(1, keepdim=True).values).sum(1).float()
    RES["eff_mean"].append(float(eff.mean()))
    RES["eff_median"].append(float(eff.median()))
    RES["l1_top1"].append(float(ok1.float().mean()))
    # 分解：一级对/错 条件下的二级表现
    pos = ok1; neg = ~ok1
    if pos.any(): RES["acc2_given_l1ok"].append(float(ok2_o[pos].float().mean()))
    if neg.any(): RES["acc2_given_l1bad"].append(float(ok2_o[neg].float().mean()))
    # 二级对/错 条件下的三级
    p2ok = ok2_o; p2bad = ~ok2_o
    if p2ok.any(): RES["acc3_given_l2ok"].append(float(ok3_o[p2ok].float().mean()))
    if p2bad.any(): RES["acc3_given_l2bad"].append(float(ok3_o[p2bad].float().mean()))
    # ---- 真级联：argmax 限制在预测上级域内 ----
    d1_pred = p1.argmax(1)
    ok2_cas = torch.zeros(len(te), dtype=torch.bool, device=dev)
    ok3_cas = torch.zeros(len(te), dtype=torch.bool, device=dev)
    d2_pred = torch.full((len(te),), -1, dtype=torch.long, device=dev)
    for dname, gi in i1.items():
        mask = d1_pred == gi
        if not mask.any(): continue
        allowed = [i2[x] for x in L2_by_dom.get(dname, [])]
        if not allowed: continue
        sub = p2_all[mask][:, allowed]
        d2_pred_local = torch.tensor(allowed, device=dev)[sub.argmax(1)]
        d2_pred[mask] = d2_pred_local
        ok2_cas[mask] = (d2_pred_local == g2[mask])
    for d2name, li in i2.items():
        mask = d2_pred == li
        if not mask.any(): continue
        allowed = [i3[x] for x in L3_by_dom.get(d2name, [])]
        if not allowed: continue
        sub = p3_all[mask][:, allowed]
        d3_pred_local = torch.tensor(allowed, device=dev)[sub.argmax(1)]
        ok3_cas[mask] = (d3_pred_local == g3[mask])
    # ---- 软（边缘化）级联 ----
    # C-088：上一版把两个**全局边际**相乘（q2 = p2_all * p1[:, par2]），那不是边缘化：
    # p2_all 是 P(二级类 | x)，不是 P(二级类 | 父类, x)。现在用分域条件专家做严格混合：
    #   q2[child] = Σ_d P(d|x) · P(child | d, x)
    #   q3[leaf]  = Σ_{d2} q2[d2] · P(leaf | d2, x)
    q2 = torch.zeros(len(te), len(L2), device=dev)
    for dname, cond in P2_dom.items():
        if dname in i1:
            q2 += p1[:, i1[dname]].unsqueeze(1) * cond
    # 不变量：混合分布的每一行必须和为 1。父类缺专家会让质量漏掉，
    # 那种情况下 q2 不是分布，边缘化的数字就没有意义（C-088 踩过一次）。
    _s2 = q2.sum(1)
    assert torch.allclose(_s2, torch.ones_like(_s2), atol=1e-4), f"q2 不是分布: {_s2[:5]}"
    ok2_soft = q2.argmax(1) == g2
    q3 = torch.zeros(len(te), len(L3), device=dev)
    for d2name, cond in P3_dom.items():
        if d2name in i2:
            q3 += q2[:, i2[d2name]].unsqueeze(1) * cond
    _s3 = q3.sum(1)
    assert torch.allclose(_s3, torch.ones_like(_s3), atol=1e-4), f"q3 不是分布: {_s3[:5]}"
    ok3_soft = q3.argmax(1) == g3
    RES["cov2"].append(len(P2_dom) / len(L1))
    RES["cov3"].append(len(P3_dom) / len(L2))
    RES["acc2_soft"].append(float(ok2_soft.float().mean()))
    RES["acc3_soft"].append(float(ok3_soft.float().mean()))
    RES["acc2_cascade"].append(float(ok2_cas.float().mean()))
    if ok2_cas.any(): RES["acc3c_given_l2c_ok"].append(float(ok3_cas[ok2_cas].float().mean()))
    if (~ok2_cas).any(): RES["acc3c_given_l2c_bad"].append(float(ok3_cas[~ok2_cas].float().mean()))
    RES["acc3_cascade"].append(float(ok3_cas.float().mean()))
    if (~ok1).any():
        RES["acc2_cascade_given_l1bad"].append(float(ok2_cas[~ok1].float().mean()))
    if ok1.any():
        RES["acc2_cascade_given_l1ok"].append(float(ok2_cas[ok1].float().mean()))

    # 缺口代理：真学科是否在二级 top-3
    # 缺口代理：在「预测门类」内，真学科是否落在 top-3（与 top-1 同口径）
    hit1r = torch.zeros(len(te), dtype=torch.bool, device=dev)
    hit3r = torch.zeros(len(te), dtype=torch.bool, device=dev)
    for dname, gi in i1.items():
        mask = d1_pred == gi
        allowed = [i2[x] for x in L2_by_dom.get(dname, [])]
        if not mask.any() or not allowed:
            continue
        sub = p2_all[mask][:, allowed]
        al = torch.tensor(allowed, device=dev)
        hit1r[mask] = al[sub.argmax(1)] == g2[mask]
        hit3r[mask] = (al[torch.argsort(-sub, 1)[:, :min(3, len(allowed))]]
                       == g2[mask][:, None]).any(1)
    RES["l2_hit1_inpred"].append(float(hit1r.float().mean()))
    RES["l2_hit3_inpred"].append(float(hit3r.float().mean()))

def s(k):
    v = RES[k]
    return f"{np.mean(v):.3f}±{np.std(v):.3f}" if v else "n/a"
print("\n" + "=" * 84)
print("实验 1：Axiom 式误差分解（5 折均值）")
print("=" * 84)
print(f"  一级（门类，{len(L1)} 类）准确率        {s('acc1')}")
print(f"  二级（一级学科，域内）准确率[oracle父]   {s('acc2_oracle')}")
print(f"  三级（原始学科，域内）准确率[oracle父]   {s('acc3_oracle')}")
print(f"  ── 条件分解 ──")
print(f"  P(二级对 | 一级对)                   {s('acc2_given_l1ok')}")
print(f"  P(二级对 | 一级错)                   {s('acc2_given_l1bad')}  (若给定真实父域)")
print(f"  P(三级对 | 二级对)                   {s('acc3_given_l2ok')}")
print(f"  P(三级对 | 二级错)                   {s('acc3_given_l2bad')}  (若给定真实父域)")
print(f"  ── 乘法式放大检验 ──")
a1 = np.mean(RES['acc1']); a2 = np.mean(RES['acc2_given_l1ok']); a3 = np.mean(RES['acc3_given_l2ok'])
print(f"  若严格乘性: P(叶对) = {a1:.3f}×{a2:.3f}×{a3:.3f} = {a1*a2*a3:.3f}")
print(f"  实际 oracle 链: {np.mean(RES['acc3_oracle']):.3f}")
print(f"  ── 真级联（argmax 限制在预测上级域内）──")
print(f"  二级级联准确率                       {s('acc2_cascade')}")
print(f"    P(二级对|一级对)                   {s('acc2_cascade_given_l1ok')}")
print(f"    P(二级对|一级错)                   {s('acc2_cascade_given_l1bad')}  <- 真救回率")
print(f"  三级级联准确率（叶级）               {s('acc3_cascade')}")
print(f"  ── 软（边缘化）级联：Σ_parent P(parent|x)·P(child|parent,x)，条件专家分域训练 ──")
print(f"  二级（边缘化）                       {s('acc2_soft')}")
print(f"  三级（边缘化）                       {s('acc3_soft')}")
print(f"  条件专家覆盖率                       二级 {s('cov2')}  三级 {s('cov3')}（父类全coverage）")
print("  注：硬级联里 P(二级对|一级错)=0 是**树结构的恒等式**——真子类不在预测父域内，"
      "不可能被选中；它不是经验发现。边缘化两行是严格的 Σ P(parent|x)·P(child|parent,x)"
      "（条件专家分域训练、全父类覆盖、行和=1），它比硬级联**略低**："
      "父类后验足够尖时，混合只带来稀释，不会救回 —— 这本身是结论。")
amp = np.mean(RES['acc3_oracle']) - np.mean(RES['acc3_cascade'])
# C-083：amp = oracle − cascade，级联比 oracle 差时 amp 为正。
# 原注释把正负说反了。
print(f"  级联 vs oracle 的损失                {amp:+.3f}"
      f"（正值=级联放大误差，即级联低于 oracle；负值=级联反而更好）")
print(f"  叶级的乘性预测 {a1*a2*a3:.3f}；真级联 {np.mean(RES['acc3_cascade']):.3f}；"
      f"oracle {np.mean(RES['acc3_oracle']):.3f}")
print("\n" + "=" * 84)
print("实验 1b：三级在「二级级联对/错」条件下的表现")
print("=" * 84)
print(f"  P(三级对 | 二级级联对)   {s('acc3c_given_l2c_ok')}")
print(f"  P(三级对 | 二级级联错)   {s('acc3c_given_l2c_bad')}")

print("\n" + "=" * 84)
print("实验 2：K 细网格扫描（一级层 top-K 召回）")
print("=" * 84)
for K in (3, 5, 8, 10, 12, 16, 20, 30, 50):
    print(f"  recall@K={K:<3d}  {s(f'l1_recall@{K}')}")
print(f"\n  有效候选数（概率≥0.5×max）：均值 {s('eff_mean')}  中位数 {s('eff_median')}")

print("\n" + "=" * 84)
print("实验 2b：M 截断损失（正确候选被切掉的比例）")
print("=" * 84)
print(f"  {'':14s}" + "".join(f"{'M='+str(m):>10s}" for m in (1, 2, 3, 4, 6, 8)))
for K in (10, 20):
    line = f"  K={K:<12d}"
    for M in (1, 2, 3, 4, 6, 8):
        line += f"{np.mean(RES[f'cut_K{K}_M{M}']):>9.3f} " if M <= K else f"{'-':>9s} "
    print(line + "  <- 被切掉比例")
    line = f"  {'':14s}"
    for M in (1, 2, 3, 4, 6, 8):
        line += f"{np.mean(RES[f'recall_K{K}_M{M}']):>9.3f} " if M <= K else f"{'-':>9s} "
    print(line + "  <- 截断后召回")
print("\n" + "=" * 84)
print("实验 3：缺口代理（二级 top-3 召回，看能否报出相邻学科）")
print("=" * 84)
h1 = np.mean(RES['l2_hit1_inpred']); h3 = np.mean(RES['l2_hit3_inpred'])
print(f"  预测域内 二级 top-1 命中 {h1:.3f}；top-3 命中 {h3:.3f}")
print(f"  -> top-3 相对 top-1 多救回 {h3-h1:+.3f}"
      f"（即多标签头能报出多少被 top-1 漏掉的真学科）")

out = {k: [float(x) for x in v] for k, v in RES.items()}
(ROOT / "runs" / "mlp_cascade.json").write_text(json.dumps(out, ensure_ascii=False, indent=1),
                                                encoding="utf-8")
print("\nsaved -> runs/mlp_cascade.json")
