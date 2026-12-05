"""Inventory the corpus that actually belongs to this project.

Sources (nothing outside ``D:\\Thesis\\final_match`` is used):

* ``final_database/Text_based/*.pdf``  - text-layer PDFs
* ``final_database/scanned/*_OCR.pdf`` - image-only PDFs
* ``KNTU-.../backend/uploaded_docs/ingestion/job_*/original.pdf``
* ``KNTU-.../backend/uploaded_docs/ingestion/job_*/raw.md`` / ``approved.md``
* ``KNTU-.../backend/uploaded_docs/<uuid>.md`` (direct Markdown uploads)
* ``KNTU-.../backend/kntu_rag.db`` (ingestion job metadata)

The goal is to answer, from files on disk, which PDFs have a Gemini Markdown
conversion and which are still missing.

Usage:
    uv run python hardware/python/inventory_project_corpus.py
"""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FINAL = ROOT / "final_database"
BACKEND = ROOT / "KNTU-Agentic-RAG-Chatbot-main" / "backend"
UPLOADS = BACKEND / "uploaded_docs"
DB = BACKEND / "kntu_rag.db"
OUT = ROOT / "hardware" / "data" / "project_corpus_inventory.json"

FRONTMATTER = re.compile(r"\A---\s*\n.*?\n---\s*\n", re.DOTALL)
SPACE = re.compile(r"\s+")


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def body(text: str) -> str:
    return FRONTMATTER.sub("", text).strip()


def norm(text: str) -> str:
    return SPACE.sub(" ", body(text)).strip()


def main() -> int:
    final_pdfs = sorted(FINAL.rglob("*.pdf"))
    final_by_hash: dict[str, list[Path]] = {}
    for path in final_pdfs:
        final_by_hash.setdefault(sha256(path), []).append(path)

    uploaded_pdfs = sorted(UPLOADS.rglob("original.pdf"))
    uploaded_by_hash: dict[str, list[Path]] = {}
    for path in uploaded_pdfs:
        uploaded_by_hash.setdefault(sha256(path), []).append(path)

    md_files = sorted(UPLOADS.rglob("*.md"))
    md_by_norm: dict[str, list[Path]] = {}
    for path in md_files:
        text = path.read_text(encoding="utf-8", errors="replace")
        n = norm(text)
        if not n:
            continue
        md_by_norm.setdefault(hashlib.sha256(n.encode("utf-8")).hexdigest()[:12], []).append(path)

    jobs = []
    if DB.exists():
        con = sqlite3.connect(DB)
        con.row_factory = sqlite3.Row
        try:
            for row in con.execute(
                "select id, original_filename, status, raw_md_path, approved_md_path, "
                "regulation_title, regulation_key from ingestion_jobs order by id"
            ):
                jobs.append(dict(row))
        finally:
            con.close()

    coverage = []
    for h, paths in sorted(final_by_hash.items(), key=lambda kv: kv[1][0].name):
        uploaded = uploaded_by_hash.get(h, [])
        coverage.append(
            {
                "files": [str(p.relative_to(ROOT)) for p in paths],
                "sha256_12": h[:12],
                "bytes": paths[0].stat().st_size,
                "has_uploaded_copy": bool(uploaded),
                "uploaded_jobs": [
                    p.parent.name for p in uploaded
                ],
            }
        )

    orphan_uploads = [
        {
            "job_dir": paths[0].parent.name,
            "files": [str(p.relative_to(ROOT)) for p in paths],
            "sha256_12": h[:12],
            "bytes": paths[0].stat().st_size,
        }
        for h, paths in uploaded_by_hash.items()
        if h not in final_by_hash
    ]

    inventory = {
        "final_database": {
            "pdf_count": len(final_pdfs),
            "unique_hashes": len(final_by_hash),
            "text_based": len(list((FINAL / "Text_based").glob("*.pdf"))),
            "scanned": len(list((FINAL / "scanned").glob("*.pdf"))),
        },
        "uploaded_docs": {
            "original_pdf_files": len(uploaded_pdfs),
            "unique_pdf_hashes": len(uploaded_by_hash),
            "markdown_files": len(md_files),
            "unique_markdown_documents": len(md_by_norm),
        },
        "ingestion_jobs": jobs,
        "coverage": coverage,
        "uploaded_pdfs_not_in_final_database": orphan_uploads,
        "markdown_documents": [
            {
                "digest": h,
                "files": [str(p.relative_to(UPLOADS)) for p in paths],
                "chars": len(norm(paths[0].read_text(encoding="utf-8", errors="replace"))),
            }
            for h, paths in sorted(md_by_norm.items(), key=lambda kv: -len(kv[1]))
        ],
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(inventory, ensure_ascii=False, indent=2), encoding="utf-8")

    print(
        f"final_database: {inventory['final_database']['pdf_count']} PDFs "
        f"({inventory['final_database']['text_based']} text, "
        f"{inventory['final_database']['scanned']} scanned), "
        f"{inventory['final_database']['unique_hashes']} unique"
    )
    print(
        f"uploaded_docs: {len(uploaded_pdfs)} original.pdf files "
        f"({len(uploaded_by_hash)} unique), {len(md_files)} .md files "
        f"({len(md_by_norm)} unique documents)"
    )
    print(f"ingestion jobs: {len(jobs)}")
    for job in jobs:
        print(
            f"  job {job['id']:2d} {job['status']:<12} "
            f"{job['original_filename'][:60]:60s} "
            f"raw={'Y' if job['raw_md_path'] else '-'} "
            f"approved={'Y' if job['approved_md_path'] else '-'}"
        )
    matched = sum(1 for c in coverage if c["has_uploaded_copy"])
    print(f"final PDFs with an uploaded copy: {matched}/{len(coverage)}")
    print(f"uploaded PDFs not in final_database: {len(orphan_uploads)}")
    for item in orphan_uploads:
        print(f"  {item['job_dir']} {item['bytes']} bytes")
    print(f"wrote {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
