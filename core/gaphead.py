# -*- coding: utf-8 -*-
"""缺口头：从题目文本预测「实际需要哪些门类」，替换原来精度 6.2% 的精确匹配。"""
from .paths import ROOT
import pathlib, json
import numpy as np, torch, torch.nn as nn

ROOT = ROOT
_CK = ROOT / "models" / "gate-mtl" / "gap_head.pt"

class _Head(nn.Module):
    def __init__(s, di, no, h=384):
        super().__init__()
        s.n = nn.Sequential(nn.Linear(di, h), nn.GELU(), nn.Dropout(0.2),
                            nn.Linear(h, h // 2), nn.GELU(), nn.Dropout(0.2),
                            nn.Linear(h // 2, no))
    def forward(s, x):
        return s.n(x)

class GapHead:
    """单例封装；首次调用时加载权重。"""
    _inst = None
    def __init__(self, device="cuda"):
        ck = torch.load(_CK, map_location=device)
        self.doors = ck["doors"]
        self.cv = ck.get("cv", {})
        self.n_train = ck.get("n_train", 0)
        self.m = _Head(512, len(self.doors)).to(device)
        self.m.load_state_dict(ck["state_dict"]); self.m.eval()
        self.device = device

    @classmethod
    def get(cls, device="cuda"):
        if cls._inst is None:
            cls._inst = cls(device)
        return cls._inst

    @torch.no_grad()
    def predict(self, text, top=3, thr=0.0):
        """返回 (门类列表, 分数字典)。thr 低是因为 BCE 概率被压缩。"""
        from core import project
        v = project.embed([text[:600]])[0]
        x = torch.tensor(v, dtype=torch.float32, device=self.device).unsqueeze(0)
        p = torch.sigmoid(self.m(x))[0].cpu().numpy()
        order = np.argsort(-p)
        sel = [self.doors[i] for i in order[:top] if p[i] > thr]
        if not sel:
            sel = [self.doors[int(order[0])]]
        return sel, {self.doors[i]: float(p[i]) for i in order}
