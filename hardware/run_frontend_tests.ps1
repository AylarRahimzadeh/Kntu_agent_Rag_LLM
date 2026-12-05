# Run the full text front-end testbench against every generated token vector.
#
# Usage:
#   cd hardware
#   powershell -ExecutionPolicy Bypass -File .\run_frontend_tests.ps1
#
# Compiles once, elaborates once, then runs one xsim invocation per vector.
# Results are summarised on the console and written to
# data/frontend_results.json and data/frontend_test.log.

$ErrorActionPreference = "Stop"

$bin  = "C:\Xilinx\Vivado\2019.1\bin"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path

Push-Location $root
try {
    $logPath     = Join-Path $root "data\frontend_test.log"
    $resultsPath = Join-Path $root "data\frontend_results.json"
    New-Item -ItemType Directory -Force -Path (Join-Path $root "data") | Out-Null
    "front-end test run $(Get-Date -Format o)" | Set-Content -Path $logPath -Encoding UTF8

    Write-Host "== xvlog =="
    $compile = & "$bin\xvlog.bat" -sv `
        rtl/utf8_decoder.sv `
        rtl/persian_mapper.sv `
        rtl/persian_tokenizer.sv `
        rtl/text_frontend.sv `
        tb/tb_text_frontend.sv 2>&1
    $compileText = ($compile | Out-String)
    Write-Host $compileText.TrimEnd()
    Add-Content -Path $logPath -Value $compileText -Encoding UTF8
    if ($LASTEXITCODE -ne 0) { throw "xvlog failed with exit code $LASTEXITCODE" }

    Write-Host "== xelab =="
    $elab = & "$bin\xelab.bat" -debug typical tb_text_frontend -s sim_frontend 2>&1
    $elabText = ($elab | Out-String)
    Write-Host $elabText.TrimEnd()
    Add-Content -Path $logPath -Value $elabText -Encoding UTF8
    if ($LASTEXITCODE -ne 0) { throw "xelab failed with exit code $LASTEXITCODE" }

    $manifest = Get-Content "data/vectors/manifest.json" -Raw | ConvertFrom-Json
    $results  = @()
    $passed   = 0
    $failed   = @()

    foreach ($vector in $manifest.vectors) {
        $base = $vector.base

        Copy-Item "data/vectors/$base.bytes.hex" "data/vectors/current.bytes.hex" -Force
        Copy-Item "data/vectors/$base.tokens.hex" "data/vectors/current.tokens.hex" -Force
        Copy-Item "data/vectors/$base.sizes"     "data/vectors/current.sizes"     -Force

        $sim    = & "$bin\xsim.bat" sim_frontend -runall 2>&1
        $simTxt = ($sim | Out-String)
        $pass   = [bool]($simTxt -match "PASS bytes=")

        $stats  = [regex]::Match($simTxt, "STATS bytes=(\d+) tokens=(\d+) cycles=(\d+)")
        $cycles = if ($stats.Success) { [int]$stats.Groups[3].Value } else { -1 }

        $results += [pscustomobject]@{
            vector = $base
            kind   = $vector.kind
            bytes  = $vector.bytes
            tokens = $vector.tokens
            cycles = $cycles
            pass   = $pass
        }

        if ($pass) {
            $passed++
            $line = "PASS $base"
            Write-Host $line
            Add-Content -Path $logPath -Value $line -Encoding UTF8
        } else {
            $failed += $base
            $line = "FAIL $base"
            Write-Host $line
            Add-Content -Path $logPath -Value $line -Encoding UTF8
            Add-Content -Path $logPath -Value $simTxt -Encoding UTF8
            Write-Host $simTxt.TrimEnd()
        }
    }

    $summary = [pscustomobject]@{
        timestamp = (Get-Date -Format o)
        total     = $results.Count
        passed    = $passed
        failed    = $failed.Count
        results   = $results
    }
    $summary | ConvertTo-Json -Depth 5 | Set-Content -Path $resultsPath -Encoding UTF8

    Write-Host ""
    Write-Host ("{0}/{1} vectors passed" -f $passed, $results.Count)
    if ($failed.Count -gt 0) {
        Write-Host ("failed: {0}" -f ($failed -join ", "))
        exit 1
    }
} finally {
    Pop-Location
}
