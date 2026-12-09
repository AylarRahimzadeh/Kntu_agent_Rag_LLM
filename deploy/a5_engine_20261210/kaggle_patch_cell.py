# Paste this into a Kaggle cell AFTER Cell 1 (git clone) and BEFORE Cell 4
# (create_app).  Upload Agentic-RAG-Edu-engine-a5-20261210.zip to
# /kaggle/working/ first.
#
# It extracts the A5 engine over /kaggle/working/project and verifies that the
# five required files contain the new metadata fields.

import os
import zipfile

PROJECT = "/kaggle/working/project"
ZIP = "/kaggle/working/Agentic-RAG-Edu-engine-a5-20261210.zip"

assert os.path.isdir(PROJECT), PROJECT
assert os.path.exists(ZIP), ZIP

with zipfile.ZipFile(ZIP) as archive:
    archive.extractall(PROJECT)

checks = {
    "serving/phase3_indexer.py": ("amendment_date", "parent_doc_id", "build_id"),
    "serving/engine_manager.py": ("calendar", "amendment_date", "effective_date"),
    "modules/vector_store/chroma_store.py": ("calendar", "amendment_date", "parent_doc_id"),
    "pipeline/rag_orchestrator.py": ("amendment_date", "status", "effective_date"),
    "modules/generation/rag_prompt.py": ("amendment_date", "valid_until", "parent_doc_id"),
}
for rel, needles in checks.items():
    path = os.path.join(PROJECT, rel)
    assert os.path.exists(path), path
    text = open(path, encoding="utf-8").read()
    missing = [n for n in needles if n not in text]
    assert not missing, (rel, missing)

import importlib
import serving.phase3_indexer as phase3
import serving.engine_manager as engine_manager

print("A5 code patched OK")
print("phase3_indexer:", phase3.__file__)
print("engine_manager :", engine_manager.__file__)
print("phase3 contains amendment_date:", "amendment_date" in open(phase3.__file__, encoding="utf-8").read())
print("manager contains calendar:", "calendar" in open(engine_manager.__file__, encoding="utf-8").read())
