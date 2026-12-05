param(
    [ValidateSet("J03", "J04", "J07")][string]$Suite = "J03"
)

$ErrorActionPreference = "Stop"
$runner = Join-Path $PSScriptRoot "run_jmeter.ps1"

$runs = @()
switch ($Suite) {
    "J03" {
        $runs = @(
            @{ Label = "J03a"; Extra = "-Jthreads=1 -Jramp=1 -Jduration=120" },
            @{ Label = "J03b"; Extra = "-Jthreads=5 -Jramp=15 -Jduration=300" },
            @{ Label = "J03c"; Extra = "-Jthreads=10 -Jramp=30 -Jduration=300" },
            @{ Label = "J03d"; Extra = "-Jthreads=25 -Jramp=60 -Jduration=300" },
            @{ Label = "J03e"; Extra = "-Jthreads=50 -Jramp=60 -Jduration=300" }
        )
        $plan = "J03_load_chat.jmx"
    }
    "J04" {
        $runs = @(
            @{ Label = "J04"; Extra = "" }
        )
        $plan = "J04_concurrency_burst.jmx"
    }
    "J07" {
        $runs = @(
            @{ Label = "J07"; Extra = "" }
        )
        $plan = "J07_db.jmx"
    }
}

foreach ($run in $runs) {
    Write-Host "=== $($run.Label) ==="
    $cmd = @("-NoProfile", "-ExecutionPolicy", "Bypass", "-File", $runner,
             "-Plan", $plan, "-Label", $run.Label)
    if ($run.Extra) { $cmd += @("-ExtraArgs", $run.Extra) }
    & powershell @cmd
    if ($LASTEXITCODE -ne 0) { Write-Host "WARN $($run.Label) exit=$LASTEXITCODE (JMeter non-zero = assertion failures, results kept)" }
}
Write-Host "SUITE $Suite DONE"
