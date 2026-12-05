param(
    [string]$Backend = "",
    [string]$Source = "",
    [switch]$Force
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
if (-not $Backend) { $Backend = Join-Path $root "..\KNTU-Agentic-RAG-Chatbot-main\backend" }
if (-not $Source) { $Source = Join-Path $root "backups" }
$Backend = (Resolve-Path $Backend).Path

if ((Get-Process -Name python -ErrorAction SilentlyContinue | Where-Object { $_.Path -like "*\.venv\Scripts\python.exe" })) {
    if (-not $Force) {
        throw "A backend python process is running. Stop it before restoring the SQLite file (or pass -Force to override)."
    }
}

$db = Join-Path $Source "kntu_rag.db.pristine"
$users = Join-Path $Source "users_state.json.pristine"
if (-not (Test-Path $db)) { throw "Missing pristine DB: $db" }

Copy-Item $db (Join-Path $Backend "kntu_rag.db") -Force
Remove-Item (Join-Path $Backend "kntu_rag.db-wal"), (Join-Path $Backend "kntu_rag.db-shm") -ErrorAction SilentlyContinue
if (Test-Path $users) { Copy-Item $users (Join-Path $Backend "users_state.json") -Force }

$hash = (Get-FileHash -Algorithm SHA256 (Join-Path $Backend "kntu_rag.db")).Hash
Write-Host "restored kntu_rag.db from $db"
Write-Host "sha256=$hash"
