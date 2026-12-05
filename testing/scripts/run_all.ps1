param(
    [switch]$IncludeLong,
    [switch]$SkipPromptfoo
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Push-Location $root
try {
    Write-Host "== backup =="
    & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot "backup_db.ps1")

    Write-Host "== functional plans =="
    foreach ($p in @("J01_smoke", "J02_auth_matrix", "J05_streaming", "J06_errors")) {
        & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot "run_jmeter.ps1") `
            -Plan "$p.jmx" -Label $p.Split("_")[0]
    }

    if ($IncludeLong) {
        Write-Host "== J03 load (a-e) =="
        & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot "run_load_suite.ps1") -Suite J03
        Write-Host "== J04 concurrency/soak =="
        & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot "run_load_suite.ps1") -Suite J04
    }

    Write-Host "== J07 database =="
    & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot "run_load_suite.ps1") -Suite J07

    if (-not $SkipPromptfoo) {
        Write-Host "== promptfoo =="
        Push-Location (Join-Path $root "promptfoo")
        try {
            foreach ($cfg in @(
                @{ Config = "promptfooconfig.yaml"; Out = "P01.json" },
                @{ Config = "promptfooconfig.structural.yaml"; Out = "P02.json" },
                @{ Config = "promptfooconfig.routing.yaml"; Out = "P03.json" },
                @{ Config = "promptfooconfig.negative.yaml"; Out = "P04.json" }
            )) {
                & promptfoo eval -c $cfg.Config --no-cache --no-progress-bar -o "results/$($cfg.Out)"
                Write-Host "promptfoo $($cfg.Config) exit=$LASTEXITCODE (P01: exit 1 is expected — self-test must fail)"
            }
        }
        finally { Pop-Location }
    }

    Write-Host ""
    Write-Host "DONE. Stop the backend, then run scripts\restore_db.ps1."
}
finally {
    Pop-Location
}
