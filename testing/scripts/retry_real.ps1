# Re-run ONLY the failed P06 cases (e.g. after the generation tunnel dropped).
#
# Usage (from testing/):
#   powershell -NoProfile -File scripts\retry_real.ps1                      # latest P06 result
#   powershell -NoProfile -File scripts\retry_real.ps1 -Ids R26,R61,R62
#   powershell -NoProfile -File scripts\retry_real.ps1 -Result promptfoo\results\P06_real_X.json
#
# Preconditions: backend on :8000, RAG tunnel up, generation tunnel up.

param(
    [string]$Ids = "",
    [string]$Result = ""
)

$ErrorActionPreference = "Stop"
$env:PYTHONUTF8 = "1"

$testing = Split-Path -Parent $PSScriptRoot
$backendDir = Join-Path $testing "..\KNTU-Agentic-RAG-Chatbot-main\backend"
$py = Join-Path $backendDir ".venv\Scripts\python.exe"
$envFile = Join-Path $backendDir ".env"
$ts = Get-Date -Format "yyyyMMdd-HHmmss"

$kv = @{}
Get-Content $envFile | ForEach-Object {
    if ($_ -match '^([A-Za-z_][A-Za-z0-9_]*)=(.*)$') { $kv[$matches[1]] = $matches[2] }
}
$gen = $kv['LMSTUDIO_BASE_URL']
$genKey = $kv['LMSTUDIO_API_KEY']
if (-not $gen) { throw "LMSTUDIO_BASE_URL is empty in backend\.env" }

# 1) backend up?
try {
    $r = Invoke-WebRequest "http://127.0.0.1:8000/" -UseBasicParsing -TimeoutSec 5
    if ($r.StatusCode -ne 200) { throw "status $($r.StatusCode)" }
} catch {
    throw "Backend is not reachable on :8000. Start uvicorn first."
}

# 2) generation tunnel up? Fail fast instead of producing 6 more offline notices.
try {
    $r = Invoke-WebRequest "$gen/models" -UseBasicParsing -TimeoutSec 20 -Headers @{
        Authorization            = "Bearer $genKey"
        "ngrok-skip-browser-warning" = "true"
    }
    if ($r.StatusCode -ne 200) { throw "status $($r.StatusCode)" }
    Write-Host "generation tunnel: OK"
} catch {
    throw "Generation tunnel is DOWN ($($_.Exception.Message)). Re-run the Kaggle generation notebook, then retry."
}

# 3) build the retry suite
$pyArgs = @((Join-Path $testing "scripts\retry_failed.py"))
if ($Ids) { $pyArgs += @("--ids", $Ids) }
elseif ($Result) { $pyArgs += @("--result", $Result) }
& $py @pyArgs
if ($LASTEXITCODE -ne 0) { throw "retry_failed.py failed (exit $LASTEXITCODE)" }

# 4) run only those cases
Push-Location (Join-Path $testing "promptfoo")
try {
    $out = "results/P06_retry_$ts.json"
    Write-Host "== promptfoo retry -> $out =="
    & promptfoo eval -c promptfooconfig.retry.yaml --no-cache --no-progress-bar --max-concurrency 1 -o $out
} finally {
    Pop-Location
}

& $py (Join-Path $testing "scripts\promptfoo_summary.py") (Join-Path $testing "promptfoo\results\P06_retry_$ts.json")
Write-Host ""
Write-Host "artifact: promptfoo/results/P06_retry_$ts.json"
