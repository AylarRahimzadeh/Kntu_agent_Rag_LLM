# REAL-mode promptfoo run (non-mock).
#
# Requires:
#   - backend on http://127.0.0.1:8000 (RAG_REMOTE_URL + LMSTUDIO_* configured)
#   - live RAG engine + generation server (Kaggle tunnels or cloud)
#   - promptfoo on PATH
#
# Usage (from testing/):
#   powershell -NoProfile -File scripts\run_real.ps1            # all single-turn cases (~11 min)
#   powershell -NoProfile -File scripts\run_real.ps1 -Limit 5   # quick smoke (5 cases)
#
# Outputs (timestamped, never overwrites the mock baselines):
#   promptfoo/results/P06_real_<ts>.json
#   promptfoo/results/P06_real_<ts>.meta.json   (provenance: boot_id, models, chunks)

param(
    [int]$Limit = 0,
    [string]$User = "student"
)

$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
$py = Join-Path $root "..\KNTU-Agentic-RAG-Chatbot-main\backend\.venv\Scripts\python.exe"
$gen = Join-Path $root "promptfoo\scripts\gen_cases.py"
$pfDir = Join-Path $root "promptfoo"
$ts = Get-Date -Format "yyyyMMdd-HHmmss"

if (-not (Test-Path $py)) { throw "Backend venv python not found: $py" }

# --- 0) backend must be up (a down backend would silently produce mock turns) ---
try {
    $probe = Invoke-WebRequest "http://127.0.0.1:8000/" -UseBasicParsing -TimeoutSec 5
    if ($probe.StatusCode -ne 200) { throw "status $($probe.StatusCode)" }
} catch {
    throw "Backend not reachable at http://127.0.0.1:8000 - start it first (uvicorn main:app --port 8000)."
}

# --- 1) provenance snapshot (engine state at the time of the run) ---
$meta = [ordered]@{
    started_at   = (Get-Date).ToString("o")
    limit        = $Limit
    user         = $User
    git_head     = (& git -C (Join-Path $root "..") rev-parse --short HEAD 2>$null)
    engine       = $null
    health_error = $null
}
try {
    $meta.engine = Invoke-RestMethod "http://127.0.0.1:8000/api/admin/engine-health" `
        -Headers @{ "X-Demo-User" = "supervisor" } -TimeoutSec 30
} catch {
    $meta.health_error = $_.Exception.Message
}
New-Item -ItemType Directory -Force (Join-Path $pfDir "results") | Out-Null
$metaPath = Join-Path $pfDir "results\P06_real_$ts.meta.json"
$meta | ConvertTo-Json -Depth 6 | Set-Content -Path $metaPath -Encoding UTF8
Write-Host "provenance -> $metaPath"

# --- 2) regenerate the real case file (deterministic from scenarios.jsonl) ---
Write-Host "== generating P06 real cases (limit=$Limit) =="
& $py $gen --only p06 --limit $Limit
if ($LASTEXITCODE -ne 0) { throw "case generation failed (exit $LASTEXITCODE)" }

# --- 3) run promptfoo ---
Push-Location $pfDir
try {
    $out = "results/P06_real_$ts.json"
    Write-Host "== promptfoo eval -> $out =="
    # Serial by default: the pipeline is GPU-bound and SQLite is single-writer,
    # so concurrency adds 500s without measuring anything useful here.
    & promptfoo eval -c promptfooconfig.real.yaml --no-cache --no-progress-bar --max-concurrency 1 -o $out
    $pfExit = $LASTEXITCODE
    Write-Host "promptfoo exit=$pfExit"
} finally {
    Pop-Location
}

# --- 4) compact summary ---
& $py (Join-Path $root "scripts\promptfoo_summary.py") (Join-Path $pfDir "results\P06_real_$ts.json")

Write-Host ""
Write-Host "Artifacts:"
Write-Host "  promptfoo/results/P06_real_$ts.json"
Write-Host "  $metaPath"
exit 0
