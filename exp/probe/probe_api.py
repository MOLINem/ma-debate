import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
import json, os, sys, pathlib
import httpx

KEY = pathlib.Path(_R(r".secrets\deepseek.key")).read_text().strip().splitlines()[-1].strip()
assert KEY.startswith("sk-"), "key not loaded"
print("key loaded, len=%d, tail=%s" % (len(KEY), KEY[-4:]))

BASE = "https://api.deepseek.com"
H = {"Authorization": f"Bearer {KEY}", "Content-Type": "application/json"}

with httpx.Client(timeout=60) as c:
    r = c.get(f"{BASE}/models", headers=H)
    print("\n=== GET /models ===", r.status_code)
    try:
        j = r.json()
        ids = [m.get("id") for m in j.get("data", [])]
        print("models:", json.dumps(ids, ensure_ascii=False))
    except Exception as e:
        print("raw:", r.text[:500])
        sys.exit(1)

FLASH = None
for cand in ids:
    if "flash" in (cand or "").lower():
        FLASH = cand
        break
print("picked flash model:", FLASH)
if FLASH is None:
    print("NO flash model found -> stop")
    sys.exit(2)

pathlib.Path(_R(r".secrets\flash_model.txt")).write_text(FLASH, encoding="utf-8")

def try_call(extra: dict, label: str):
    body = {"model": FLASH,
            "messages": [{"role": "user", "content": "1+1=? 只回答数字"}],
            "max_tokens": 512, "temperature": 0.0,
            "stream": False}
    body.update(extra)
    r = c.post(f"{BASE}/chat/completions", headers=H, json=body)
    ok = r.status_code == 200
    info = {"label": label, "status": r.status_code, "extra": extra}
    if ok:
        j = r.json()
        msg = j["choices"][0]["message"]
        info["has_reasoning"] = "reasoning_content" in msg and bool(msg.get("reasoning_content"))
        info["reasoning_len"] = len(msg.get("reasoning_content") or "")
        info["content"] = (msg.get("content") or "")[:80]
        info["usage"] = j.get("usage")
        info["finish"] = j["choices"][0].get("finish_reason")
    else:
        info["error"] = r.text[:240]
    print(f"\n=== {label} ===")
    for k, v in info.items():
        if k != "extra":
            print(f"  {k}: {v}")
    print(f"  extra: {json.dumps(extra, ensure_ascii=False)}")
    return ok, info

print("\n########## 探测关思考的合法参数 ##########")
results = []
for label, extra in [
    ("baseline(无参数)", {}),
    ('thinking.type=disabled', {"thinking": {"type": "disabled"}}),
    ("enable_thinking=false", {"enable_thinking": False}),
    ('reasoning_effort="none"', {"reasoning_effort": "none"}),
    ('chat_template_kwargs', {"chat_template_kwargs": {"thinking": False}}),
]:
    try:
        ok, info = try_call(extra, label)
        results.append(info)
    except Exception as e:
        print(f"\n=== {label} === EXC {type(e).__name__}: {e}")

pathlib.Path(_R(r".secrets\thinking_probe.json")).write_text(
    json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
print("\nprobe saved")
