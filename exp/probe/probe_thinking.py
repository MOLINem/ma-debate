import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
import json, pathlib
import httpx

KEY = pathlib.Path(_R(r".secrets\deepseek.key")).read_text(encoding="utf-8").strip().splitlines()[-1].strip()
FLASH = pathlib.Path(_R(r".secrets\flash_model.txt")).read_text(encoding="utf-8").strip()
BASE = "https://api.deepseek.com"
H = {"Authorization": f"Bearer {KEY}", "Content-Type": "application/json"}
c = httpx.Client(timeout=120)


def try_call(extra, label):
    body = {"model": FLASH, "messages": [{"role": "user", "content": "1+1=? 只回答数字"}],
            "max_tokens": 512, "temperature": 0.0, "stream": False}
    body.update(extra)
    try:
        r = c.post(f"{BASE}/chat/completions", headers=H, json=body)
    except Exception as e:
        print(f"\n=== {label} === EXC {type(e).__name__}: {e}")
        return None
    info = {"label": label, "status": r.status_code, "extra": extra}
    if r.status_code == 200:
        j = r.json()
        msg = j["choices"][0]["message"]
        rc = msg.get("reasoning_content") or ""
        info.update({"has_reasoning": bool(rc), "reasoning_len": len(rc),
                     "content": (msg.get("content") or "")[:60],
                     "usage": j.get("usage"),
                     "finish": j["choices"][0].get("finish_reason"),
                     "keys_in_message": sorted(msg.keys())})
    else:
        info["error"] = r.text[:260]
    print(f"\n=== {label} ===")
    for k, v in info.items():
        if k != "extra":
            print(f"  {k}: {v}")
    return info


print("########## 关思考参数探测（model=%s） ##########" % FLASH)
results = []
for label, extra in [
    ("baseline 无参数", {}),
    ("thinking.type=disabled", {"thinking": {"type": "disabled"}}),
    ("enable_thinking=false", {"enable_thinking": False}),
    ("reasoning_effort=none", {"reasoning_effort": "none"}),
    ("chat_template_kwargs", {"chat_template_kwargs": {"thinking": False}}),
]:
    i = try_call(extra, label)
    if i:
        results.append(i)

pathlib.Path(_R(r".secrets\thinking_probe.json")).write_text(
    json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
c.close()
print("\nsaved -> .secrets/thinking_probe.json")
