# Real-mode (non-mock) evaluation suite — run once on a frozen engine build.
#
# Order matters: all harnesses share one GPU, so they run sequentially.
#   1) archive the previous reports (never overwrite evidence)
#   2) eval_noregression   (retrieval Recall/Hit/MRR + generation stats)
#   3) eval_multiturn      (multi-turn retrieval + condensation)
#   4) run_scenarios       (70 behavioural scenarios, deterministic layer only)
#   5) promptfoo P06       (real-mode contract + citation policy, via backend)
#
# Usage (from testing/):
#   powershell -NoProfile -File scripts\run_real_suite.ps1
#   powershell -NoProfile -File scripts\run_real_suite.ps1 -NoGen        # retrieval only (faster)
#   powershell -NoProfile -File scripts\run_real_suite.ps1 -SkipPromptfoo
#
# Artifacts: testing/reports/real_<ts>/  (before/ + after/ + run.log)

param(
    [switch]$NoGen,
    [switch]$SkipPromptfoo
)

$ErrorActionPreference = "Stop"
$env:PYTHONUTF8 = "1"

$testing = Split-Path -Parent $PSScriptRoot
$backend = Join-Path $testing "..\KNTU-Agentic-RAG-Chatbot-main\backend"
$py = Join-Path $backend ".venv\Scripts\python.exe"
$ts = Get-Date -Format "yyyyMMdd-HHmmss"
$out = Join-Path $testing "reports\real_$ts"
$before = Join-Path $out "before"
$after = Join-Path $out "after"
$log = Join-Path $out "run.log"

New-Item -ItemType Directory -Force $before, $after | Out-Null
Start-Transcript -Path $log -Force | Out-Null

function Step([string]$name, [scriptblock]$body) {
    Write-Host ""
    Write-Host "===== $name ====="
    $sw = [Diagnostics.Stopwatch]::StartNew()
    try {
        & $body
        Write-Host ("===== {0} DONE in {1:n0}s =====" -f $name, $sw.Elapsed.TotalSeconds)
        return $true
    } catch {
        Write-Host ("===== {0} FAILED in {1:n0}s: {2} =====" -f $name, $sw.Elapsed.TotalSeconds, $_.Exception.Message)
        return $false
    }
}

# --- 0) archive the current reports (August baseline etc.) -------------------
foreach ($f in @("report.json", "noregression_report.json", "multiturn_report.json")) {
    $src = Join-Path $backend "agentic_v2\$f"
    if (Test-Path $src) { Copy-Item $src (Join-Path $before $f) -Force }
}

Write-Host "run id: $ts"
Write-Host "backend: $backend"
if (-not (Test-Path $py)) { throw "venv python not found: $py" }

Push-Location $backend
try {
    # --- 1) retrieval regression --------------------------------------------
    Step "eval_noregression" {
        $pyArgs = @("agentic_v2\eval_noregression.py")
        if ($NoGen) { $pyArgs += "--no-gen" }
        & $py @pyArgs
        if ($LASTEXITCODE -ne 0) { throw "exit $LASTEXITCODE" }
    }

    # --- 2) multi-turn ------------------------------------------------------
    Step "eval_multiturn" {
        $pyArgs = @("agentic_v2\eval_multiturn.py")
        if ($NoGen) { $pyArgs += "--no-gen" }
        & $py @pyArgs
        if ($LASTEXITCODE -ne 0) { throw "exit $LASTEXITCODE" }
    }

    # --- 3) behavioural scenarios (deterministic layer only) ----------------
    Step "run_scenarios" {
        & $py "agentic_v2\run_scenarios.py" --no-judge
        if ($LASTEXITCODE -ne 0) { throw "exit $LASTEXITCODE" }
    }
}
finally {
    Pop-Location
}

# --- 4) promptfoo P06 (needs the laptop backend up) ------------------------
if (-not $SkipPromptfoo) {
    Step "promptfoo P06" {
        & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot "run_real.ps1")
        if ($LASTEXITCODE -ne 0) { throw "promptfoo exit $LASTEXITCODE" }
    }
}

# --- 5) collect artifacts ---------------------------------------------------
foreach ($f in @("report.json", "noregression_report.json", "multiturn_report.json")) {
    $src = Join-Path $backend "agentic_v2\$f"
    if (Test-Path $src) { Copy-Item $src (Join-Path $after $f) -Force }
}
Get-ChildItem (Join-Path $testing "promptfoo\results") -Filter "P06_real_*" -ErrorAction SilentlyContinue |
    Sort-Object LastWriteTime -Descending |
    Select-Object -First 2 |
    ForEach-Object { Copy-Item $_.FullName $after -Force }

# --- 6) compact metrics table ----------------------------------------------
Write-Host ""
Write-Host "===== SUMMARY ====="
$nr = Join-Path $after "noregression_report.json"
$mt = Join-Path $after "multiturn_report.json"
$sc = Join-Path $after "report.json"
if (Test-Path $nr) {
    $j = Get-Content $nr -Raw -Encoding UTF8 | ConvertFrom-Json
    Write-Host ("noregression : n={0} Recall@1={1} Recall@4={2} Hit@k={3} MRR={4}" -f `
        $j.summary.n_scored, $j.summary.recall.'1', $j.summary.recall.'4', $j.summary.hit_at_k, $j.summary.mrr)
}
if (Test-Path $mt) {
    $j = Get-Content $mt -Raw -Encoding UTF8 | ConvertFrom-Json
    Write-Host ("multiturn    : n={0} Recall@1={1} Hit@k={2} MRR={3}" -f `
        $j.summary.n_scored, $j.summary.recall.'1', $j.summary.hit_at_k, $j.summary.mrr)
}
if (Test-Path $sc) {
    $rows = Get-Content $sc -Raw -Encoding UTF8 | ConvertFrom-Json
    $pass = ($rows | Where-Object { $_.status -eq "PASS" }).Count
    Write-Host ("scenarios    : {0}/{1} PASS" -f $pass, $rows.Count)
}

Stop-Transcript | Out-Null
Write-Host ""
Write-Host "artifacts -> $out"
