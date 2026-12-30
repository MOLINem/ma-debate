# run_all.ps1 -- one-command pipeline: cloud C1/C2 -> 4b probe -> 35b tier2 -> offline analysis
#
# Usage (from G:\ma-debate; key only in env, never in files):
#   $env:MA_KEY_DEEPSEEK = "sk-..."
#   powershell -ExecutionPolicy Bypass -File scripts\run_all.ps1
#
# Options:
#   -SkipProbe                        run cloud arms + offline analysis only
#   -Ollama http://127.0.0.1:11434    4b endpoint
#   -Model4b qwen3-vl:4b-instruct-q4_K_M
#   -Tier2Endpoint http://<wsl>:11434 run 35b tier2 only if provided
#   -Model35b qwen3-35b-a3b
param(
  [switch]$SkipProbe,
  [string]$Ollama = "http://127.0.0.1:11434",
  [string]$Model4b = "qwen3-vl:4b-instruct-q4_K_M",
  [string]$Tier2Endpoint = "",
  [string]$Model35b = "qwen3-35b-a3b",
  [int]$Limit = 0
)
$ErrorActionPreference = "Stop"
Set-Location "G:\ma-debate"
$env:PYTHONUTF8 = "1"
if (-not $env:MA_KEY_DEEPSEEK) { throw "please set env MA_KEY_DEEPSEEK first" }
$lim = @()
if ($Limit -gt 0) { $lim = @("--limit", "$Limit") }

function Check-Step([string]$label) {
  if ($LASTEXITCODE -ne 0) { throw "step failed: $label (exit $LASTEXITCODE)" }
}

Write-Host "== 1/5 cloud C1 =="
python exp\run\run_arm.py --arm c1 --budget 8 --out runs\arm600-c1-k8 @lim
Check-Step "C1"

Write-Host "== 2/5 cloud C2 =="
python exp\run\run_arm.py --arm c2 --budget 8 --out runs\arm600-c2-k8 @lim
Check-Step "C2"

Write-Host "== 3/5 probe queue =="
python scripts\make_probe_queue.py --run runs\arm600-c1-k8 --out runs\_probe4b_queue.jsonl --arm c1
Check-Step "queue c1"
python scripts\make_probe_queue.py --run runs\arm600-c2-k8 --out runs\_probe4b_queue.jsonl --arm c2
Check-Step "queue c2"

if (-not $SkipProbe) {
  Write-Host "== 4/5 probe 4b =="
  python scripts\probe4b.py --queue runs\_probe4b_queue.jsonl --out runs\probe4b\results.jsonl --model $Model4b --endpoint $Ollama
  Check-Step "probe 4b"
  python exp\eval\tier2_select.py --queue runs\_probe4b_queue.jsonl --results runs\probe4b\results.jsonl --out runs\_tier2_queue.jsonl
  Check-Step "tier2 select"
  if ($Tier2Endpoint -ne "") {
    Write-Host "== 4/5 probe 35b =="
    python scripts\probe4b.py --queue runs\_tier2_queue.jsonl --out runs\probe4b\results.jsonl --model $Model35b --endpoint $Tier2Endpoint
    Check-Step "probe 35b"
  }
}

Write-Host "== 5/5 offline analysis =="
python scripts\analyze_all.py --c1 runs\arm600-c1-k8 --c2 runs\arm600-c2-k8
Check-Step "analyze"
Write-Host "DONE: runs\arm600-c1-k8  runs\arm600-c2-k8  runs\probe4b  runs\analysis"