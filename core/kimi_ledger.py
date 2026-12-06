from __future__ import annotations
from .paths import SECRETS
"""Kimi 持久预算账本（跨 run 累计）。

C-030：原预算闸是每个进程各自 400k token，挡不住多次 run 的累计支出。
用户额度仅剩 4.7 元，必须跨进程记账并在超限前拒绝调用。
"""
import json
import pathlib
import threading

LEDGER = SECRETS / "kimi_usage.json"
_LOCK = threading.Lock()

# Kimi 官方价目未核对，按保守上界估算（宁可高估）
PRICE_CNY_PER_MTOK = {"prompt": 4.0, "completion": 16.0, "status": "UNVERIFIED_CONSERVATIVE"}


def _load() -> dict:
    if LEDGER.exists():
        try:
            return json.loads(LEDGER.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"prompt_tokens": 0, "completion_tokens": 0, "calls": 0, "by_run": {}}


def _save(d: dict) -> None:
    LEDGER.parent.mkdir(parents=True, exist_ok=True)
    LEDGER.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")


def spent_cny(d: dict) -> float:
    return (d["prompt_tokens"] * PRICE_CNY_PER_MTOK["prompt"]
            + d["completion_tokens"] * PRICE_CNY_PER_MTOK["completion"]) / 1e6


def status(budget_cny: float) -> dict:
    d = _load()
    s = spent_cny(d)
    return {"prompt_tokens": d["prompt_tokens"], "completion_tokens": d["completion_tokens"],
            "calls": d["calls"], "spent_cny_est": round(s, 4),
            "budget_cny": budget_cny, "remaining_cny_est": round(budget_cny - s, 4),
            "price": PRICE_CNY_PER_MTOK}


def check(budget_cny: float, reserve_cny: float = 0.3) -> None:
    """调用前检查；已用额度逼近预算则抛错。"""
    s = status(budget_cny)
    if s["remaining_cny_est"] <= reserve_cny:
        raise RuntimeError(
            f"KIMI BUDGET: 已用约 {s['spent_cny_est']} 元 / 预算 {budget_cny} 元，"
            f"剩余 {s['remaining_cny_est']} 元（保留 {reserve_cny}）——拒绝继续调用")


def record(run_id: str, prompt_tokens: int, completion_tokens: int) -> dict:
    with _LOCK:
        d = _load()
        d["prompt_tokens"] += int(prompt_tokens)
        d["completion_tokens"] += int(completion_tokens)
        d["calls"] += 1
        r = d["by_run"].setdefault(run_id, {"prompt_tokens": 0, "completion_tokens": 0, "calls": 0})
        r["prompt_tokens"] += int(prompt_tokens)
        r["completion_tokens"] += int(completion_tokens)
        r["calls"] += 1
        _save(d)
        return d
