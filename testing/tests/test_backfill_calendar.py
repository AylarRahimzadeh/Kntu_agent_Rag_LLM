"""Tests for testing/backfill_calendar.py (all writes stay in tmp_path)."""
from __future__ import annotations

import csv
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "testing" / "backfill_calendar.py"
SPEC = importlib.util.spec_from_file_location("backfill_calendar", SCRIPT)
backfill_calendar = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(backfill_calendar)


def _write_manifest(path: Path, fields, rows) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields, lineterminator="\r\n")
        writer.writeheader()
        writer.writerows(rows)


def _write_jsonl(path: Path, records) -> None:
    path.write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records),
        encoding="utf-8",
    )


def _fixture(tmp_path: Path):
    manifest = tmp_path / "manifest.csv"
    knowledge = tmp_path / "knowledge"
    knowledge.mkdir()
    fields = ["doc_id", "source_path", "status", "approval_date"]
    _write_manifest(
        manifest,
        fields,
        [
            {"doc_id": "doc-1", "source_path": "a.pdf", "status": "current", "approval_date": "1402/07/01"},
            {"doc_id": "doc-2", "source_path": "b.pdf", "status": "current", "approval_date": "1403/01/01"},
        ],
    )
    _write_jsonl(
        knowledge / "chunks.jsonl",
        [
            {"chunk_id": "c1", "doc_id": "doc-1", "text": "x"},
            {"chunk_id": "c2", "doc_id": "doc-2", "text": "y", "calendar": "jalali"},
        ],
    )
    _write_jsonl(
        knowledge / "articles.jsonl",
        [{"doc_id": "doc-1", "title": "x"}],
    )
    _write_jsonl(
        knowledge / "gold_questions.jsonl",
        [{"id": "q1", "question": "?", "expected_doc_id": "doc-1"}],
    )
    return manifest, knowledge, tmp_path / "backups", tmp_path / "audit.jsonl"


def test_dry_run_does_not_write(tmp_path):
    manifest, knowledge, backups, audit = _fixture(tmp_path)
    before_manifest = manifest.read_bytes()
    before_chunks = (knowledge / "chunks.jsonl").read_bytes()

    result = backfill_calendar.backfill(
        manifest, knowledge, backups, audit, write=False, set_reindex=False
    )

    assert result["changed"] is True
    assert result["dry_run"] is True
    assert manifest.read_bytes() == before_manifest
    assert (knowledge / "chunks.jsonl").read_bytes() == before_chunks
    assert not backups.exists()


def test_write_adds_calendar_and_is_idempotent(tmp_path):
    manifest, knowledge, backups, audit = _fixture(tmp_path)
    result = backfill_calendar.backfill(
        manifest, knowledge, backups, audit, write=True, set_reindex=False
    )

    assert result["changed"] is True
    assert result["manifest"]["added_column"] is True
    assert Path(result["backup_dir"]).exists()

    with manifest.open(encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        assert "calendar" in (reader.fieldnames or [])
        rows = list(reader)
    assert [row["calendar"] for row in rows] == ["jalali", "jalali"]

    chunks = [
        json.loads(line)
        for line in (knowledge / "chunks.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    assert chunks[0]["calendar"] == "jalali"
    assert chunks[1]["calendar"] == "jalali"

    articles = [
        json.loads(line)
        for line in (knowledge / "articles.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    assert articles[0]["calendar"] == "jalali"

    gold = [
        json.loads(line)
        for line in (knowledge / "gold_questions.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    assert "calendar" not in gold[0]

    second = backfill_calendar.backfill(
        manifest, knowledge, backups, audit, write=True, set_reindex=False
    )
    assert second["changed"] is False
    assert len(list(backups.glob("calendar_*"))) == 1


def test_rejects_non_jalali_calendar(tmp_path):
    manifest, knowledge, backups, audit = _fixture(tmp_path)
    _write_jsonl(
        knowledge / "chunks.jsonl",
        [{"chunk_id": "c1", "doc_id": "doc-1", "text": "x", "calendar": "gregorian"}],
    )
    with pytest.raises(ValueError):
        backfill_calendar.backfill(
            manifest, knowledge, backups, audit, write=False, set_reindex=False
        )


def test_write_requires_yes(tmp_path):
    manifest, knowledge, backups, audit = _fixture(tmp_path)
    code = backfill_calendar.main(
        [
            "--manifest", str(manifest),
            "--knowledge-dir", str(knowledge),
            "--backup-root", str(backups),
            "--audit-log", str(audit),
            "--write",
            "--no-reindex-flag",
        ]
    )
    assert code == 2
    assert not backups.exists()
