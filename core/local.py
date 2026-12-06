from __future__ import annotations
"""本地簇客户端（ollama）。

C-012：上下文容量不可假设，按模型登记（仅 qwen3-vl:4b-instruct 支持 30720）。
C-023：**但也不能一律用上限**。实测 num_ctx=28672 时每题耗时 2.5 分钟（KV 过大），
       而本项目 prompt 仅 300–600 token。改为按 (估算输入 + 期望输出) 选档，
       并在超出所选档位时抛错，避免静默截断。
"""
import math
import time

import httpx

HOST = "http://127.0.0.1:11434"
MODEL = "qwen3-vl:4b-instruct-q4_K_M"

MODEL_SPECS = {
    "qwen3-vl:4b-instruct-q4_K_M": {"max_ctx": 30720},
}
CTX_LADDER = [4096, 8192, 16384, 28672]
SAMPLING = {"temperature": 0.7, "top_p": 0.95, "top_k": 20, "repeat_penalty": 1.1}
CHARS_PER_TOKEN = 3.5


def pick_ctx(prompt_chars: int, max_tokens: int, margin: int = 512) -> int:
    need = int(math.ceil(prompt_chars / CHARS_PER_TOKEN)) + int(max_tokens) + margin
    for c in CTX_LADDER:
        if need <= c:
            return c
    raise ValueError(f"需要 {need} tokens 超过模型上限 {CTX_LADDER[-1]}")


class LocalClient:
    def __init__(self, model: str = MODEL, host: str = HOST, timeout: float = 600.0,
                 fixed_ctx: int | None = None):
        spec = MODEL_SPECS.get(model)
        if spec is None:
            raise ValueError(f"模型未登记上下文规格: {model}")
        self.model = model
        self.spec = spec
        self.fixed_ctx = fixed_ctx
        self.host = host
        self.c = httpx.Client(timeout=timeout)
        self.calls = 0
        self.total_prompt_tokens = 0
        self.total_completion_tokens = 0
        self.last_latency_ms = 0
        self.last_ctx = None

    def chat(self, messages, temperature: float | None = None, max_tokens: int = 1500):
        prompt_chars = sum(len(m.get("content") or "") for m in messages)
        ctx = self.fixed_ctx or pick_ctx(prompt_chars, max_tokens)
        if ctx > self.spec["max_ctx"]:
            raise ValueError(f"num_ctx={ctx} 超过上限 {self.spec['max_ctx']}")
        options = dict(SAMPLING)
        options.update(num_ctx=ctx, num_predict=int(max_tokens))
        if temperature is not None:
            options["temperature"] = float(temperature)
        body = {"model": self.model, "messages": messages, "stream": False,
                "think": False, "options": options}
        t0 = time.time()
        r = self.c.post(f"{self.host}/api/chat", json=body)
        self.last_latency_ms = int((time.time() - t0) * 1000)
        if r.status_code != 200:
            raise RuntimeError(f"HTTP {r.status_code}: {r.text[:200]}")
        j = r.json()
        txt = (j.get("message") or {}).get("content") or ""
        pt = int(j.get("prompt_eval_count", 0) or 0)
        ct = int(j.get("eval_count", 0) or 0)
        self.calls += 1
        self.total_prompt_tokens += pt
        self.total_completion_tokens += ct
        self.last_ctx = ctx
        return txt, {"prompt_tokens": pt, "completion_tokens": ct, "num_ctx": ctx}, 0.0

    def close(self):
        self.c.close()
