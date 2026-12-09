# Build the full engine zip with PowerShell (no Python).
# Usage:
#   powershell -ExecutionPolicy Bypass -File deploy\a5_engine_20261210\build_engine_zip.ps1

$ErrorActionPreference = "Stop"
$root = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$engine = Join-Path $root "Agentic-RAG-Edu-main"
$stage = Join-Path $PSScriptRoot "upload\engine_stage"
$zip = Join-Path $PSScriptRoot "upload\Agentic-RAG-Edu-engine-a5-20261210.zip"

if (-not (Test-Path $engine)) { throw "engine folder not found: $engine" }
if (Test-Path $stage) { Remove-Item $stage -Recurse -Force }
New-Item -ItemType Directory -Force -Path $stage | Out-Null

# robocopy exit codes 0-7 are success
& robocopy $engine $stage /E `
    /XD "__pycache__" ".pytest_cache" ".git" ".venv" ".venv312" "node_modules" `
    /XF "*.pyc" "*.pyo" ".env" `
    /NFL /NDL /NJH /NJS /NP | Out-Null
if ($LASTEXITCODE -ge 8) { throw "robocopy failed with $LASTEXITCODE" }

Copy-Item (Join-Path $PSScriptRoot "README.md") (Join-Path $stage "A5_DEPLOY_README.md") -Force

if (Test-Path $zip) { Remove-Item $zip -Force }
Add-Type -AssemblyName System.IO.Compression.FileSystem
Add-Type -AssemblyName System.IO.Compression
$archive = [System.IO.Compression.ZipFile]::Open($zip, [System.IO.Compression.ZipArchiveMode]::Create)
try {
    foreach ($file in (Get-ChildItem $stage -Recurse -File | Sort-Object FullName)) {
        $rel = $file.FullName.Substring($stage.Length + 1).Replace("\", "/")
        [System.IO.Compression.ZipFileExtensions]::CreateEntryFromFile(
            $archive,
            $file.FullName,
            $rel,
            [System.IO.Compression.CompressionLevel]::Optimal
        ) | Out-Null
    }
} finally {
    $archive.Dispose()
}

$archive = [System.IO.Compression.ZipFile]::OpenRead($zip)
try {
    $names = @($archive.Entries | ForEach-Object { $_.FullName })
    $required = @(
        "serving/phase3_indexer.py",
        "serving/engine_manager.py",
        "modules/vector_store/chroma_store.py",
        "pipeline/rag_orchestrator.py",
        "modules/generation/rag_prompt.py",
        "requirements.txt"
    )
    foreach ($name in $required) {
        if ($names -contains $name) {
            Write-Output "OK   $name"
        } else {
            Write-Output "MISS $name"
        }
    }
} finally {
    $archive.Dispose()
}

$sizeMb = [math]::Round((Get-Item $zip).Length / 1MB, 2)
Write-Output "ZIP=$zip"
Write-Output "SIZE_MB=$sizeMb"
Write-Output "FILES=$((Get-ChildItem $stage -Recurse -File).Count)"
