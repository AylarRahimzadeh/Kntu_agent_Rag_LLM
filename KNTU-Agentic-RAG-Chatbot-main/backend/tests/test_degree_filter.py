"""Phase-3 degree filter + fallback tests (no network, no engine)."""

from __future__ import annotations

import asyncio

from services import rag_service


def test_degree_mapping_only_uses_explicit_degree():
    assert rag_service._degree_from_facts(None) is None
    assert rag_service._degree_from_facts({}) is None
    assert rag_service._degree_from_facts({"مقطع": "کارشناسی ارشد"}) == "master"
    assert rag_service._degree_from_facts({"مقطع": "کارشناسی"}) == "bachelor"
    assert rag_service._degree_from_facts({"degree": "PhD"}) == "doctorate"
    # A major alone must never be interpreted as a degree.
    assert rag_service._degree_from_facts({"رشته": "مهندسی برق"}) is None


def test_degree_filter_shape():
    where = rag_service._degree_filter("master")
    assert where["$and"][0] == {"status": "current"}
    clauses = where["$and"][1]["$or"]
    assert {"degree_primary": {"$in": ["master"]}} in clauses
    assert {"degree_all": True} in clauses
    assert {"degree_master": True} in clauses


def test_search_real_falls_back_only_on_zero_results(monkeypatch):
    calls = []

    async def fake_search(question, top_k=None, agent_mode="rag", filters=None):
        calls.append(filters)
        if len(calls) == 1:
            return {"sources": [], "agent_steps": None, "boot_id": "b1"}
        return {
            "sources": [{
                "doc_name": "x",
                "excerpt": "y",
                "node_path": "",
                "score": 0.5,
                "retriever": "rerank",
            }],
            "agent_steps": None,
            "boot_id": "b1",
        }

    monkeypatch.setattr(rag_service.rag_remote, "search", fake_search)
    monkeypatch.setattr(rag_service.settings_service, "note_engine_boot", lambda _: False)

    sources, steps, meta = asyncio.run(
        rag_service._search_real(
            "q", "rag", top_k=4, student_facts={"مقطع": "کارشناسی ارشد"}
        )
    )
    assert len(calls) == 2
    assert calls[0]["$and"][0] == {"status": "current"}
    assert calls[1] == {"status": "current"}
    assert sources and sources[0]["filter_fallback"] is True
    assert meta["filter_fallback"] is True
    assert meta["degree"] == "master"


def test_search_real_no_fallback_for_short_nonzero_result(monkeypatch):
    calls = []

    async def fake_search(question, top_k=None, agent_mode="rag", filters=None):
        calls.append(filters)
        return {
            "sources": [{
                "doc_name": "x",
                "excerpt": "y",
                "node_path": "",
                "score": 0.9,
                "retriever": "rerank",
            }],
            "agent_steps": None,
            "boot_id": "b1",
        }

    monkeypatch.setattr(rag_service.rag_remote, "search", fake_search)
    monkeypatch.setattr(rag_service.settings_service, "note_engine_boot", lambda _: False)

    sources, _steps, meta = asyncio.run(
        rag_service._search_real(
            "q", "rag", top_k=8, student_facts={"مقطع": "کارشناسی ارشد"}
        )
    )
    assert len(calls) == 1
    assert sources[0]["filter_fallback"] is False
    assert meta["filter_fallback"] is False


def test_coerce_sources_keeps_phase3_image_and_page():
    sources = rag_service._coerce_sources([{
        "doc_name": "x",
        "excerpt": "y",
        "node_path": "p",
        "score": 1,
        "retriever": "hybrid",
        "image_url": "assets/aLL/payment-guide/page-1.png",
        "page": 17,
        "article_no": 43,
        "chunk_kind": "article",
        "degree": ["all"],
    }])
    assert sources[0]["image_url"] == "/static/assets/aLL/payment-guide/page-1.png"
    assert sources[0]["page"] == 17
    assert sources[0]["article_no"] == 43


def _filters_require_current(filters) -> bool:
    if not filters:
        return False
    if filters.get("status") == "current":
        return True
    return any(
        clause.get("status") == "current"
        for clause in filters.get("$and", [])
        if isinstance(clause, dict)
    )


def test_search_without_degree_always_sends_status_filter(monkeypatch):
    calls = []

    async def fake_search(question, top_k=None, agent_mode="rag", filters=None):
        calls.append(filters)
        return {
            "sources": [{
                "doc_name": "x",
                "excerpt": "y",
                "node_path": "",
                "score": 0.9,
                "retriever": "rerank",
                "status": "current",
            }],
            "agent_steps": None,
            "boot_id": "b1",
        }

    monkeypatch.setattr(rag_service.rag_remote, "search", fake_search)
    monkeypatch.setattr(rag_service.settings_service, "note_engine_boot", lambda _: False)

    _sources, _steps, meta = asyncio.run(rag_service._search_real("q", "rag"))

    assert calls == [{"status": "current"}]
    assert _filters_require_current(calls[0])
    assert meta["degree"] is None
    assert meta["filters_applied"] == {"status": "current"}
    assert meta["filter_fallback"] is False


def test_search_with_degree_sends_status_and_degree(monkeypatch):
    calls = []

    async def fake_search(question, top_k=None, agent_mode="rag", filters=None):
        calls.append(filters)
        return {
            "sources": [{
                "doc_name": "x",
                "excerpt": "y",
                "node_path": "",
                "score": 0.9,
                "retriever": "rerank",
                "status": "current",
            }],
            "agent_steps": None,
            "boot_id": "b1",
        }

    monkeypatch.setattr(rag_service.rag_remote, "search", fake_search)
    monkeypatch.setattr(rag_service.settings_service, "note_engine_boot", lambda _: False)

    _sources, _steps, meta = asyncio.run(
        rag_service._search_real("q", "rag", student_facts={"مقطع": "ارشد"})
    )

    assert calls == [rag_service._degree_filter("master")]
    assert _filters_require_current(calls[0])
    assert meta["degree"] == "master"
    assert meta["filter_fallback"] is False


def test_search_without_degree_zero_results_does_not_fallback(monkeypatch):
    calls = []

    async def fake_search(question, top_k=None, agent_mode="rag", filters=None):
        calls.append(filters)
        return {"sources": [], "agent_steps": None, "boot_id": "b1"}

    monkeypatch.setattr(rag_service.rag_remote, "search", fake_search)
    monkeypatch.setattr(rag_service.settings_service, "note_engine_boot", lambda _: False)

    sources, _steps, meta = asyncio.run(rag_service._search_real("q", "rag"))

    assert calls == [{"status": "current"}]
    assert sources == []
    assert meta["filter_fallback"] is False
    assert meta["filters_applied"] == {"status": "current"}


def test_search_requests_only_current_sources(monkeypatch):
    """A superseded chunk must never be requested: every search sends status=current."""
    seen = []

    async def fake_search(question, top_k=None, agent_mode="rag", filters=None):
        seen.append(filters)
        assert _filters_require_current(filters)
        return {
            "sources": [{
                "doc_name": "x",
                "excerpt": "y",
                "node_path": "",
                "score": 0.9,
                "retriever": "rerank",
                "status": "current",
            }],
            "agent_steps": None,
            "boot_id": "b1",
        }

    monkeypatch.setattr(rag_service.rag_remote, "search", fake_search)
    monkeypatch.setattr(rag_service.settings_service, "note_engine_boot", lambda _: False)

    for facts in (None, {"مقطع": "کارشناسی"}):
        asyncio.run(rag_service._search_real("q", "rag", student_facts=facts))
    assert len(seen) == 2
    assert all(_filters_require_current(filters) for filters in seen)
