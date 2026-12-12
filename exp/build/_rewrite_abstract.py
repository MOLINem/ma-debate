# -*- coding: utf-8 -*-
"""已废弃（C-090）：摘要不再用一次性脚本改写私人草稿。

公开正文是 `docs/PAPER.md`，由 `exp/build/gen_paper.py` 从 `runs/` 归档生成。
这个脚本保留文件名只为兼容旧命令，实际调用生成器，不再触碰 `docs/PAPER_DRAFT.md`。
"""
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

if __name__ == "__main__":
    print("[deprecated] 摘要由 exp/build/gen_paper.py 从归档生成，转调该脚本。")
    from exp.build.gen_paper import main
    raise SystemExit(main(sys.argv[1:]))
