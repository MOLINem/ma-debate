#!/usr/bin/env bash
# 一键复现：离线部分（不需要 API、不需要 GPU）
set -euo pipefail
cd "$(dirname "$0")/.."

echo "=== 1/4 CI 预检 ==="
python scripts/preflight.py

echo
echo "=== 2/4 架构不变式自检 ==="
python demo.py

echo
echo "=== 3/4 离线重建论文七张表 ==="
python exp/repro.py tables

echo
echo "=== 4/4 离线测试 ==="
if python -c "import pytest" 2>/dev/null; then
  python -m pytest tests/ -q
else
  python tests/test_offline.py
fi

echo
echo "全部通过。在线实验需要：export MA_KEY_DEEPSEEK=sk-..."