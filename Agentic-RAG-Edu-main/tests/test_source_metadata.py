# -*- coding: utf-8 -*-
"""PE-T22: the engine must pass status/validity metadata to source cards."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from serving.engine_manager import EngineManager


def _manager() -> EngineManager:
    manager = EngineManager.__new__(EngineManager)
    manager._doc_names = {}
    manager._reranker = None
    manager._reranker_score_type = "prob"
    return manager


def test_to_source_passes_validity_metadata():
    chunk = SimpleNamespace(
        text="متن منبع",
        hierarchy_path="فصل ۱ > ماده ۹",
        doc_id="doc-1",
        chunk_id="chunk-1",
        metadata={
            "regulation_title": "آیین‌نامه آموزشی",
            "regulation_year": 1402,
            "approval_date": "1402/04/25",
            "amendment_date": "1403/02/01",
            "issued_by": "شورای آموزشی",
            "status": "superseded",
            "effective_date": "1398/07/01",
            "valid_until": "1400/12/29",
            "parent_doc_id": "doc-0",
            "superseded_by": "آیین‌نامه ۱۴۰۲",
            "calendar": "jalali",
            "degree": ["master"],
        },
    )
    source = _manager()._to_source(chunk, 0)
    assert source["status"] == "superseded"
    assert source["amendment_date"] == "1403/02/01"
    assert source["effective_date"] == "1398/07/01"
    assert source["valid_until"] == "1400/12/29"
    assert source["parent_doc_id"] == "doc-0"
    assert source["superseded_by"] == "آیین‌نامه ۱۴۰۲"
    assert source["calendar"] == "jalali"


def test_to_source_defaults_missing_validity_fields_to_none():
    chunk = SimpleNamespace(
        text="متن",
        hierarchy_path="",
        doc_id="doc-2",
        chunk_id="chunk-2",
        metadata={},
    )
    source = _manager()._to_source(chunk, 0)
    assert source["status"] is None
    assert source["amendment_date"] is None
    assert source["effective_date"] is None
    assert source["valid_until"] is None
    assert source["parent_doc_id"] is None
    assert source["superseded_by"] is None


def test_phase3_indexer_keeps_validity_metadata():
    pytest.importorskip("chromadb")
    from serving.phase3_indexer import Phase3Indexer

    indexer = Phase3Indexer.__new__(Phase3Indexer)
    indexer._normalize = lambda text: text
    chunk = indexer.to_chunk(
        {
            "chunk_id": "c1",
            "doc_id": "d1",
            "text": "متن",
            "hierarchy_path": "بخش ۱",
            "status": "superseded",
            "approval_date": "1402/04/25",
            "amendment_date": "1403/02/01",
            "effective_date": "1398/07/01",
            "valid_until": "1400/12/29",
            "parent_doc_id": "doc-0",
            "superseded_by": "آیین‌نامه ۱۴۰۲",
            "calendar": "jalali",
        },
        build_id="test",
    )
    assert chunk.metadata["status"] == "superseded"
    assert chunk.metadata["approval_date"] == "1402/04/25"
    assert chunk.metadata["amendment_date"] == "1403/02/01"
    assert chunk.metadata["effective_date"] == "1398/07/01"
    assert chunk.metadata["valid_until"] == "1400/12/29"
    assert chunk.metadata["parent_doc_id"] == "doc-0"
    assert chunk.metadata["superseded_by"] == "آیین‌نامه ۱۴۰۲"
    assert chunk.metadata["calendar"] == "jalali"
