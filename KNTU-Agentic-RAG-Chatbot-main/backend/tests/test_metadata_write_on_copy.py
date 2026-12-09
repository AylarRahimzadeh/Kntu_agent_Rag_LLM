# -*- coding: utf-8 -*-
"""Validator --write tests on temporary copies (Jalali; no real writes)."""
from __future__ import annotations

import csv
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from testing import metadata_validate  # noqa: E402

MANIFEST = [
    {"doc_id": "doc-1"},
    {"doc_id": "doc-2"},
    {"doc_id": "doc-3"},
]

FILLED = [
    {
        "doc_id": "doc-1",
        "status": "CURRENT",
        "approval_date": "1403-1-1",
        "amendment_date": "-",
        "effective_date": "1403/01/01",
        "valid_until": "1403/12/29",
        "parent_doc_id": "-",
        "amends": "-",
        "supersedes": "-",
        "superseded_by": "-",
    },
    {
        "doc_id": "doc-2",
        "status": "superseded",
        "approval_date": "1402/01/01",
        "amendment_date": "1402/01/01",
        "effective_date": "1402/01/01",
        "valid_until": "1402/12/29",
        "parent_doc_id": "-",
        "amends": "-",
        "supersedes": "doc-1",
        "superseded_by": "doc-3",
    },
    {
        "doc_id": "doc-3",
        "status": "current",
        "approval_date": "1404/01/01",
        "amendment_date": "-",
        "effective_date": "1404/01/01",
        "valid_until": "-",
        "parent_doc_id": "-",
        "amends": "doc-1",
        "supersedes": "-",
        "superseded_by": "-",
    },
]


def _write_csv(path: Path, rows) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def _read_rows(path: Path):
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def _prepare(tmp_path: Path):
    manifest = tmp_path / "manifest.csv"
    source = tmp_path / "filled.csv"
    _write_csv(manifest, MANIFEST)
    _write_csv(source, FILLED)
    return manifest, source


def test_write_on_copy_creates_backup_and_keeps_jalali(tmp_path):
    manifest, source = _prepare(tmp_path)
    original = source.read_bytes()

    rc = metadata_validate.main(
        [
            "--input", str(source),
            "--manifest", str(manifest),
            "--write",
            "--yes",
        ]
    )
    assert rc == 0

    backups = sorted(tmp_path.glob("filled.csv.bak.*"))
    assert len(backups) == 1
    assert backups[0].read_bytes() == original

    rows = {row["doc_id"]: row for row in _read_rows(source)}
    assert rows["doc-1"]["approval_date"] == "1403/01/01"
    assert rows["doc-1"]["effective_date"] == "1403/01/01"
    assert rows["doc-1"]["valid_until"] == "1403/12/29"
    assert rows["doc-1"]["status"] == "current"

    # Rows without changes must stay semantically identical.
    assert rows["doc-2"] == dict(FILLED[1])
    assert rows["doc-3"] == dict(FILLED[2])
    assert not list(tmp_path.glob("filled.csv.tmp"))


def test_write_on_copy_is_idempotent(tmp_path):
    manifest, source = _prepare(tmp_path)
    args = [
        "--input", str(source),
        "--manifest", str(manifest),
        "--write",
        "--yes",
    ]
    assert metadata_validate.main(args) == 0
    first_write = source.read_bytes()

    assert metadata_validate.main(args) == 0
    assert source.read_bytes() == first_write
    assert len(list(tmp_path.glob("filled.csv.bak.*"))) == 2


def test_write_on_copy_can_roll_back_from_backup(tmp_path):
    manifest, source = _prepare(tmp_path)
    original = source.read_bytes()

    assert metadata_validate.main(
        [
            "--input", str(source),
            "--manifest", str(manifest),
            "--write",
            "--yes",
        ]
    ) == 0
    backup = sorted(tmp_path.glob("filled.csv.bak.*"))[0]

    shutil.copy2(backup, source)
    assert source.read_bytes() == original
