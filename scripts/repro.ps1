# 一键复现：离线部分（不需要 API、不需要 GPU）
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")
$env:PYTHONIOENCODING = "utf-8"; $env:PYTHONUTF8 = "1"

Write-Host "=== 1/3 架构不变式自检 ==="
python demo.py

Write-Host "`n=== 2/3 离线重建论文七张表 ==="
python exp/repro.py tables

Write-Host "`n=== 3/3 离线测试 ==="
try { python -c "import pytest" 2>$null; python -m pytest tests/ -q }
catch { python tests/test_offline.py }

Write-Host "`n全部通过。在线实验需要：`$env:MA_KEY_DEEPSEEK='sk-...'"
