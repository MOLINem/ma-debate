# -*- coding: utf-8 -*-
"""离线测试。全部不调用模型、不需要 GPU。

    python -m pytest tests/ -q
    python tests/test_offline.py          # 无 pytest 时也能跑
"""
from __future__ import annotations
import pathlib, re, sys, json

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def test_paths_resolve():
    """core.paths 必须能在任意位置自动解析出仓库根。"""
    from core import paths
    assert paths.ROOT == ROOT, f"{paths.ROOT} != {ROOT}"
    assert (paths.ROOT / "core" / "paths.py").exists()
    for name in ("DATA", "RUNS", "MODELS", "SECRETS", "CACHE"):
        assert hasattr(paths, name)


def test_architecture_invariants():
    """架构的 9 条不变式（demo.selftest 里是 10 个断言，其中两条同源）。"""
    import demo
    rc = demo.selftest()
    assert rc == 0


def test_repro_tables_runs(capsys=None):
    """论文表格能由归档结果离线重建。"""
    import io, contextlib, importlib.util
    spec = importlib.util.spec_from_file_location("repro", ROOT / "exp" / "repro.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    if capsys is not None:                      # pytest 下
        m.tables()
        out = capsys.readouterr().out
    else:                                        # 独立运行时
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            m.tables()
        out = buf.getvalue()
    for t in ("表 5-1", "表 5-4", "表 5-6"):
        assert t in out, f"缺少 {t}"


def test_annotations_present():
    """600 条标注必须在仓库里，且带 cross 字段。"""
    recs, seen = [], set()
    for fn in ("needed_doors.jsonl", "needed_doors_new.jsonl"):
        p = ROOT / "data" / fn
        assert p.exists(), f"缺少 {fn}"
        for line in p.open(encoding="utf-8"):
            r = json.loads(line)
            if r["qid"] in seen:
                continue
            seen.add(r["qid"]); recs.append(r)
    assert len(recs) >= 600, f"只有 {len(recs)} 条"
    assert sum(1 for r in recs if r["cross"]) > 0
    assert all("needed_doors" in r and "surface_door" in r for r in recs)


def test_no_hardcoded_local_root():
    """源码里不得残留写死的本机绝对路径。"""
    pat = re.compile(r"G:[\\/]+ma-debate")
    bad = []
    for d in ("core", "exp", "data", "scripts", "tests"):
        base = ROOT / d
        if not base.exists():
            continue
        for p in base.rglob("*.py"):
            if "__pycache__" in p.parts:
                continue
            t = p.read_text(encoding="utf-8", errors="ignore")
            if pat.search(t):
                bad.append(str(p.relative_to(ROOT)))
    # repro.py 只在正则字面量里出现该模式，属白名单
    bad = [b for b in bad if not b.endswith("test_offline.py")]
    assert not bad, f"仍有硬编码路径: {bad}"


def test_no_secrets_committed():
    """仓库可见文件里不得有 sk- 开头的明文密钥。"""
    pat = re.compile(r"sk-[A-Za-z0-9\-_]{16,}")
    bad = []
    for p in ROOT.rglob("*"):
        if not p.is_file():
            continue
        if any(s in p.parts for s in (".git", "__pycache__", ".hf_cache", "models", ".secrets")):
            continue
        if p.suffix.lower() not in (".py", ".md", ".json", ".jsonl", ".txt", ".yml", ".yaml", ".toml", ".cff"):
            continue
        if p.stat().st_size > 2_000_000:
            continue
        try:
            t = p.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue
        if pat.search(t):
            bad.append(str(p.relative_to(ROOT)))
    assert not bad, f"发现疑似密钥: {bad}"


def test_preflight_clean():
    """CI 预检：不得有会在 Linux runner 上失败的问题（BOM / CRLF sh / 坏路径）。"""
    import subprocess
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "preflight.py")],
                       capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, "预检失败:\n" + (r.stdout or "") + (r.stderr or "")


def test_external_audit_simulation():
    """外部审计案例的 mock 复刻：n_select=1 时节点数恒为 1，不分叉。"""
    import subprocess
    r = subprocess.run([sys.executable, str(ROOT / "exp" / "eval" / "audit_tot_sim.py")],
                       capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, (r.stdout or "") + (r.stderr or "")
    out = r.stdout
    # 只用 ASCII 断言，避免不同 locale 下的编码差异
    assert "[1, 1, 1]" in out, "n_select=1 的节点数应为 [1, 1, 1]"
    assert "[1, 3, 3]" in out, "n_select=3 的节点数应为 [1, 3, 3]"
    assert out.count("False") >= 1, "应出现『未分叉 = False』的判定"


if __name__ == "__main__":
    fails = 0
    for name, fn in sorted(globals().items()):
        if not name.startswith("test_") or not callable(fn):
            continue
        try:
            fn()
            print(f"  PASS  {name}")
        except AssertionError as e:
            fails += 1
            print(f"  FAIL  {name}: {e}")
        except Exception as e:
            fails += 1
            print(f"  ERROR {name}: {type(e).__name__}: {e}")
    print(f"\n  {len([k for k in globals() if k.startswith('test_')]) - fails} passed, {fails} failed")
    sys.exit(1 if fails else 0)

