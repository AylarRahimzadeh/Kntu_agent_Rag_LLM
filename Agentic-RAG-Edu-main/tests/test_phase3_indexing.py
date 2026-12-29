"""Unit tests for the Phase-3 chunk mapping, BM25 filter and /chunks route."""

from __future__ import annotations

from types import SimpleNamespace

from fastapi.testclient import TestClient

from modules.retrieval import metadata_filter
from pipeline.rag_orchestrator import (
    _article_number_from_question,
    _promote_article,
)
from serving.app import create_app
from serving.phase3_indexer import Phase3Indexer


RECORD = {
    "chunk_id": "all-regulation-001:a43",
    "node_id": "all-regulation-001:a43",
    "doc_id": "all-regulation-001",
    "text": "دانشجو موظف است استاد راهنما را تعیین کند.",
    "title": "شیوه نامه اجرایی آموزش",
    "source_path": "aLL/x.pdf",
    "degree": ["all"],
    "degree_all": True,
    "doc_type": "regulation",
    "status": "current",
    "year": "1402",
    "topic": "آموزشی",
    "approving_body": "هیئت امنا",
    "approval_date": "1402/04/25",
    "article_no": 43,
    "note_no": None,
    "clause_no": None,
    "page": 17,
    "chunk_kind": "article",
    "image_url": "",
    "quality": "",
    "content_mode": "text",
    "audience": ["all"],
    "keywords": ["استاد راهنما"],
    "cross_refs": ["all-regulation-001:a39"],
    "token_estimate": 20,
}


def _indexer() -> Phase3Indexer:
    indexer = object.__new__(Phase3Indexer)
    indexer._normalize = lambda text: text
    return indexer


def test_to_chunk_keeps_structural_and_phase3_metadata():
    chunk = _indexer().to_chunk(RECORD, build_id="phase3-v1")
    assert chunk.chunk_id == "all-regulation-001:a43"
    assert chunk.metadata["article_no"] == 43
    assert chunk.metadata["page"] == 17
    assert chunk.metadata["degree_all"] is True
    assert chunk.metadata["degree_bachelor"] is False
    assert chunk.metadata["status"] == "current"
    assert chunk.metadata["image_url"] == ""
    assert chunk.metadata["covered_node_ids"] == ["all-regulation-001:a43"]
    assert "ماده ۴۳" in chunk.vector_text
    assert "۱۴۰۲" in chunk.vector_text


V2_RECORD = {
    **RECORD,
    "text": "دانشجو موظف است استاد راهنما را تعیین کند و فرم را امضا کند.",
    "text_original": "دانشجو موظف است استاد راهنما را تعيين کند و فرم را امضا کند.",
    "hierarchy_path": "شیوه نامه اجرایی آموزش > ماده ۴۳ > بند ۲",
    "part": 2,
    "total_parts": 2,
    "scope": "specific",
    "article_node_id": "all-regulation-001:a43",
    "semantic_unit_id": "all-regulation-001:a43:s1",
    "prev_id": "all-regulation-001:a42",
    "next_id": "all-regulation-001:a44",
    "clause_count": 2,
    "clauses": [{"clause_no": 1}, {"clause_no": 2}],
    "has_corrections": True,
    "correction_count": 1,
    "corrections": [{"kind": "word", "old": "تعيين", "new": "تعیین"}],
    "source_sha256": "a" * 64,
    "metadata_status": "complete",
}


def test_to_chunk_keeps_v2_metadata():
    chunk = _indexer().to_chunk(V2_RECORD, build_id="phase3-v2")
    assert chunk.chunk_id == "all-regulation-001:a43"
    assert chunk.text == V2_RECORD["text"]
    assert chunk.hierarchy_path == V2_RECORD["hierarchy_path"]
    assert chunk.metadata["part"] == 2
    assert chunk.metadata["total_parts"] == 2
    assert chunk.metadata["scope"] == "specific"
    assert chunk.metadata["article_node_id"] == "all-regulation-001:a43"
    assert chunk.metadata["semantic_unit_id"] == "all-regulation-001:a43:s1"
    assert chunk.metadata["prev_id"] == "all-regulation-001:a42"
    assert chunk.metadata["next_id"] == "all-regulation-001:a44"
    assert chunk.metadata["clause_count"] == 2
    assert chunk.metadata["has_corrections"] is True
    assert chunk.metadata["correction_count"] == 1
    assert chunk.metadata["source_sha256"] == "a" * 64
    assert chunk.metadata["metadata_status"] == "complete"
    # Bulky audit-only fields must never reach Chroma metadata.
    assert "text_original" not in chunk.metadata
    assert "corrections" not in chunk.metadata
    assert "clauses" not in chunk.metadata


def test_hierarchy_path_in_vector_text_is_opt_in_and_concise():
    indexer = object.__new__(Phase3Indexer)
    indexer._normalize = lambda text: text
    # Legacy behaviour: no path in vector_text unless explicitly enabled.
    assert "مسیر:" not in indexer.build_vector_text(V2_RECORD)
    indexer._include_hierarchy_path = True
    indexer._hierarchy_path_style = "full"
    full = indexer.build_vector_text(
        {**V2_RECORD, "hierarchy_path": "سند > ماده ۸ > جدول: ستون اول / ستون دوم / ستون سوم / ستون چهارم / ستون پنجم"}
    )
    assert "مسیر:" in full
    assert "ستون پنجم" in full
    indexer._hierarchy_path_style = "concise"
    concise = indexer.build_vector_text(
        {**V2_RECORD, "hierarchy_path": "سند > ماده ۸ > جدول: ستون اول / ستون دوم / ستون سوم / ستون چهارم / ستون پنجم"}
    )
    assert "مسیر: سند > ماده ۸" in concise
    assert "ستون پنجم" not in concise


def test_metadata_filter_supports_degree_expression():
    where = {
        "$and": [
            {"status": "current"},
            {"$or": [
                {"degree_primary": {"$in": ["master"]}},
                {"degree_all": True},
                {"degree_master": True},
            ]},
        ]
    }
    assert metadata_filter.matches(
        {"status": "current", "degree_primary": "master", "degree_all": False},
        where,
    )
    assert metadata_filter.matches(
        {"status": "current", "degree_primary": "all", "degree_all": True},
        where,
    )
    assert not metadata_filter.matches(
        {"status": "current", "degree_primary": "bachelor", "degree_all": False},
        where,
    )


class _StubManager:
    def index_chunks(self, chunks, **kwargs):
        return {"count": len(chunks), **kwargs}

    def chunks_status(self, build_id=None):
        return {"build_id": build_id, "chroma_count": 1861, "bm25_count": 1861}

    def search(self, question, top_k=None, agent_mode="rag", filters=None):
        return {"sources": [], "filters_applied": filters}


def test_exact_article_intent_promotes_the_matching_chunk():
    assert _article_number_from_question("ماده ۴۳ شیوه‌نامه ۱۴۰۲") == 43
    assert _article_number_from_question("ماده 43") == 43
    assert _article_number_from_question("شرایط تحصیل") is None

    indexer = _indexer()
    other = dict(RECORD, chunk_id="other", article_no=7)
    target = indexer.to_chunk(RECORD, build_id="b")
    other_chunk = indexer.to_chunk(other, build_id="b")
    promoted = _promote_article([other_chunk, target], 43)
    assert promoted[0].chunk_id == "all-regulation-001:a43"


def test_chunks_route_accepts_a_batch():
    app = create_app(manager=_StubManager())
    client = TestClient(app)
    response = client.post(
        "/chunks",
        json={
            "chunks": [{"chunk_id": "a"}],
            "build_id": "phase3-v1",
            "replace_all": True,
            "finalize": False,
        },
    )
    assert response.status_code == 200
    assert response.json()["count"] == 1
    assert response.json()["replace_all"] is True
    assert response.json()["finalize"] is False

    status = client.get("/chunks/status?build_id=phase3-v1")
    assert status.status_code == 200
    assert status.json()["chroma_count"] == 1861
