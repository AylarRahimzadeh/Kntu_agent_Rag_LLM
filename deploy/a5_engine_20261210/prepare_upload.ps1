# Build a Kaggle-upload folder for the A5 engine patch.
# Run from anywhere:
#   powershell -ExecutionPolicy Bypass -File deploy\a5_engine_20261210\prepare_upload.ps1

$ErrorActionPreference = "Stop"
$root = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$out = Join-Path $PSScriptRoot "upload"

if (Test-Path $out) { Remove-Item $out -Recurse -Force }
$paths = @(
    "serving",
    "modules\vector_store",
    "modules\generation",
    "pipeline"
)
foreach ($p in $paths) {
    New-Item -ItemType Directory -Force -Path (Join-Path $out $p) | Out-Null
}

$files = @(
    "Agentic-RAG-Edu-main\serving\phase3_indexer.py",
    "Agentic-RAG-Edu-main\serving\engine_manager.py",
    "Agentic-RAG-Edu-main\modules\vector_store\chroma_store.py",
    "Agentic-RAG-Edu-main\pipeline\rag_orchestrator.py",
    "Agentic-RAG-Edu-main\modules\generation\rag_prompt.py"
)
foreach ($rel in $files) {
    $src = Join-Path $root $rel
    $dest = Join-Path $out ($rel -replace "^Agentic-RAG-Edu-main\\", "")
    Copy-Item $src $dest -Force
    Write-Output "copied $rel"
}

$chunks = Join-Path $root "dataset-audit\knowledge\chunks.jsonl"
Copy-Item $chunks (Join-Path $out "chunks.jsonl") -Force
$hash = (Get-FileHash (Join-Path $out "chunks.jsonl") -Algorithm SHA256).Hash.ToLower()
Write-Output "copied chunks.jsonl  sha256=$hash"
Write-Output "UPLOAD_DIR=$out"
