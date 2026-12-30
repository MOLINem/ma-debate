"""门控训练（题面文本特征，N=1024 字符 + <pad>；数据来自 runs/gate_features/）。

主任务：4 分类（难/异常/中间/简单）。
另出：二分类「云都错」(难+异常) 与「C1 错」；并给阈值表 + 选择性辩论的策略评估（触发题用 C2，否则用 C1）。

用法：
  python scripts\train_gate_text.py --dry-run
  python scripts\train_gate_text.py                       # 默认 tfidf_lr
  python scripts\train_gate_text.py --backend charcnn --epochs 12
输出：runs\gate_text\report.json, oof.csv, confusion.txt, model.joblib(仅 tfidf_lr)
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def jl(p):
    return [json.loads(l) for l in Path(p).read_text(encoding="utf-8").splitlines() if l.strip()]


def load():
    rows = jl(ROOT / "runs" / "gate_features" / "gate_features.jsonl")
    c1 = {d["qid"]: d for d in jl(ROOT / "runs" / "arm600-c1-k8" / "questions.jsonl")}
    c2 = {d["qid"]: d for d in jl(ROOT / "runs" / "arm600-c2-k8" / "questions.jsonl")}
    qids = [r["qid"] for r in rows]
    texts = [r["padded_text"] for r in rows]
    y4 = [r["label"] for r in rows]
    ok1 = np.array([1 if c1[q].get("correct") is True else 0 for q in qids])
    ok2 = np.array([1 if c2[q].get("correct") is True else 0 for q in qids])
    return rows, qids, texts, y4, ok1, ok2


def thresh_report(p, ok1, ok2, tag):
    """按阈值 τ：触发=预测为1；触发题用 C2 的答案，否则用 C1。"""
    lines = []
    for tau in (0.05, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9):
        trig = p >= tau
        if trig.sum() == 0:
            continue
        acc = np.where(trig, ok2, ok1).mean()
        prec = (1 - ok1)[trig].mean()
        lines.append({"tau": tau, "trigger_rate": round(float(trig.mean()), 3),
                      "prec_wrong": round(float(prec), 3),
                      "hybrid_acc": round(float(acc), 4),
                      "delta_pt": round(float(acc - ok1.mean()) * 100, 2)})
    return lines


def run_tfidf(texts, y4, ok1, ok2, cv, seed, class_weight):
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    from sklearn.model_selection import StratifiedKFold
    from sklearn.metrics import accuracy_score, f1_score, classification_report, roc_auc_score, confusion_matrix

    classes = ["难", "异常", "中间", "简单"]
    y = np.array([classes.index(x) for x in y4])
    skf = StratifiedKFold(n_splits=cv, shuffle=True, random_state=seed)
    oof = np.zeros((len(y), len(classes)))
    for tr, va in skf.split(texts, y):
        vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(1, 3), max_features=50000, sublinear_tf=True)
        Xtr = vec.fit_transform([texts[i] for i in tr])
        Xva = vec.transform([texts[i] for i in va])
        clf = LogisticRegression(max_iter=2000, C=1.0, class_weight=class_weight)
        clf.fit(Xtr, y[tr])
        oof[va] = clf.predict_proba(Xva)
    pred = oof.argmax(1)
    rep = {"model": "tfidf_lr", "cv": cv,
           "acc": round(float(accuracy_score(y, pred)), 4),
           "macro_f1": round(float(f1_score(y, pred, average="macro")), 4),
           "confusion": confusion_matrix(y, pred).tolist(),
           "classes": classes,
           "classification_report": classification_report(y, pred, target_names=classes, digits=3, output_dict=True),
           "trivial_baseline_acc": round(max(Counter(y4).values()) / len(y4), 4)}
    # 二分类：云都错 = 难 or 异常
    y_cloud = np.array([1 if lab in ("难", "异常") else 0 for lab in y4])
    p_cloud = oof[:, 0] + oof[:, 1]
    rep["binary_cloud_both_wrong"] = {"base_rate": round(float(y_cloud.mean()), 3),
                                      "auc": round(float(roc_auc_score(y_cloud, p_cloud)), 4),
                                      "thresholds": thresh_report(p_cloud, ok1, ok2, "cloud")}
    y_c1 = (ok1 == 0).astype(int)
    p_c1 = 1.0 - oof[:, 3]  # 简单 -> 视为会做
    rep["binary_c1_wrong"] = {"base_rate": round(float(y_c1.mean()), 3),
                              "auc": round(float(roc_auc_score(y_c1, p_c1)), 4),
                              "thresholds": thresh_report(p_c1, ok1, ok2, "c1")}
    # 拟合全量模型并保存
    vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(1, 3), max_features=50000, sublinear_tf=True)
    X = vec.fit_transform(texts)
    clf = LogisticRegression(max_iter=2000, C=1.0, class_weight=class_weight).fit(X, y)
    return rep, oof, (vec, clf)


def run_charcnn(texts, y4, ok1, ok2, cv, seed, epochs, device="cpu"):
    import torch
    import torch.nn as nn
    from sklearn.model_selection import StratifiedKFold
    from sklearn.metrics import accuracy_score, f1_score, roc_auc_score, confusion_matrix

    classes = ["难", "异常", "中间", "简单"]
    S = 1024
    def enc(t):
        a = np.frombuffer(t[:S].ljust(S).encode("utf-8")[:S], dtype=np.uint8).astype(np.int64)
        a[a > 200] = 0
        return a
    X = np.stack([enc(t) for t in texts])
    y = np.array([classes.index(x) for x in y4])

    class Net(nn.Module):
        def __init__(self):
            super().__init__()
            self.emb = nn.Embedding(257, 48)
            self.conv = nn.Sequential(nn.Conv1d(48, 64, 5, padding=2), nn.ReLU(),
                                      nn.Conv1d(64, 64, 5, padding=2), nn.ReLU(),
                                      nn.AdaptiveMaxPool1d(1))
            self.drop = nn.Dropout(0.3)
            self.fc = nn.Linear(64, 4)
        def forward(self, x):
            h = self.emb(x).transpose(1, 2)
            h = self.conv(h).squeeze(-1)
            return self.fc(self.drop(h))

    skf = StratifiedKFold(n_splits=cv, shuffle=True, random_state=seed)
    oof = np.zeros((len(y), 4))
    for tr, va in skf.split(X, y):
        torch.manual_seed(seed)
        net = Net().to(device); opt = torch.optim.Adam(net.parameters(), lr=1e-3)
        lossf = nn.CrossEntropyLoss()
        xt = torch.tensor(X[tr], device=device); yt = torch.tensor(y[tr], device=device)
        for ep in range(epochs):
            net.train()
            perm = torch.randperm(len(xt))
            for i in range(0, len(xt), 32):
                idx = perm[i:i + 32]
                opt.zero_grad(); loss = lossf(net(xt[idx]), yt[idx]); loss.backward(); opt.step()
        net.eval()
        with torch.no_grad():
            oof[va] = torch.softmax(net(torch.tensor(X[va], device=device)), dim=1).cpu().numpy()
    pred = oof.argmax(1)
    rep = {"model": "charcnn", "cv": cv, "epochs": epochs,
           "acc": round(float(accuracy_score(y, pred)), 4),
           "macro_f1": round(float(f1_score(y, pred, average="macro")), 4),
           "confusion": confusion_matrix(y, pred).tolist(), "classes": classes,
           "trivial_baseline_acc": round(max(Counter(y4).values()) / len(y4), 4)}
    y_cloud = np.array([1 if lab in ("难", "异常") else 0 for lab in y4]); p_cloud = oof[:, 0] + oof[:, 1]
    rep["binary_cloud_both_wrong"] = {"base_rate": round(float(y_cloud.mean()), 3),
                                      "auc": round(float(roc_auc_score(y_cloud, p_cloud)), 4),
                                      "thresholds": thresh_report(p_cloud, ok1, ok2, "cloud")}
    return rep, oof, None




def run_attn(rows, texts, y4, ok1, ok2, cv, seed, epochs, d_model=64, nhead=4, layers=2, batch=16, lr=1.5e-3, max_len=1024, device="auto"):
    """字符级 Transformer + attention pooling（mask 掉 <pad> 区，用 raw_len）。"""
    import torch
    import torch.nn as nn
    from sklearn.model_selection import StratifiedKFold
    from sklearn.metrics import accuracy_score, f1_score, roc_auc_score, confusion_matrix

    dvc = ("cuda" if torch.cuda.is_available() else "cpu") if device == "auto" else device
    print(f"device={dvc} (cuda_available={torch.cuda.is_available()})", flush=True)
    classes = ["难", "异常", "中间", "简单"]
    chars = sorted({c for t in texts for c in t})
    stoi = {c: i + 2 for i, c in enumerate(chars)}   # 0=pad, 1=unk
    def enc(t):
        a = np.zeros(max_len, dtype=np.int64)
        for i, c in enumerate(t[:max_len]):
            a[i] = stoi.get(c, 1)
        return a
    X = np.stack([enc(t) for t in texts])
    lens = np.array([min(int(r.get("raw_len", len(t))), max_len) for r, t in zip(rows, texts)])
    y = np.array([classes.index(x) for x in y4])

    class Net(nn.Module):
        def __init__(self, V):
            super().__init__()
            self.emb = nn.Embedding(V, d_model, padding_idx=0)
            self.pos = nn.Parameter(torch.zeros(1, max_len, d_model))
            n_ = nn.TransformerEncoderLayer(d_model=d_model, nhead=nhead, dim_feedforward=d_model * 2,
                                            dropout=0.2, batch_first=True, norm_first=True)
            self.enc = nn.TransformerEncoder(n_, num_layers=layers)
            self.q = nn.Parameter(torch.zeros(1, 1, d_model))
            self.att = nn.MultiheadAttention(d_model, nhead, dropout=0.2, batch_first=True)
            self.drop = nn.Dropout(0.3)
            self.fc = nn.Linear(d_model, 4)
        def forward(self, x, mask):
            h = self.emb(x) + self.pos[:, :x.size(1)]
            h = self.enc(h, src_key_padding_mask=mask)
            q = self.q.expand(x.size(0), -1, -1)
            a, _ = self.att(q, h, h, key_padding_mask=mask)
            h = a.squeeze(1)
            return self.fc(self.drop(h))

    skf = StratifiedKFold(n_splits=cv, shuffle=True, random_state=seed)
    oof = np.zeros((len(y), 4))
    for fi, (tr, va) in enumerate(skf.split(X, y)):
        torch.manual_seed(seed + fi)
        net = Net(len(chars) + 2).to(dvc); opt = torch.optim.AdamW(net.parameters(), lr=lr, weight_decay=1e-2)
        lossf = nn.CrossEntropyLoss(label_smoothing=0.05)
        xt = torch.tensor(X[tr], device=dvc); yt = torch.tensor(y[tr], device=dvc); lt = torch.tensor(lens[tr], device=dvc)
        xva = torch.tensor(X[va], device=dvc); yva = torch.tensor(y[va], device=dvc)
        lva = torch.tensor(lens[va], device=dvc)
        best = None; best_loss = 1e9
        for ep in range(epochs):
            net.train(); perm = torch.randperm(len(xt), device=dvc)
            for i in range(0, len(xt), batch):
                idx = perm[i:i + batch]
                mask = torch.arange(max_len, device=dvc)[None, :] >= lt[idx][:, None]
                opt.zero_grad(); loss = lossf(net(xt[idx], mask), yt[idx]); loss.backward()
                torch.nn.utils.clip_grad_norm_(net.parameters(), 1.0); opt.step()
            net.eval()
            with torch.no_grad():
                mask_va = torch.arange(max_len, device=dvc)[None, :] >= lva[:, None]
                logits_va = net(xva, mask_va)
                vl = lossf(logits_va, yva).item()
            if vl < best_loss:
                best_loss = vl; best = torch.softmax(logits_va, 1).cpu().numpy().copy()
        oof[va] = best
        print(f"fold {fi+1}/{cv} val_nll={best_loss:.3f}", flush=True)
    pred = oof.argmax(1)
    rep = {"model": "attn_transformer", "cv": cv, "device": dvc, "d_model": d_model, "nhead": nhead, "layers": layers,
           "epochs": epochs,
           "acc": round(float(accuracy_score(y, pred)), 4),
           "macro_f1": round(float(f1_score(y, pred, average="macro")), 4),
           "confusion": confusion_matrix(y, pred).tolist(), "classes": classes,
           "trivial_baseline_acc": round(max(Counter(y4).values()) / len(y4), 4)}
    y_cloud = np.array([1 if lab in ("难", "异常") else 0 for lab in y4]); p_cloud = oof[:, 0] + oof[:, 1]
    rep["binary_cloud_both_wrong"] = {"base_rate": round(float(y_cloud.mean()), 3),
                                      "auc": round(float(roc_auc_score(y_cloud, p_cloud)), 4),
                                      "thresholds": thresh_report(p_cloud, ok1, ok2, "cloud")}
    y_c1 = (ok1 == 0).astype(int); p_c1 = 1.0 - oof[:, 3]
    rep["binary_c1_wrong"] = {"base_rate": round(float(y_c1.mean()), 3),
                              "auc": round(float(roc_auc_score(y_c1, p_c1)), 4),
                              "thresholds": thresh_report(p_c1, ok1, ok2, "c1")}
    return rep, oof, None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--backend", choices=["tfidf_lr", "charcnn", "attn"], default="tfidf_lr")
    ap.add_argument("--cv", type=int, default=5)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--epochs", type=int, default=12)
    ap.add_argument("--class-weight", default=None, help="例如 balanced；默认 None")
    ap.add_argument("--d-model", type=int, default=64)
    ap.add_argument("--nhead", type=int, default=4)
    ap.add_argument("--layers", type=int, default=2)
    ap.add_argument("--batch", type=int, default=16)
    ap.add_argument("--device", default="auto", choices=["auto", "cuda", "cpu"])
    ap.add_argument("--out", default="runs/gate_text")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    rows, qids, texts, y4, ok1, ok2 = load()
    if a.dry_run:
        print("n", len(rows), "labels", Counter(y4))
        print("text len set", set(len(t) for t in texts))
        print("c1 acc", ok1.mean(), "c2 acc", ok2.mean())
        return
    if a.backend == "tfidf_lr":
        rep, oof, fitted = run_tfidf(texts, y4, ok1, ok2, a.cv, a.seed, a.class_weight or None)
    elif a.backend == "charcnn":
        rep, oof, fitted = run_charcnn(texts, y4, ok1, ok2, a.cv, a.seed, a.epochs)
    else:
        rep, oof, fitted = run_attn(rows, texts, y4, ok1, ok2, a.cv, a.seed, a.epochs,
                                    d_model=a.d_model, nhead=a.nhead, layers=a.layers, batch=a.batch)

    out = ROOT / a.out; out.mkdir(parents=True, exist_ok=True)
    (out / "report.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
    with (out / "oof.csv").open("w", encoding="utf-8") as f:
        f.write("qid,label,ok_c1,ok_c2,p_难,p_异常,p_中间,p_简单\n")
        for i, q in enumerate(qids):
            f.write(f"{q},{y4[i]},{int(ok1[i])},{int(ok2[i])},{oof[i,0]:.4f},{oof[i,1]:.4f},{oof[i,2]:.4f},{oof[i,3]:.4f}\n")
    if fitted is not None:
        import joblib
        joblib.dump(fitted, out / "model.joblib")
    print(json.dumps({k: v for k, v in rep.items() if k not in ("classification_report",)}, ensure_ascii=False, indent=1)[:2000])


if __name__ == "__main__":
    main()