param(
    [int]$Port = 8000,
    [int]$WaitSeconds = 40
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$python = Join-Path $root "..\KNTU-Agentic-RAG-Chatbot-main\backend\.venv\Scripts\python.exe"
$logDir = Join-Path $root "jmeter\results"
New-Item -ItemType Directory -Force $logDir | Out-Null

$env:MOCK_PORT = "$Port"
$stdout = Join-Path $logDir "backend-stdout.log"
$stderr = Join-Path $logDir "backend-stderr.log"

$proc = Start-Process -FilePath $python `
    -ArgumentList "scripts\run_backend_mock.py" `
    -WorkingDirectory $root `
    -RedirectStandardOutput $stdout `
    -RedirectStandardError $stderr `
    -PassThru -WindowStyle Hidden

Write-Host "backend pid=$($proc.Id) logs: $stdout / $stderr"

for ($i = 0; $i -lt $WaitSeconds; $i++) {
    Start-Sleep -Seconds 1
    try {
        $r = Invoke-WebRequest "http://127.0.0.1:$Port/" -TimeoutSec 2 -UseBasicParsing
        if ($r.StatusCode -eq 200) {
            Write-Host "backend READY after $($i + 1)s"
            exit 0
        }
    } catch { }
}
Write-Host "backend NOT READY after $WaitSeconds s - see $stderr"
exit 1
