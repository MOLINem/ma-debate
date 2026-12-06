from __future__ import annotations
"""模型适配层（占位符版）。无网络、无 key 即可跑通全链路。

口径一约束：本地模型按影子价格计入成本，绝不记 0。
"""
import hashlib
import math
import time
from dataclasses import dataclass
from typing import Callable, Optional, Sequence

from . import cost as cost_mod
from .cost import ModelPrice, call_cost
from .schema import CallRec, now_utc

TOKENS_PER_CHAR = 1.0 / 3.5


def est_tokens(text: str) -> int:
    return max(1, int(math.ceil(len(text) * TOKENS_PER_CHAR)))


PRICE_TABLE: dict[str, ModelPrice] = {
    "PLACEHOLDER_PRIMARY": ModelPrice(
        model_key="PLACEHOLDER_PRIMARY", vendor="placeholder", model_family="primary",
        params_b=70, alpha_usd_per_mtok=0.55, beta_usd_per_mtok=2.19, is_local=False),
    "PLACEHOLDER_SECOND": ModelPrice(
        model_key="PLACEHOLDER_SECOND", vendor="placeholder2", model_family="second",
        params_b=32, alpha_usd_per_mtok=0.14, beta_usd_per_mtok=0.28, is_local=False),
    "PLACEHOLDER_THIRD": ModelPrice(
        model_key="PLACEHOLDER_THIRD", vendor="placeholder3", model_family="third",
        params_b=13, alpha_usd_per_mtok=0.07, beta_usd_per_mtok=0.14, is_local=False),
    "PLACEHOLDER_LOCAL7B": ModelPrice(
        model_key="PLACEHOLDER_LOCAL7B", vendor="local", model_family="qwen7b",
        params_b=7, alpha_usd_per_mtok=0.0, beta_usd_per_mtok=0.0, is_local=True),
}

API_POOL = [m for m in PRICE_TABLE.values() if not m.is_local]


def _h(*parts: object) -> int:
    h = hashlib.sha256()
    for p in parts:
        h.update(str(p).encode("utf-8"))
        h.update(b"\x00")
    return int.from_bytes(h.digest()[:8], "big")


def stub_responder(model_key: str, prompt: str, qid: str, role: str, round_: int) -> str:
    """确定性占位回答：同一 (model, prompt) 永远同一输出，可复现。"""
    r = _h(model_key, prompt, role, round_) % 1000
    if role == "router":
        return "cand: " + ",".join(f"agent{i}" for i in range(8))
    if role == "judge":
        return f"{r / 1000.0:.4f}"
    if role == "agent":
        return f"ANSWER: {r}"
    return f"placeholder output {r}"


Responder = Callable[[str, str, str, str, int], str]


@dataclass
class LLMResult:
    text: str
    rec: CallRec


class LLM:
    """统一调用口。所有上层只依赖这里，屏蔽厂商差异（占位符阶段完全无 IO）。"""

    def __init__(self, run_id: str, responder: Optional[Responder] = None,
                 latency_ms: int = 800, fail_rate: float = 0.0, seed: int = 20260501):
        self.run_id = run_id
        self.responder = responder or stub_responder
        self.latency_ms = latency_ms
        self.fail_rate = fail_rate
        self._seq = 0
        self._rng_state = seed

    def call(self, qid: str, role: str, round_: int, model_key: str,
             prompt: str, system: str = "") -> LLMResult:
        price = PRICE_TABLE[model_key]
        self._seq += 1
        call_id = f"{qid}:{role}:{round_}:{self._seq}"
        self._rng_state = _h(self._rng_state, call_id) % (2 ** 31)
        failed = (self._rng_state % 1000) / 1000.0 < self.fail_rate
        in_tok = est_tokens(system + prompt)
        if failed:
            txt = ""
            out_tok = 0
            ok = False
            err = "PLACEHOLDER_ERROR"
        else:
            txt = self.responder(model_key, prompt, qid, role, round_)
            out_tok = est_tokens(txt)
            ok = True
            err = None
        c = call_cost(price, in_tok, out_tok, API_POOL)
        rec = CallRec(
            run_id=self.run_id, call_id=call_id, qid=qid, round=round_, role=role,
            model_key=model_key, cluster_id=price.cluster_id, is_local=price.is_local,
            in_tokens=in_tok, out_tokens=out_tok, cost_usd=c,
            latency_ms=self.latency_ms, ok=ok, error=err, attempt=1, ts=now_utc())
        return LLMResult(text=txt, rec=rec)


def price_table_dump() -> dict:
    out = {}
    for k, m in PRICE_TABLE.items():
        a, b = cost_mod.effective_price(m, API_POOL)
        out[k] = {"vendor": m.vendor, "model_family": m.model_family,
                  "params_b": m.params_b, "cluster_id": m.cluster_id,
                  "is_local": m.is_local,
                  "alpha_usd_per_mtok": a, "beta_usd_per_mtok": b,
                  "alpha_is_shadow": m.is_local, "beta_is_shadow": m.is_local}
    return out
