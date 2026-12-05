param(
    [switch]$IncludeJudge
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$pf = Join-Path $root "promptfoo"
Push-Location $pf
try {
    New-Item -ItemType Directory -Force "results" | Out-Null
    $runs = @(
        @{ Config = "promptfooconfig.yaml"; Out = "P01.json" },
        @{ Config = "promptfooconfig.structural.yaml"; Out = "P02.json" },
        @{ Config = "promptfooconfig.routing.yaml"; Out = "P03.json" },
        @{ Config = "promptfooconfig.negative.yaml"; Out = "P04.json" }
    )
    if ($IncludeJudge) {
        $runs += @{ Config = "promptfooconfig.judge.yaml"; Out = "P05.json" }
    }

    foreach ($run in $runs) {
        Write-Host "=== $($run.Config) ==="
        & promptfoo eval -c $run.Config --no-cache --no-progress-bar -o "results/$($run.Out)"
        Write-Host "exit=$LASTEXITCODE (P01 expects 1: the self-test must fail)"
    }
}
finally {
    Pop-Location
}
