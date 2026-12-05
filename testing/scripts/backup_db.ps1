param(
    [string]$Backend = "",
    [string]$Dest = ""
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
if (-not $Backend) { $Backend = Join-Path $root "..\KNTU-Agentic-RAG-Chatbot-main\backend" }
if (-not $Dest) { $Dest = Join-Path $root "backups" }
$Backend = (Resolve-Path $Backend).Path
New-Item -ItemType Directory -Force $Dest | Out-Null

$ts = Get-Date -Format "yyyyMMdd_HHmmss"
foreach ($name in @("kntu_rag.db", "users_state.json")) {
    $src = Join-Path $Backend $name
    if (Test-Path $src) {
        Copy-Item $src (Join-Path $Dest "$name.prebak_$ts") -Force
        Write-Host "backup: $src -> $Dest\$name.prebak_$ts"
    }
}
# Pristine copies are only written once, so the restore target is stable.
foreach ($name in @("kntu_rag.db", "users_state.json")) {
    $src = Join-Path $Backend $name
    $pristine = Join-Path $Dest "$name.pristine"
    if ((Test-Path $src) -and -not (Test-Path $pristine)) {
        Copy-Item $src $pristine -Force
        Write-Host "pristine: $pristine"
    }
}
