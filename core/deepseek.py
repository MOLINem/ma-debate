from __future__ import annotations
from .paths import SECRETS
"""DeepSeek 真实适配层（v1.0.0）。

硬约束（已实测，见 .secrets/thinking_probe.json）：
  - 仅用 deepseek-flash
  - 必须 thinking={"type":"disabled"}；enable_thinking / chat_template_kwargs 会被静默忽略
  - 若响应仍含 reasoning_content，直接抛错（不允许静默计费）
口径一相关：
  - usage 含 prompt_cache_hit_tokens / prompt_cache_miss_tokens / reasoning_tokens
  - 单档 alpha 会算错真账，必须双档（cache_hit / cache_miss）+ reasoning 单列
"""
import json
import pathlib
import time
from dataclasses import dataclass
from typing import Optional

try:
    import httpx
except ImportError as _e:  # pragma: no cover
    raise ImportError(
        "core.deepseek 需要 httpx。安装：pip install httpx"
        "（或 pip install -r requirements.txt）") from _e

BASE = "https://api.deepseek.com"
MODEL_FLASH = "deepseek-flash"

# 价格未经验证：DeepSeek 官方价目页需人工核对后填入，并改 price_status。
# 在此之前一律标 unverified，成本数字不得进论文。
PRICE = {
    "deepseek-flash": {
        "alpha_cache_miss_usd_per_mtok": 0.14,
        "alpha_cache_hit_usd_per_mtok": 0.014,
        "beta_usd_per_mtok": 0.28,
        "price_status": "UNVERIFIED",
        "source": "placeholder ratio 1:0.1:2 — 需按官方价目页核对",
    }
}


def load_key(name: str = "deepseek") -> str:
    """优先读环境变量 MA_KEY_<NAME>，其次读 .secrets/<name>.key。
    开源版本推荐用环境变量，避免把密钥写进仓库。"""
    import os
    k = os.environ.get("MA_KEY_" + name.upper(), "").strip()
    if not k:
        p = SECRETS / f"{name}.key"
        if not p.exists():
            raise FileNotFoundError(
                "no key: set MA_KEY_%s or create %s" % (name.upper(), p))
        lines = [l.strip() for l in p.read_text(encoding="utf-8").splitlines()
                 if l.strip() and not l.strip().startswith("#")]
        k = lines[-1] if lines else ""
    if not k.startswith("sk-"):
        raise ValueError("key missing or malformed (expect sk-...)")
    return k


def mask(k: str) -> str:
    return k[:7] + "..." + k[-4:] if len(k) > 12 else "***"


@dataclass
class Usage:
    prompt_tokens: int = 0
    completion_tokens: int = 0
    reasoning_tokens: int = 0
    cache_hit_tokens: int = 0
    cache_miss_tokens: int = 0

    @classmethod
    def from_api(cls, u: dict) -> "Usage":
        det_c = (u.get("completion_tokens_details") or {})
        return cls(prompt_tokens=u.get("prompt_tokens", 0),
                   completion_tokens=u.get("completion_tokens", 0),
                   reasoning_tokens=det_c.get("reasoning_tokens", 0) or 0,
                   cache_hit_tokens=u.get("prompt_cache_hit_tokens", 0) or 0,
                   cache_miss_tokens=u.get("prompt_cache_miss_tokens", 0) or 0)


def cost_from_usage(model: str, us: Usage) -> float:
    """按 token 计价。

    v1.2.0：修正缓存命中时把整个 prompt 再按 miss 价计一遍的重复计费。
    旧式 `miss = us.cache_miss_tokens if us.cache_miss_tokens else us.prompt_tokens`
    在"全部命中"（miss=0, hit=prompt）时取到 prompt_tokens，
    于是同一批 token 既按 hit 价收一次、又按 miss 价收一次。
    """
    p = PRICE[model]
    if us.cache_hit_tokens or us.cache_miss_tokens:
        miss = us.cache_miss_tokens
        hit = us.cache_hit_tokens
        # 两字段都没填全时，用 prompt_tokens 兜住差额，保证总量守恒
        gap = us.prompt_tokens - miss - hit
        if gap > 0:
            miss += gap
    else:
        miss, hit = us.prompt_tokens, 0
    return (miss * p["alpha_cache_miss_usd_per_mtok"] / 1e6
            + hit * p["alpha_cache_hit_usd_per_mtok"] / 1e6
            + us.completion_tokens * p["beta_usd_per_mtok"] / 1e6)


def weighted_tokens(us: Usage, gamma: float = 2.0) -> float:
    """价格无关的等成本代理：输入 token + gamma*输出 token。gamma = beta/alpha。"""
    return us.prompt_tokens + gamma * us.completion_tokens


class DeepSeekClient:
    def __init__(self, model: str = MODEL_FLASH, timeout: float = 180.0):
        if "flash" not in model:
            raise ValueError("only flash models allowed in this project")
        self.model = model
        self.key = load_key()
        self.h = {"Authorization": f"Bearer {self.key}", "Content-Type": "application/json"}
        self.c = httpx.Client(timeout=timeout)
        self.calls = 0
        self.total_cost = 0.0
        self.last_finish_reason = None

    def chat(self, messages: list[dict], temperature: float = 0.0,
             max_tokens: int = 1024) -> tuple[str, Usage, float]:
        body = {"model": self.model, "messages": messages,
                "temperature": temperature, "max_tokens": max_tokens,
                "stream": False,
                "thinking": {"type": "disabled"}}
        t0 = time.time()
        r = self.c.post(f"{BASE}/chat/completions", headers=self.h, json=body)
        lat = int((time.time() - t0) * 1000)
        if r.status_code != 200:
            raise RuntimeError(f"HTTP {r.status_code}: {r.text[:300]}")
        j = r.json()
        msg = j["choices"][0]["message"]
        if msg.get("reasoning_content"):
            raise RuntimeError("thinking was NOT disabled - refusing to bill silently")
        self.last_finish_reason = j["choices"][0].get("finish_reason")
        us = Usage.from_api(j.get("usage") or {})
        cost = cost_from_usage(self.model, us)
        self.calls += 1
        self.total_cost += cost
        self.last_latency_ms = lat
        return msg.get("content") or "", us, cost

    def close(self):
        self.c.close()
