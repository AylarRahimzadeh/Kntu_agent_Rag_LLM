"""Regression tests for dataset-audit/build_manifest.py metadata-loss guard."""
from __future__ import annotations

import csv
import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "dataset-audit" / "build_manifest.py"
SPEC = importlib.util.spec_from_file_location("build_manifest_guard", SCRIPT)
build_manifest = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(build_manifest)


def _write_manifest(path: Path, fields, rows) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def test_guard_refuses_approved_metadata(tmp_path):
    path = tmp_path / "manifest.csv"
    fields = [
        "doc_id", "source_path", "status", "approving_body",
        "approval_date", "amendment_date", "parent_doc_id",
    ]
    _write_manifest(path, fields, [{
        "doc_id": "doc-1",
        "source_path": "a.pdf",
        "status": "archived",
        "approving_body": "شورای دانشگاه",
        "approval_date": "1402/07/01",
        "amendment_date": "1393/09/04",
        "parent_doc_id": "-",
    }])

    with pytest.raises(SystemExit) as excinfo:
        build_manifest.guard_metadata_loss(path)

    message = str(excinfo.value)
    assert "REFUSING" in message
    assert "amendment_date" in message
    assert "non-current rows: 1" in message


def test_guard_allows_clean_manifest(tmp_path):
    path = tmp_path / "manifest.csv"
    fields = ["doc_id", "source_path", "status", "approving_body"]
    _write_manifest(path, fields, [{
        "doc_id": "doc-1",
        "source_path": "a.pdf",
        "status": "current",
        "approving_body": "-",
    }])

    build_manifest.guard_metadata_loss(path)


def test_guard_allows_explicit_override(tmp_path):
    path = tmp_path / "manifest.csv"
    fields = ["doc_id", "source_path", "status", "approval_date"]
    _write_manifest(path, fields, [{
        "doc_id": "doc-1",
        "source_path": "a.pdf",
        "status": "current",
        "approval_date": "1402/07/01",
    }])

    build_manifest.guard_metadata_loss(path, allow=True)


def test_guard_ignores_missing_manifest(tmp_path):
    build_manifest.guard_metadata_loss(tmp_path / "missing.csv")
