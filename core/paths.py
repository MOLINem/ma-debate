# -*- coding: utf-8 -*-
"""项目根路径解析。用 MA_ROOT 环境变量覆盖，否则按文件位置向上定位。"""
import os
import pathlib

_MARKER = pathlib.Path("core") / "paths.py"

def _find_root() -> pathlib.Path:
    env = os.environ.get("MA_ROOT")
    if env:
        return pathlib.Path(env).expanduser().resolve()
    here = pathlib.Path(__file__).resolve()
    for q in here.parents:
        if (q / _MARKER).exists():
            return q
    return here.parents[1]

ROOT: pathlib.Path = _find_root()

DATA    = ROOT / "data"
RUNS    = ROOT / "runs"
MODELS  = ROOT / "models"
SECRETS = ROOT / ".secrets"
CACHE   = ROOT / ".hf_cache"
DOCS    = ROOT / "docs"

def ensure(p) -> pathlib.Path:
    p = pathlib.Path(p); p.mkdir(parents=True, exist_ok=True); return p

def key(name: str) -> str:
    """读取密钥：优先环境变量 MA_KEY_<NAME>，其次 .secrets/<name>.key"""
    env = os.environ.get("MA_KEY_" + name.upper())
    if env:
        return env.strip()
    p = SECRETS / (name + ".key")
    if not p.exists():
        raise FileNotFoundError(
            "missing key: set MA_KEY_%s or create %s" % (name.upper(), p))
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            return line
    raise ValueError("empty key file: %s" % p)

__all__ = ["ROOT","DATA","RUNS","MODELS","SECRETS","CACHE","DOCS","ensure","key"]
