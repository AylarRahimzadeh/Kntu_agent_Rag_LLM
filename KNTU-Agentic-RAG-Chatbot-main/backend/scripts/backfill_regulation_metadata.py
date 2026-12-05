"""Backfill regulation metadata (year / approval date / title) for existing docs.

Run from the ``backend`` directory:

    .\\.venv\\Scripts\\python.exe -m scripts.backfill_regulation_metadata
    .\\.venv\\Scripts\\python.exe -m scripts.backfill_regulation_metadata --no-reindex

The canonical copy is written as YAML front-matter into each stored Markdown
file; the DB columns are mirrored for the admin UI.  Existing documents are
marked ``metadata_confirmed=False`` so the education officer can review the
auto-extracted year in «مدیریت اسناد».
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

# Allow ``python -m scripts...`` and direct execution from backend/.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from config import UPLOAD_DIR  # noqa: E402
from database import SessionLocal, ensure_schema  # noqa: E402
from models import Document, IngestionJob  # noqa: E402
from services import rag_remote  # noqa: E402
from services import regulation_metadata as regmeta  # noqa: E402


def _read_markdown(path: Path) -> str | None:
    if path.suffix.lower() != ".md" or not path.exists():
        return None
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--no-reindex",
        action="store_true",
        help="only update files/DB; skip sending documents to the RAG engine",
    )
    args = parser.parse_args()

    ensure_schema()
    db = SessionLocal()
    updated = skipped = indexed = failed = job_updated = 0
    try:
        docs = db.query(Document).order_by(Document.id).all()
        for doc in docs:
            path = UPLOAD_DIR / doc.filename
            markdown = _read_markdown(path)
            if markdown is None:
                skipped += 1
                continue

            metadata = regmeta.parse_frontmatter(markdown)
            confirmed = bool(getattr(doc, "metadata_confirmed", False))
            if not regmeta.has_meaningful_metadata(metadata):
                candidates = regmeta.extract_candidates(
                    markdown, doc.original_name or doc.filename
                )
                metadata = candidates["suggested"]
                confirmed = False
            if not regmeta.has_meaningful_metadata(metadata):
                skipped += 1
                continue

            markdown = regmeta.upsert_frontmatter(markdown, metadata)
            path.write_text(markdown, encoding="utf-8")
            regmeta.apply_metadata_to_object(doc, metadata)
            # Existing rows were never confirmed by a human.
            doc.metadata_confirmed = confirmed
            updated += 1

            if not args.no_reindex and rag_remote.is_enabled():
                try:
                    result = rag_remote.index_document(
                        regmeta.engine_document_name(metadata, doc.original_name),
                        markdown,
                    )
                    doc.remote_doc_id = result.get("doc_id")
                    doc.status = "indexed"
                    indexed += 1
                except rag_remote.RemoteUnavailable as exc:
                    print(f"  ! reindex failed for {doc.original_name}: {exc}")
                    doc.status = "error"
                    failed += 1

            print(
                f"[{doc.id}] {doc.original_name} -> "
                f"{metadata.get('regulation_title')!r} "
                f"(year={metadata.get('regulation_year')}, "
                f"date={metadata.get('approval_date')})"
            )

        # Ingestion jobs still in review also get advisory metadata, so the
        # recent-jobs table and the step-2 identity card show a year immediately.
        for job in db.query(IngestionJob).order_by(IngestionJob.id).all():
            path = Path(job.approved_md_path or job.raw_md_path or "")
            markdown = _read_markdown(path) if path else None
            if markdown is None:
                continue
            metadata = regmeta.parse_frontmatter(markdown)
            if not regmeta.has_meaningful_metadata(metadata):
                metadata = regmeta.extract_candidates(
                    markdown, job.original_filename
                )["suggested"]
            if not regmeta.has_meaningful_metadata(metadata):
                continue
            if regmeta.has_meaningful_metadata(regmeta.metadata_from_object(job)):
                continue  # never overwrite an already-confirmed identity
            regmeta.apply_metadata_to_object(job, metadata)
            job_updated += 1

        db.commit()
    finally:
        db.close()

    print(
        f"\nupdated={updated} skipped={skipped} reindexed={indexed} "
        f"failed={failed} ingestion_jobs={job_updated}"
    )
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
