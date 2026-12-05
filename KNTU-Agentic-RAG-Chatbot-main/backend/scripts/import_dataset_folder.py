"""Import the whole ``final_database`` folder into the web app.

This is the bulk path used to bring the thesis dataset online without going
through the per-file wizard:

1. backs up ``kntu_rag.db`` and ``uploaded_docs/`` (unless ``--skip-backup``);
2. pairs every PDF in ``final_database`` with its converted Markdown in
   ``uploaded_docs/corpus`` and verifies the recorded ``source_sha256``;
3. refuses incomplete conversions (``missing_pages`` in the front-matter)
   unless ``--allow-partial`` is given;
4. de-duplicates stale ``documents`` rows and records one row per file;
5. materialises the Markdown under ``uploaded_docs/<uuid>.md``;
6. indexes each document on the remote RAG engine when ``RAG_REMOTE_URL`` is
   configured — otherwise leaves it ``pending`` so ``--reindex-only`` can finish
   the job once the engine URL is available.

Run from the ``backend`` directory with the backend virtualenv::

    .\\.venv\\Scripts\\python.exe -m scripts.import_dataset_folder --dry-run
    .\\.venv\\Scripts\\python.exe -m scripts.import_dataset_folder
    .\\.venv\\Scripts\\python.exe -m scripts.import_dataset_folder --reindex-only

Useful flags:
    --source DIR        PDF folder (default: <repo>/final_database)
    --md-dir DIR        converted Markdown folder (default: uploaded_docs/corpus)
    --dry-run           plan only, no DB/file/index changes
    --force             re-import and re-index documents that are already indexed
    --no-index          register files only; do not call the RAG engine
    --convert-missing   convert PDFs that have no Markdown (spends Gemini quota)
    --allow-partial     import Markdown whose front-matter lists missing pages
    --only PATTERN      limit to matching file names (repeatable, glob syntax)
    --report PATH       write the JSON report here
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import re
import shutil
import sqlite3
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

BACKEND = Path(__file__).resolve().parents[1]
ROOT = BACKEND.parents[1]
sys.path.insert(0, str(BACKEND))

import config  # noqa: E402
from database import SessionLocal, ensure_schema  # noqa: E402
from models import Document  # noqa: E402
from services import document_service, rag_remote  # noqa: E402
from services import regulation_metadata as regmeta  # noqa: E402
from services.gemini_converter import convert_pdf_to_markdown_gemini  # noqa: E402

DEFAULT_SOURCE = ROOT / "final_database"
DEFAULT_MD_DIR = config.UPLOAD_DIR / "corpus"
DEFAULT_REPORT = BACKEND / "import_report.json"
BACKUP_ROOT = ROOT / "testing" / "backups"

_STORED_NAME_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\.md$")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _stamp() -> str:
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _missing_pages(metadata: Dict[str, Any]) -> List[int]:
    raw = metadata.get("missing_pages")
    if raw in (None, "", []):
        return []
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except ValueError:
            raw = [part.strip() for part in raw.strip("[] ").split(",") if part.strip()]
    try:
        return sorted(int(page) for page in raw)
    except (TypeError, ValueError):
        return []


def _read_markdown(path: Path) -> Optional[str]:
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None


def _prepare_markdown(
    markdown: str, pdf_name: str, source_sha256: str
) -> tuple[str, Dict[str, Any]]:
    """Return Markdown with canonical front-matter plus the metadata dict."""
    metadata = regmeta.parse_frontmatter(markdown)
    if not regmeta.has_meaningful_metadata(metadata):
        metadata = regmeta.extract_candidates(markdown, pdf_name)["suggested"]
    # Provenance is authoritative from the file that was just read.
    metadata["source_pdf"] = pdf_name
    metadata["source_sha256"] = source_sha256
    prepared = regmeta.upsert_frontmatter(markdown, metadata)
    return prepared, metadata


def _materialize(markdown: str) -> tuple[str, Path]:
    stored_name = f"{uuid.uuid4()}.md"
    destination = config.UPLOAD_DIR / stored_name
    destination.write_text(markdown, encoding="utf-8", newline="\n")
    return stored_name, destination


def _engine_document_name(metadata: Dict[str, Any], fallback: str) -> str:
    return regmeta.engine_document_name(metadata, fallback)


def _backup_database() -> Path:
    """SQLite online backup + a copy of the uploaded documents."""
    target = BACKUP_ROOT / f"dataset_import_{_stamp()}"
    target.mkdir(parents=True, exist_ok=False)

    source_db = config.BASE_DIR / "kntu_rag.db"
    if source_db.exists():
        source = sqlite3.connect(f"file:{source_db}?mode=ro", uri=True)
        destination = sqlite3.connect(target / "kntu_rag.db")
        try:
            source.backup(destination)
        finally:
            destination.close()
            source.close()

    if config.UPLOAD_DIR.exists():
        shutil.copytree(config.UPLOAD_DIR, target / "uploaded_docs")

    return target


def _delete_remote_best_effort(doc: Document) -> None:
    if not doc.remote_doc_id or not rag_remote.is_enabled():
        return
    try:
        rag_remote.delete_document(doc.remote_doc_id)
    except rag_remote.RemoteUnavailable:
        pass


def _index_document(
    db,
    doc: Document,
    markdown: str,
    metadata: Dict[str, Any],
    *,
    actor: str,
    allow_index: bool = True,
) -> str:
    """Push one doc to the engine and return ``indexed``/``pending``/``error: …``."""
    if not allow_index or not rag_remote.is_enabled():
        doc.status = "pending"
        doc.remote_doc_id = None
        reason = (
            "ایندکس در این اجرا غیرفعال بود (--no-index)"
            if not allow_index
            else "در انتظار اتصال موتور RAG (RAG_REMOTE_URL خالی است)"
        )
        document_service.log_index_event(
            db,
            doc,
            "upload",
            "pending",
            detail=reason,
            actor=actor,
            commit=False,
        )
        return "pending"

    try:
        result = rag_remote.index_document(
            _engine_document_name(metadata, doc.original_name or doc.filename),
            markdown,
        )
    except rag_remote.RemoteUnavailable as exc:
        doc.status = "error"
        document_service.log_index_event(
            db,
            doc,
            "upload",
            "error",
            detail=f"ایندکس موتور ناموفق: {exc}"[:500],
            actor=actor,
            commit=False,
        )
        return f"error: {exc}"

    doc.remote_doc_id = result.get("doc_id")
    doc.status = "indexed"
    document_service.log_index_event(
        db,
        doc,
        "upload",
        "indexed",
        detail="ایندکس گروهی دیتاست",
        actor=actor,
        commit=False,
    )
    return "indexed"


def _apply_metadata(doc: Document, metadata: Dict[str, Any]) -> None:
    doc.regulation_title = metadata.get("regulation_title")
    doc.regulation_key = metadata.get("regulation_key")
    doc.regulation_year = metadata.get("regulation_year")
    doc.approval_date = metadata.get("approval_date")
    doc.issued_by = metadata.get("issued_by")
    doc.is_current = bool(metadata.get("is_current", True))
    # The importer never invents a human confirmation.
    doc.metadata_confirmed = bool(getattr(doc, "metadata_confirmed", False))


# ---------------------------------------------------------------------------
# Main import
# ---------------------------------------------------------------------------

async def _read_or_convert(
    pdf: Path,
    md_path: Path,
    *,
    allow_partial: bool,
    convert_missing: bool,
    entry: Dict[str, Any],
) -> Optional[str]:
    """Return usable Markdown for a PDF, or ``None`` when it must be skipped."""
    markdown = _read_markdown(md_path) if md_path.exists() else None

    if markdown is None:
        if not convert_missing:
            entry["status"] = "missing_markdown"
            entry["error"] = "مارک‌داون متناظر پیدا نشد (برای تبدیل از --convert-missing استفاده کنید)"
            return None
        entry["md_source"] = "gemini"
        try:
            result = await convert_pdf_to_markdown_gemini(pdf.read_bytes(), pdf.name)
        except Exception as exc:  # noqa: BLE001 — keep importing the rest
            entry["status"] = "failed"
            entry["error"] = f"تبدیل Gemini ناموفق: {exc}"[:500]
            return None
        markdown = result["markdown"]
        md_path.parent.mkdir(parents=True, exist_ok=True)
        md_path.write_text(markdown, encoding="utf-8")
        entry["parts"] = result.get("parts")
    else:
        entry["md_source"] = "corpus"

    metadata, _body = regmeta.split_frontmatter(markdown)
    expected = metadata.get("source_sha256")
    if expected:
        actual = _sha256_file(pdf)
        if str(expected).strip().lower() != actual:
            entry["status"] = "stale_markdown"
            entry["error"] = "هش مارک‌داون با PDF مطابقت ندارد؛ ابتدا دوباره تبدیل کنید"
            return None

    missing = _missing_pages(metadata)
    entry["missing_pages"] = missing
    if missing and not allow_partial:
        entry["status"] = "partial"
        entry["error"] = (
            f"{len(missing)} صفحه در مارک‌داون غایب است: {missing}. "
            "با --allow-partial وارد کنید یا ابتدا صفحه‌ها را بازیابی کنید."
        )
        return None

    entry["pages"] = metadata.get("pages")
    return markdown


async def _import_all(args: argparse.Namespace) -> Dict[str, Any]:
    source = Path(args.source).resolve()
    md_dir = Path(args.md_dir).resolve()

    entries: Dict[str, Dict[str, Any]] = {}
    summary = {
        "source": str(source),
        "md_dir": str(md_dir),
        "remote_enabled": rag_remote.is_enabled(),
        "dry_run": bool(args.dry_run),
        "imported": 0,
        "updated": 0,
        "skipped": 0,
        "failed": 0,
        "pending": 0,
        "duplicates_removed": 0,
        "started_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }

    if not source.exists():
        raise SystemExit(f"source folder not found: {source}")

    pdfs = sorted(source.rglob("*.pdf"))
    if args.only:
        patterns = [pattern.lower() for pattern in args.only]
        pdfs = [
            pdf for pdf in pdfs
            if any(Path(pdf.name).match(pattern) for pattern in patterns)
        ]
    if not pdfs:
        raise SystemExit("no PDFs matched the requested --only patterns")

    if not args.dry_run and not args.skip_backup:
        backup = _backup_database()
        summary["backup"] = str(backup)
        print(f"[backup] {backup}")

    db = SessionLocal()
    actor = args.actor
    try:
        for pdf in pdfs:
            stem = pdf.stem
            md_name = f"{stem}.md"
            md_path = md_dir / md_name
            entry: Dict[str, Any] = {
                "stem": stem,
                "pdf": str(pdf.relative_to(source)),
                "original_name": md_name,
                "status": "pending",
            }
            entries[stem] = entry
            print(f"\n[{stem}] {pdf.name}")

            markdown = await _read_or_convert(
                pdf,
                md_path,
                allow_partial=args.allow_partial,
                convert_missing=args.convert_missing,
                entry=entry,
            )
            if markdown is None:
                print(f"  -> {entry['status']}: {entry.get('error', '')}")
                summary["failed" if entry["status"] in {"failed", "stale_markdown"} else "skipped"] += 1
                continue

            prepared, metadata = _prepare_markdown(
                markdown, pdf.name, _sha256_file(pdf)
            )
            entry["metadata"] = {
                key: metadata.get(key)
                for key in ("regulation_title", "regulation_year", "approval_date", "issued_by")
            }

            existing = (
                db.query(Document)
                .filter(Document.original_name == md_name)
                .order_by(Document.id.desc())
                .all()
            )

            if existing:
                keep, duplicates = existing[0], existing[1:]
                for duplicate in duplicates:
                    entry.setdefault("duplicates", []).append(duplicate.id)
                    if not args.dry_run:
                        _delete_remote_best_effort(duplicate)
                        db.delete(duplicate)
                        summary["duplicates_removed"] += 1
                entry["existing_id"] = keep.id
                existing_path = config.UPLOAD_DIR / keep.filename
                same_content = (
                    existing_path.exists()
                    and _read_markdown(existing_path) == prepared
                )
                if (
                    keep.status == "indexed"
                    and keep.remote_doc_id
                    and not args.force
                    and existing_path.exists()
                ):
                    entry["status"] = "skipped_indexed"
                    summary["skipped"] += 1
                    print(f"  -> already indexed (id={keep.id}) — skipped")
                    continue
                if same_content and not args.force and not rag_remote.is_enabled():
                    # Idempotent re-run before the engine is configured: never
                    # create a second copy of the same Markdown.
                    entry["status"] = "skipped_pending"
                    summary["skipped"] += 1
                    print(f"  -> already imported, engine still disabled (id={keep.id}) — skipped")
                    continue
                if same_content and not args.force and not args.dry_run:
                    # The file is already materialised; only retry indexing.
                    keep.uploaded_by = actor
                    _apply_metadata(keep, metadata)
                    entry["status"] = _index_document(
                        db, keep, prepared, metadata, actor=actor,
                        allow_index=not args.no_index,
                    )
                    summary["updated"] += 1
                    if entry["status"] == "pending":
                        summary["pending"] += 1
                    elif entry["status"].startswith("error"):
                        summary["failed"] += 1
                    db.commit()
                    print(f"  -> {entry['status']} (id={keep.id}, existing file)")
                    continue
                if not args.dry_run:
                    stored_name, _dest = _materialize(prepared)
                    keep.filename = stored_name
                    keep.file_type = "markdown"
                    keep.size_bytes = len(prepared.encode("utf-8"))
                    keep.uploaded_by = actor
                    _apply_metadata(keep, metadata)
                    entry["id"] = keep.id
                    entry["status"] = _index_document(
                        db, keep, prepared, metadata, actor=actor,
                        allow_index=not args.no_index,
                    )
                    summary["updated"] += 1
                    if entry["status"] == "pending":
                        summary["pending"] += 1
                    elif entry["status"].startswith("error"):
                        summary["failed"] += 1
                    db.commit()
                else:
                    entry["status"] = "would_update"
                    summary["updated"] += 1
                print(f"  -> {entry['status']} (id={keep.id})")
                continue

            if args.dry_run:
                entry["status"] = "would_import"
                summary["imported"] += 1
                print("  -> would import")
                continue

            stored_name, _dest = _materialize(prepared)
            doc = Document(
                filename=stored_name,
                original_name=md_name,
                file_type="markdown",
                uploaded_by=actor,
                status="pending",
                size_bytes=len(prepared.encode("utf-8")),
            )
            _apply_metadata(doc, metadata)
            db.add(doc)
            db.commit()
            db.refresh(doc)
            entry["id"] = doc.id
            entry["status"] = _index_document(
                db, doc, prepared, metadata, actor=actor,
                allow_index=not args.no_index,
            )
            summary["imported"] += 1
            db.commit()
            if entry["status"] == "pending":
                summary["pending"] += 1
            elif entry["status"].startswith("error"):
                summary["failed"] += 1
            print(f"  -> {entry['status']} (id={doc.id})")
    finally:
        db.close()

    summary["finished_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    summary["documents"] = list(entries.values())
    if not args.dry_run:
        db = SessionLocal()
        try:
            summary["documents_in_db"] = db.query(Document).count()
            summary["indexed_in_db"] = (
                db.query(Document).filter(Document.status == "indexed").count()
            )
        finally:
            db.close()
    return summary


# ---------------------------------------------------------------------------
# Re-index only (used after RAG_REMOTE_URL becomes available)
# ---------------------------------------------------------------------------

def _reindex_existing(args: argparse.Namespace) -> Dict[str, Any]:
    if not rag_remote.is_enabled():
        raise SystemExit(
            "RAG_REMOTE_URL is empty. Set it in backend/.env (or the environment) "
            "before running --reindex-only."
        )

    db = SessionLocal()
    summary = {"reindexed": 0, "failed": 0, "skipped": 0, "documents": []}
    try:
        docs = db.query(Document).order_by(Document.id).all()
        for doc in docs:
            markdown = _read_markdown(config.UPLOAD_DIR / doc.filename)
            if markdown is None:
                summary["skipped"] += 1
                summary["documents"].append(
                    {"id": doc.id, "name": doc.original_name, "status": "missing_file"}
                )
                continue
            metadata = regmeta.metadata_from_object(doc)
            status = _index_document(
                db, doc, markdown, metadata, actor=args.actor
            )
            db.commit()
            item = {"id": doc.id, "name": doc.original_name, "status": status}
            summary["documents"].append(item)
            if status == "indexed":
                summary["reindexed"] += 1
            else:
                summary["failed"] += 1
            print(f"[{doc.id}] {doc.original_name}: {status}")
    finally:
        db.close()
    return summary


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def _parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Import the final_database folder into the web app and RAG index."
    )
    parser.add_argument("--source", default=str(DEFAULT_SOURCE))
    parser.add_argument("--md-dir", default=str(DEFAULT_MD_DIR))
    parser.add_argument("--report", default=str(DEFAULT_REPORT))
    parser.add_argument("--actor", default="admin")
    parser.add_argument("--only", action="append", default=None,
                        help="glob on the file name; repeatable")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--no-index", action="store_true")
    parser.add_argument("--convert-missing", action="store_true")
    parser.add_argument("--allow-partial", action="store_true")
    parser.add_argument("--skip-backup", action="store_true")
    parser.add_argument("--reindex-only", action="store_true")
    return parser.parse_args(argv)


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = _parse_args(argv)
    ensure_schema()

    if args.reindex_only:
        summary = _reindex_existing(args)
        payload = {"mode": "reindex_only", **summary}
    else:
        summary = asyncio.run(_import_all(args))
        payload = {"mode": "import", **summary}

    report = Path(args.report)
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    print("\n=== summary ===")
    for key in ("imported", "updated", "skipped", "pending", "failed", "duplicates_removed"):
        if key in payload:
            print(f"{key:20} {payload[key]}")
    print(f"report: {report}")

    if not args.reindex_only and not rag_remote.is_enabled():
        print(
            "\n[!] RAG_REMOTE_URL خالی است: اسناد در دیتابیس ثبت شدند اما در موتور "
            "RAG ایندکس نشده‌اند. بعد از تنظیم URL، این را اجرا کنید:\n"
            "    .\\.venv\\Scripts\\python.exe -m scripts.import_dataset_folder --reindex-only"
        )
    return 0 if payload.get("failed", 0) == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
