"""跨进程花费账本 + 硬闸（PREREG §4：总预算上限 ¥100；单价 UNVERIFIED）。

对照 core/kimi_ledger.py 的结构：读写一个 JSON 文件，累计 cost_usd，超限拒调。
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_PATH = ROOT / "runs" / "_ledger.json"


class Ledger:
    def __init__(self, path=None, limit_usd: float = 13.8):
        self.path = Path(path) if path else DEFAULT_PATH
        self.limit_usd = float(limit_usd)
        self.data = {"spent_usd": 0.0, "calls": 0, "runs": {}, "updated": None}
        if self.path.exists():
            try:
                self.data = json.loads(self.path.read_text(encoding="utf-8"))
            except Exception:
                pass

    @property
    def spent(self) -> float:
        return float(self.data.get("spent_usd", 0.0))

    def would_exceed(self, usd: float) -> bool:
        return (self.spent + float(usd)) > self.limit_usd

    def add(self, usd: float, run_id: str = "?", n: int = 1):
        self.data["spent_usd"] = self.spent + float(usd)
        self.data["calls"] = int(self.data.get("calls", 0)) + int(n)
        r = self.data.setdefault("runs", {})
        r[run_id] = r.get(run_id, 0.0) + float(usd)
        self.data["updated"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self.data, ensure_ascii=False, indent=1),
                             encoding="utf-8")

    def check_or_raise(self, usd: float, run_id: str = "?"):
        if self.would_exceed(usd):
            raise RuntimeError(
                f"spend cap reached: spent={self.spent:.4f}+{usd:.4f} > limit={self.limit_usd:.4f} USD")