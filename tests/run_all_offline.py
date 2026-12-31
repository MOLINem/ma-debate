"""离线测试总入口（不依赖 pytest）：加载 tests/ 下 3 个离线测试文件，逐个调用 test_* 函数。

用法：python tests\run_all_offline.py
"""
import importlib.util
import sys
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

FILES = ["tests/test_offline.py", "tests/test_prereg_offline.py", "tests/test_robustness_offline.py", "tests/test_newpool_offline.py"]

total = fails = 0
for f in FILES:
    p = ROOT / f
    if not p.exists():
        print("MISSING", f); continue
    spec = importlib.util.spec_from_file_location("t_" + p.stem, p)
    m = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(m)
    except Exception:
        print("IMPORT ERROR", f); traceback.print_exc(); fails += 1; continue
    for name in sorted(dir(m)):
        if name.startswith("test_") and callable(getattr(m, name)):
            total += 1
            try:
                getattr(m, name)()
            except Exception:
                fails += 1
                print("FAIL", f, name)
                traceback.print_exc(limit=2)
    print("loaded", f)
print(f"total test_* = {total}, failed = {fails}")
sys.exit(1 if fails else 0)