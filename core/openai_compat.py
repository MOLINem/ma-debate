# -*- coding: utf-8 -*-
"""OpenAI 兼容 /chat/completions 适配器（通用，不写任何模型专用分支）。

设计边界：
- 只做非流式文本补全；不做流式、工具调用、微调、多模态。
- api_key 只从环境变量读取，绝不写进日志或返回值。
- 失败一律抛 AdapterError（带 kind），调用方据此把样本记成运行失败，
  判定保持 None，绝不把异常文本送进 judge。
- 服务端不支持 seed 时如实记录 seed_supported=False，不声称严格确定性。
"""
from __future__ import annotations

import json
import os
import time
import urllib.error
import socket
import urllib.request
from dataclasses import dataclass, field, asdict

DEFAULT_BASE_URL = "http://127.0.0.1:8000/v1"
DEFAULT_TIMEOUT = 120.0
DEFAULT_RETRIES = 2
RETRY_STATUS = {408, 429, 500, 502, 503, 504}


class AdapterError(RuntimeError):
    """kind ∈ {timeout, http_status, empty_choices, bad_json, config, transport}"""

    def __init__(self, kind, message, *, status=None, attempts=0, body_head=None):
        super().__init__(f"{kind}: {message}")
        self.kind, self.status, self.attempts, self.body_head = kind, status, attempts, body_head


@dataclass
class Completion:
    raw_text: str
    finish_reason: str | None
    usage: dict
    model: str
    request_id: str | None
    attempts: int
    seed_requested: int | None
    seed_status: str | None      # acknowledged | unsupported | unverified
    determinism_verified: bool   # 只有在做过重复响应对比后才可能为 True
    request: dict = field(default_factory=dict)

    def to_dict(self):
        d = asdict(self)
        d["request"] = {k: v for k, v in self.request.items() if k != "api_key"}
        return d


def _urllib_transport(url, headers, payload, timeout):
    req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"),
                                 headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, dict(r.headers), r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers or {}), (e.read() or b"").decode("utf-8", "replace")
    except (TimeoutError, socket.timeout) as e:
        raise AdapterError("timeout", f"读取超时: {e}")
    except urllib.error.URLError as e:
        # 连接被拒/DNS/重置与「太慢」是两类失败：前者重试无意义，必须能区分出来。
        # URLError 也可能包装 socket.timeout（读取阶段超时），必须还原成 timeout。
        if isinstance(getattr(e, "reason", None), (TimeoutError, socket.timeout)):
            raise AdapterError("timeout", f"读取超时: {e.reason}")
        raise AdapterError("connect_error", f"连接失败: {e.reason}")
    except OSError as e:
        raise AdapterError("connect_error", f"连接失败: {e}")


def _seed_status(doc, seed):
    """三态：服务端回显匹配 seed=acknowledged；回显但不匹配=unsupported；无回显=unverified。
    没有回显不等于明确不支持，所以默认 unverified 而不是 unsupported。"""
    if seed is None:
        return None
    if "seed" not in doc:
        return "unverified"
    return "acknowledged" if doc.get("seed") == seed else "unsupported"


def complete(messages, *, model=None, base_url=None, api_key_env="OPENAI_API_KEY",
             temperature=0.0, seed=None, max_tokens=2048, timeout=None,
             retries=None, transport=None, api_key=None):
    """调用一次 /chat/completions，返回 Completion；失败抛 AdapterError。"""
    model = model or os.environ.get("MODEL_ID")
    base_url = (base_url or os.environ.get("BASE_URL") or DEFAULT_BASE_URL).rstrip("/")
    key = api_key if api_key is not None else os.environ.get(api_key_env)
    timeout = DEFAULT_TIMEOUT if timeout is None else timeout
    retries = DEFAULT_RETRIES if retries is None else retries
    if not model:
        raise AdapterError("config", "缺少 model（MODEL_ID 或显式参数）")
    if not key:
        raise AdapterError("config", f"缺少 API key（环境变量 {api_key_env}）")
    if not isinstance(messages, list) or not messages:
        raise AdapterError("config", "messages 必须是非空列表")

    payload = {"model": model, "messages": messages, "temperature": temperature,
               "max_tokens": max_tokens, "stream": False}
    if seed is not None:
        payload["seed"] = seed
    headers = {"Content-Type": "application/json", "Authorization": f"Bearer {key}"}
    url = f"{base_url}/chat/completions"
    send = transport or _urllib_transport
    last = None
    for attempt in range(retries + 1):
        try:
            status, rheaders, body = send(url, headers, payload, timeout)
        except AdapterError as e:                     # 只有 timeout 可重试
            last = e
            last.attempts = attempt + 1
            if e.kind == "timeout" and attempt < retries:
                time.sleep(min(2 ** attempt, 4))
                continue
            raise
        except Exception as e:      # transport 未包装的异常也要归类，不能裸抛
            if isinstance(e, urllib.error.URLError) and isinstance(getattr(e, "reason", None), (TimeoutError, socket.timeout)):
                err = AdapterError("timeout", f"读取超时: {e.reason}", attempts=attempt + 1)
                if attempt < retries:
                    time.sleep(min(2 ** attempt, 4))
                    continue
                raise err
            raise AdapterError("connect_error", f"传输异常: {e}", attempts=attempt + 1)
        if status != 200:
            last = AdapterError("http_status", f"HTTP {status}", status=status,
                                attempts=attempt + 1, body_head=(body or "")[:200])
            if status in RETRY_STATUS and attempt < retries:
                time.sleep(min(2 ** attempt, 4))
                continue
            raise last
        try:
            doc = json.loads(body)
        except json.JSONDecodeError as e:
            raise AdapterError("bad_json", f"响应不是合法 JSON: {e}", status=status,
                               attempts=attempt + 1, body_head=(body or "")[:200])
        choices = doc.get("choices") or []
        if not choices:
            raise AdapterError("empty_choices", "choices 为空", status=status,
                               attempts=attempt + 1, body_head=(body or "")[:200])
        first = choices[0] or {}
        text = ((first.get("message") or {}).get("content") or "")
        if not text.strip():
            raise AdapterError("empty_choices", "message.content 为空", status=status,
                               attempts=attempt + 1, body_head=(body or "")[:200])
        return Completion(
            raw_text=text, finish_reason=first.get("finish_reason"), usage=doc.get("usage") or {},
            model=doc.get("model") or model, request_id=doc.get("id") or rheaders.get("x-request-id"),
            attempts=attempt + 1, seed_requested=seed,
            seed_status=_seed_status(doc, seed), determinism_verified=False,
            request={"url": url, "model": model, "temperature": temperature, "seed": seed,
                     "max_tokens": max_tokens, "attempts": attempt + 1})
    raise last or AdapterError("transport", "未知失败")
