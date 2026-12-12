# Paste this into a Kaggle cell AFTER the git-clone cell and BEFORE create_app.
#
# Works with either layout:
#   1) the zip itself:            /kaggle/working/Agentic-RAG-Edu-engine-a5-20261210.zip
#   2) the zip added as a Kaggle dataset (Kaggle extracts it):
#      /kaggle/input/<dataset>/Agentic-RAG-Edu-engine-a5-20261210/serving/...
#   3) any folder under /kaggle/input that already contains an
#      amended serving/phase3_indexer.py
#
# It overlays the A5 engine on PROJECT_DIR and verifies that the five required
# files carry the new metadata fields.

import shutil
import zipfile
from pathlib import Path

A5_STEM = "Agentic-RAG-Edu-engine-a5-20261210"
INPUT_ROOT = Path("/kaggle/input")

# PROJECT_DIR comes from the clone cell; fall back to the two known locations.
try:
    PROJECT_DIR
except NameError:
    PROJECT_DIR = Path("/kaggle/working/project")
    if not PROJECT_DIR.is_dir():
        PROJECT_DIR = Path("/tmp/project")
PROJECT_DIR = Path(PROJECT_DIR)
assert PROJECT_DIR.is_dir(), f"project dir not found: {PROJECT_DIR} (run the clone cell first)"


def _is_a5_root(root: Path) -> bool:
    source = root / "serving" / "phase3_indexer.py"
    if not source.is_file():
        return False
    return "amendment_date" in source.read_text(encoding="utf-8", errors="ignore")


zip_candidates = [
    Path("/kaggle/working") / f"{A5_STEM}.zip",
    PROJECT_DIR.parent / f"{A5_STEM}.zip",
    *sorted(INPUT_ROOT.rglob(f"{A5_STEM}.zip")),
]
dir_candidates = [
    *sorted((p for p in INPUT_ROOT.rglob(A5_STEM) if p.is_dir() and _is_a5_root(p)), key=lambda p: len(p.parts)),
    *sorted((p.parent.parent for p in INPUT_ROOT.rglob("serving/phase3_indexer.py") if _is_a5_root(p.parent.parent)),
            key=lambda p: len(p.parts)),
]

A5_ZIP = next((p for p in zip_candidates if p.is_file()), None)
A5_DIR = next((p for p in dir_candidates if p.is_dir()), None)

if A5_ZIP is not None:
    with zipfile.ZipFile(A5_ZIP) as archive:
        archive.extractall(PROJECT_DIR)
    print("A5 overlay applied from zip:", A5_ZIP)
elif A5_DIR is not None:
    shutil.copytree(A5_DIR, PROJECT_DIR, dirs_exist_ok=True)
    print("A5 overlay applied from folder:", A5_DIR)
else:
    listing = "\n".join(str(p) for p in sorted(INPUT_ROOT.glob("*/*"))[:40])
    raise RuntimeError(
        f"{A5_STEM} not found as a zip or an extracted folder.\n"
        "Checked:\n  " + "\n  ".join(str(p) for p in zip_candidates) + "\n"
        "Upload the zip to /kaggle/working/ or add it as a Kaggle dataset.\n"
        "Current /kaggle/input layout:\n" + (listing or "(empty)")
    )

CHECKS = {
    "serving/phase3_indexer.py": ("amendment_date", "parent_doc_id", "build_id"),
    "serving/engine_manager.py": ("calendar", "amendment_date", "effective_date"),
    "modules/vector_store/chroma_store.py": ("calendar", "amendment_date", "parent_doc_id"),
    "pipeline/rag_orchestrator.py": ("amendment_date", "status", "effective_date"),
    "modules/generation/rag_prompt.py": ("amendment_date", "valid_until", "parent_doc_id"),
}

problems = []
for rel, needles in CHECKS.items():
    path = PROJECT_DIR / rel
    text = path.read_text(encoding="utf-8", errors="ignore") if path.is_file() else ""
    missing = [n for n in needles if n not in text]
    if missing:
        problems.append(f"{rel}: missing {missing}")
    else:
        print(f"  OK {rel}")
if problems:
    raise RuntimeError("A5 overlay incomplete:\n  " + "\n  ".join(problems))

print("phase3_indexer path:", (PROJECT_DIR / "serving/phase3_indexer.py").resolve())
print("A5 code verified: all five files carry the new metadata fields")
