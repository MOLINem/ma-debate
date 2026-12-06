from __future__ import annotations
from .paths import SECRETS
"""Moonshot(Kimi) 适配层 —— 第二个异构簇。

实测契约（.secrets/kimi_probe 记录）：
  - 可用模型：kimi-k3 / kimi-k3.1-pro（本项目只用 kimi-k3，省着用）
  - **temperature 与思考模式强绑**：开思考只能 1；关思考只能 0.6
  - 关思考合法参数：thinking={"type":"disabled"} 或 reasoning_effort="none"
  - 关思考后 prompt 93->26、completion 51->8（约 3.6x 省）
  - **有限流**：连发 4 次即 HTTP 429 -> 必须退避
"""
import json
import pathlib
import time
from dataclasses import dataclass

import httpx

BASE = "https://api.moonshot.cn/v1"
MODEL = "kimi-k3"
TEMP_NO_THINK = 0.6
TEMP_THINK = 1.0

PRICE = {MODEL: {"alpha_usd_per_mtok": 0.0, "beta_usd_per_mtok": 0.0,
                 "price_status": "UNVERIFIED"}}


def load_key(name: str = "kimi") -> str:
    p = SECRETS / f"{name}.key"
    k = [l.strip() for l in p.read_text(encoding="utf-8").splitlines() if l.strip()][-1]
    if not k.startswith("sk-"):
        raise ValueError("key file malformed")
    return k


def mask(k: str) -> str:
    return k[:8] + "..." + k[-4:] if len(k) > 14 else "***"


@dataclass
class Usage:
    prompt_tokens: int = 0
    completion_tokens: int = 0
    reasoning_tokens: int = 0

    @classmethod
    def from_api(cls, u: dict):
        det = (u or {}).get("completion_tokens_details") or {}
        return cls((u or {}).get("prompt_tokens", 0) or 0,
                   (u or {}).get("completion_tokens", 0) or 0,
                   det.get("reasoning_tokens", 0) or 0)


class KimiClient:
    # C-030：改为跨 run 持久记账（元为单位），不再用单进程 token 上限
    BUDGET_CNY = 4.7
    RUN_ID = "adhoc"

    def __init__(self, model: str = MODEL, timeout: float = 180.0,
                 min_interval_s: float = 1.2, max_retry: int = 6,
                 budget_total_tokens: int | None = None):
        if "pro" in model:
            raise ValueError("kimi-k3.1-pro 不在本项目使用范围（省着用）")
        self.model = model
        self.key = load_key()
        self.h = {"Authorization": f"Bearer {self.key}", "Content-Type": "application/json"}
        self.c = httpx.Client(timeout=timeout)
        self.min_interval_s = min_interval_s
        self.max_retry = max_retry
        self._last = 0.0
        self.calls = 0
        self.retries = 0
        self.total = Usage()
        self.last_latency_ms = 0
        self.last_finish = None
        from . import kimi_ledger as _L
        self._L = _L
        self.budget_cny = self.BUDGET_CNY
        self.budget_tripped = False

    @property
    def used_tokens(self) -> int:
        return self.total.prompt_tokens + self.total.completion_tokens

    def budget_status(self) -> dict:
        return self._L.status(self.budget_cny)

    def remaining_tokens(self) -> int:
        return -1 if self.budget_tripped else 10 ** 9

    def _throttle(self):
        dt = time.time() - self._last
        if dt < self.min_interval_s:
            time.sleep(self.min_interval_s - dt)

    def chat(self, messages, max_tokens: int = 1500, temperature: float = TEMP_NO_THINK):
        body = {"model": self.model, "messages": messages, "temperature": temperature,
                "max_tokens": max_tokens, "stream": False,
                "thinking": {"type": "disabled"}}
        try:
            self._L.check(self.budget_cny)
        except RuntimeError:
            self.budget_tripped = True
            raise
        backoff = 2.0
        for attempt in range(1, self.max_retry + 1):
            self._throttle()
            t0 = time.time()
            r = self.c.post(f"{BASE}/chat/completions", headers=self.h, json=body)
            self._last = time.time()
            self.last_latency_ms = int((time.time() - t0) * 1000)
            if r.status_code == 200:
                j = r.json()
                msg = j["choices"][0]["message"]
                if msg.get("reasoning_content"):
                    raise RuntimeError("thinking NOT disabled - refusing silent billing")
                us = Usage.from_api(j.get("usage"))
                self.calls += 1
                self.total.prompt_tokens += us.prompt_tokens
                self.total.completion_tokens += us.completion_tokens
                self.last_finish = j["choices"][0].get("finish_reason")
                self._L.record(self.RUN_ID, us.prompt_tokens, us.completion_tokens)
                return msg.get("content") or "", us
            if r.status_code == 429:
                self.retries += 1
                time.sleep(backoff)
                backoff = min(backoff * 1.8, 60)
                continue
            raise RuntimeError(f"HTTP {r.status_code}: {r.text[:200]}")
        raise RuntimeError(f"rate limited after {self.max_retry} retries")

    def close(self):
        self.c.close()
