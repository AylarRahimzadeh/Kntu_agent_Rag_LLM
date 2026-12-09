# Run the A5 smoke harness from the repository root with env loaded from .env.
# Usage:
#   powershell -ExecutionPolicy Bypass -File deploy\a5_engine_20261210\run_smoke.ps1
#   powershell -ExecutionPolicy Bypass -File deploy\a5_engine_20261210\run_smoke.ps1 --json-out testing\reports\a5_engine_redeploy_20261209\smoke_live.json

$ErrorActionPreference = "Stop"
$root = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path

$envFiles = @(
    "D:\Thesis\final_match\KNTU-Agentic-RAG-Chatbot-main\backend\.env",
    (Join-Path $root "KNTU-Agentic-RAG-Chatbot-main\backend\.env")
)
foreach ($file in $envFiles) {
    if (-not (Test-Path $file)) { continue }
    Get-Content $file | ForEach-Object {
        if ($_ -match '^\s*([^#=]+)=(.*)$') {
            $name = $matches[1].Trim()
            $value = $matches[2].Trim()
            if (-not [Environment]::GetEnvironmentVariable($name, "Process")) {
                Set-Item -Path "Env:$name" -Value $value
            }
        }
    }
    Write-Output "loaded env from $file"
    break
}

if (-not $env:RAG_REMOTE_URL) {
    Write-Output "RAG_REMOTE_URL is not set; smoke will report BLOCKED."
}

Set-Location $root
& python "testing\a5_smoke.py" @args
$code = $LASTEXITCODE
Write-Output "SMOKE_EXIT=$code"
exit $code
