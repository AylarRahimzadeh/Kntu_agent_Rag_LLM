"""Tests for testing/a5_smoke.py (no network)."""
from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "testing" / "a5_smoke.py"
SPEC = importlib.util.spec_from_file_location("a5_smoke", SCRIPT)
a5 = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(a5)


def test_check_health_pass_and_fail():
    health = {
        "status": "ok",
        "phase3_chunks": 1861,
        "indexed_chunks": 1861,
        "bm25_chunks": 1861,
        "phase3_chunks_path": "/tmp/chunks.jsonl",
        "embedding_model": "BAAI/bge-m3",
    }
    assert a5.check_health(health, 1861)["ok"] is True
    assert a5.check_health({**health, "bm25_chunks": 0}, 1861)["ok"] is False
    assert a5.check_health({**health, "phase3_chunks_path": ""}, 1861)["ok"] is False


def test_check_chunks_status_pass_and_fail():
    status = {
        "phase3_count": 1861,
        "bm25_count": 1861,
        "chroma_count": 1861,
        "build_id": "phase3-v1",
    }
    assert a5.check_chunks_status(status, 1861, "phase3-v1")["ok"] is True
    assert a5.check_chunks_status(status, 1861, "old-build")["ok"] is False
    assert a5.check_chunks_status({**status, "phase3_count": 1800}, 1861, "phase3-v1")["ok"] is False


def test_check_search_fields():
    source = {
        "doc_id": "all-regulation-001",
        "approval_date": "1402/07/01",
        "status": "current",
        "calendar": "jalali",
    }
    result = a5.check_search(
        source,
        {"approval_date": "1402/07/01", "status": "current", "calendar": "jalali"},
    )
    assert result["ok"] is True
    assert result["missing_doc"] is False
    bad = a5.check_search(source, {"approval_date": "1402/04/25"})
    assert bad["ok"] is False


def test_check_search_missing_doc():
    result = a5.check_search(None, {"status": "current"})
    assert result["ok"] is False
    assert result["missing_doc"] is True


def test_check_forbidden_duplicate():
    assert a5.check_forbidden([])["ok"] is True
    found = a5.check_forbidden(
        [{"doc_id": "all-regulation-001"}, {"doc_id": a5.FORBIDDEN_DOC_ID}]
    )
    assert found["ok"] is False
    assert found["found"] == 1


def test_run_is_blocked_without_url():
    report = a5.run("", None)
    assert report["status"] == "BLOCKED"
    assert report["passed"] is False


def test_clear_reindex_requires_yes():
    code = a5.main(["--base-url", "", "--clear-reindex"])
    assert code == 2


def test_main_blocked_exit_code():
    code = a5.main(["--base-url", ""])
    assert code == 2
