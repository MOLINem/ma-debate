import os as _os, pathlib as _pl
_ROOT = _pl.Path(next((q for q in _pl.Path(__file__).resolve().parents if (q / "core" / "paths.py").exists()), _pl.Path.cwd()))
_ROOT_S = str(_ROOT)
def _R(s):
    return str(_ROOT / str(s).lstrip("\\/").replace("\\", "/"))
import json, pathlib, httpx
KEY = pathlib.Path(_R(r".secrets\kimi.key")).read_text(encoding="utf-8").strip().splitlines()[-1].strip()
BASE = "https://api.moonshot.cn/v1"
H = {"Authorization": f"Bearer {KEY}", "Content-Type": "application/json"}
PICK = "kimi-k3"
pathlib.Path(_R(r".secrets\kimi_model.txt")).write_text(PICK, encoding="utf-8")
print("picked:", PICK)
c = httpx.Client(timeout=120)

def try_call(extra, label, maxtok=256):
    body = {"model": PICK, "messages": [{"role": "user", "content": "1+1=? 只回答数字"}],
            "temperature": 0.0, "max_tokens": maxtok, "stream": False}
    body.update(extra)
    r = c.post(f"{BASE}/chat/completions", headers=H, json=body)
    if r.status_code != 200:
        print(f"  [{label}] HTTP {r.status_code}: {r.text[:180]}")
        return None
    j = r.json(); msg = j["choices"][0]["message"]
    rc = msg.get("reasoning_content") or ""
    print(f"  [{label}] keys={sorted(msg.keys())} reasoning_len={len(rc)} "
          f"content={(msg.get('content') or '')[:40]!r}")
    u = j.get("usage") or {}
    print(f"      usage: prompt={u.get('prompt_tokens')} completion={u.get('completion_tokens')} "
          f"det={u.get('completion_tokens_details')}")
    return j

print("\n关思考参数探测:")
for label, extra in [("baseline", {}),
                     ("thinking.type=disabled", {"thinking": {"type": "disabled"}}),
                     ("reasoning_effort=none", {"reasoning_effort": "none"}),
                     ("enable_thinking=false", {"enable_thinking": False})]:
    try: try_call(extra, label)
    except Exception as e: print(f"  [{label}] EXC {type(e).__name__}: {e}")

print("\n答案行契约测试:")
try_call({}, "contract", 600)
c.close()
