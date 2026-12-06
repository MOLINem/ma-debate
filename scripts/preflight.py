# -*- coding: utf-8 -*-
"""CI 预检：找出会在 Linux runner 上炸的东西。"""
import pathlib, json, sys

ROOT = pathlib.Path(".")
SKIP = (".git", "__pycache__", ".hf_cache", "models", ".secrets")
problems = []

def files(exts):
    for p in ROOT.rglob("*"):
        if not p.is_file():
            continue
        if any(s in p.parts for s in SKIP):
            continue
        if p.suffix.lower() in exts:
            yield p

# 1) BOM in JSON / JSONL（json.loads 用 utf-8 会炸）
bom_json = []
for p in files({".json", ".jsonl"}):
    if p.stat().st_size > 2_000_000:
        continue
    b = p.read_bytes()[:3]
    if b == b"\xef\xbb\xbf":
        bom_json.append(str(p))
if bom_json:
    problems.append(f"JSON 带 BOM（{len(bom_json)} 个）: {bom_json[:5]}")

# 2) shell 脚本必须 LF（CRLF 会让 bash 报 $'\r'）
crlf_sh = []
for p in files({".sh"}):
    if b"\r\n" in p.read_bytes():
        crlf_sh.append(str(p))
if crlf_sh:
    problems.append(f"shell 脚本是 CRLF（{len(crlf_sh)} 个）: {crlf_sh}")

# 3) 关键数据文件的编码能否被 json 正常读
for rel in ("data/needed_doors.jsonl", "data/needed_doors_new.jsonl"):
    p = ROOT / rel
    try:
        with p.open(encoding="utf-8") as f:
            json.loads(f.readline())
    except Exception as e:
        problems.append(f"{rel} 无法用 utf-8 读取: {type(e).__name__}: {e}")

# 4) 含非 ASCII 的 .py 是否声明了编码（Python3 默认 utf-8，只需确认可读）
bad_py = []
for p in files({".py"}):
    try:
        p.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        bad_py.append(str(p))
if bad_py:
    problems.append(f"非 UTF-8 的 py 文件: {bad_py[:5]}")

# 5) 路径大小写（Linux 区分大小写）
import re
refs = set()
for p in files({".py"}):
    t = p.read_text(encoding="utf-8-sig", errors="ignore")
    for m in re.finditer(r'["\']((?:data|runs|docs|core|exp|tests|scripts)/[^"\']+)["\']', t):
        if "*" in m.group(1):
            continue
        refs.add(m.group(1))
missing = [r for r in refs if not (ROOT / r).exists() and not r.endswith("/")]
if missing:
    problems.append(f"引用了不存在的路径（{len(missing)} 个）: {sorted(missing)[:6]}")

# 6) 大小写不一致的文件引用
lower_map = {}
for p in ROOT.rglob("*"):
    if p.is_file() and not any(s in p.parts for s in SKIP):
        lower_map.setdefault(str(p).lower(), str(p))
ci = []
for r in refs:
    if (ROOT / r).exists():
        continue
    if str(ROOT / r).lower() in lower_map:
        ci.append(r)
if ci:
    problems.append(f"大小写不匹配（Linux 会挂）: {ci[:5]}")

print("=" * 70)
if not problems:
    print("  预检通过：未发现会在 Linux runner 上失败的问题")
else:
    print(f"  发现 {len(problems)} 类问题：")
    for x in problems:
        print("   -", x)
print("=" * 70)
sys.exit(1 if problems else 0)
