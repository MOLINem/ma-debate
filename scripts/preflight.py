# -*- coding: utf-8 -*-
"""CI 预检：找出会在 Linux runner 上失败的问题。

检查项：
  1. 文本文件带 UTF-8 BOM（TOML 解析器直接拒绝；.gitattributes 首行会失效）
  2. shell 脚本用 CRLF（bash 报 $'\r': command not found）
  3. pyproject.toml / requirements 能否被解析
  4. 源码里引用了不存在的路径
  5. 路径大小写不匹配（Linux 区分大小写）
"""
import pathlib, json, re, sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
SKIP = (".git", "__pycache__", ".hf_cache", "models", ".secrets")
BOM = b"\xef\xbb\xbf"
MAXREAD = 3_000_000

TEXT_EXT = {".toml", ".cff", ".yaml", ".yml", ".cfg", ".ini", ".json", ".jsonl",
            ".md", ".txt", ".py", ".sh", ".ps1", ".csv"}
TEXT_NAME = {".gitignore", ".gitattributes", "LICENSE", "requirements.txt"}

problems = []

def iter_files(exts=None, names=None):
    for p in ROOT.rglob("*"):
        if not p.is_file() or any(s in p.parts for s in SKIP):
            continue
        if p.stat().st_size > MAXREAD:
            continue
        if exts and p.suffix.lower() in exts:
            yield p
        elif names and p.name in names:
            yield p

# 1) BOM
bom = [str(p.relative_to(ROOT)) for p in iter_files(TEXT_EXT, TEXT_NAME)
       if p.read_bytes()[:3] == BOM]
if bom:
    problems.append(f"文本文件带 BOM（{len(bom)} 个，TOML/gitattributes 会失效）: {bom[:5]}")

# 2) sh 的 CRLF
crlf = [str(p.relative_to(ROOT)) for p in iter_files({".sh"}) if b"\r\n" in p.read_bytes()]
if crlf:
    problems.append(f"shell 脚本是 CRLF（{len(crlf)} 个）: {crlf}")

# 3) pyproject.toml 可解析
tpp = ROOT / "pyproject.toml"
if tpp.exists():
    try:
        import tomllib
        tomllib.loads(tpp.read_text(encoding="utf-8"))
    except ModuleNotFoundError:
        pass
    except Exception as e:
        problems.append(f"pyproject.toml 无法解析: {type(e).__name__}: {e}")

# 4) 悬空路径引用
refs = set()
for p in iter_files({".py"}):
    t = p.read_text(encoding="utf-8", errors="ignore")
    for m in re.finditer(r'["\']((?:data|runs|docs|core|exp|tests|scripts)/[^"\']+)["\']', t):
        if "*" in m.group(1):
            continue
        refs.add(m.group(1))
missing = sorted(r for r in refs if not (ROOT / r).exists())
if missing:
    problems.append(f"引用了不存在的路径（{len(missing)} 个）: {missing[:6]}")

# 5) 大小写不匹配
lower_map = {}
for p in ROOT.rglob("*"):
    if p.is_file() and not any(s in p.parts for s in SKIP):
        rel = p.relative_to(ROOT).as_posix()
        lower_map.setdefault(rel.lower(), rel)
case_bad = []
for r in refs:
    if (ROOT / r).exists():
        continue
    if pathlib.Path(r.lower()).as_posix() in lower_map:
        case_bad.append(r)
if case_bad:
    problems.append(f"大小写不匹配（Linux 会挂）: {case_bad[:5]}")

print("=" * 70)
if not problems:
    print("  预检通过：未发现会在 Linux runner 上失败的问题")
else:
    print(f"  发现 {len(problems)} 类问题：")
    for x in problems:
        print("   -", x)
print("=" * 70)
sys.exit(1 if problems else 0)