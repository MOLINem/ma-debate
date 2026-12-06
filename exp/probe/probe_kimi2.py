import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
import json, pathlib, httpx, time
KEY = pathlib.Path(_R(r".secrets\kimi.key")).read_text(encoding="utf-8").strip().splitlines()[-1].strip()
BASE = "https://api.moonshot.cn/v1"
H = {"Authorization": f"Bearer {KEY}", "Content-Type": "application/json"}
c = httpx.Client(timeout=180)

def call(model, extra, temp, label, maxtok=400, msg="1+1=? 只回答数字"):
    body = {"model": model, "messages": [{"role": "user", "content": msg}],
            "temperature": temp, "max_tokens": maxtok, "stream": False}
    body.update(extra)
    t0 = time.time()
    r = c.post(f"{BASE}/chat/completions", headers=H, json=body)
    dt = int((time.time() - t0) * 1000)
    if r.status_code != 200:
        print(f"  [{label}] HTTP {r.status_code}: {r.text[:150]}  ({dt}ms)")
        return None
    j = r.json(); m = j["choices"][0]["message"]
    rc = m.get("reasoning_content") or ""
    u = j.get("usage") or {}
    det = u.get("completion_tokens_details") or {}
    print(f"  [{label}] OK {dt}ms reasoning={len(rc)}tok content={(m.get('content') or '')[:30]!r} "
          f"usage p={u.get('prompt_tokens')} c={u.get('completion_tokens')} r={det.get('reasoning_tokens')} "
          f"finish={j['choices'][0].get('finish_reason')}")
    return j

print("kimi-k3 (temp 受思考模式约束):")
call("kimi-k3", {}, 1, "temp=1 无参数", 200)
call("kimi-k3", {"thinking": {"type": "disabled"}}, 0.6, "temp=0.6 thinking.disabled", 200)
call("kimi-k3", {"reasoning_effort": "none"}, 0.6, "temp=0.6 reasoning_effort=none", 200)
call("kimi-k3", {"thinking": {"type": "disabled"}}, 0.6, "temp=0.6 答案行契约", 600,
     "3/8 化成小数？第一行只写：答案：<x>，再解释")

print("\nkimi-k3.1-pro (对照，不省着用就先只看一次):")
call("kimi-k3.1-pro", {}, 1, "pro temp=1 无参数", 200)
c.close()
