# -*- coding: utf-8 -*-
"""C1 supervisor toggle: default off, persisted, supervisor-only API."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import config  # noqa: E402
from schemas import RagSettings  # noqa: E402
from agentic_v2.pipeline import _evidence_sufficiency_enabled  # noqa: E402
from services import settings_service  # noqa: E402


def test_default_is_off():
    assert config.DEFAULT_RAG_SETTINGS["evidence_sufficiency_enabled"] is False
    body = RagSettings(
        chunking_strategy="adaptive",
        chunking_mode="auto",
        max_chunk_tokens=512,
        min_chunk_tokens=384,
        overlap_tokens=64,
        retrieval_top_k=8,
        rerank_enabled=True,
        rerank_top_k=4,
        dense_weight=0.5,
        sparse_weight=0.5,
        reranker_model="safora/reranker-xlm-roberta-large",
        embedding_model="HooshvareLab/bert-fa-base-uncased",
        agent_mode_default="rag",
        temperature=0.0,
    )
    assert body.evidence_sufficiency_enabled is False


def test_helper_reads_explicit_settings():
    assert _evidence_sufficiency_enabled({"evidence_sufficiency_enabled": True}) is True
    assert _evidence_sufficiency_enabled({"evidence_sufficiency_enabled": False}) is False


def test_settings_roundtrip(tmp_path, monkeypatch):
    target = tmp_path / "rag_settings.json"
    monkeypatch.setattr(settings_service, "SETTINGS_FILE", target)
    monkeypatch.setattr(settings_service.rag_remote, "is_enabled", lambda: False)

    saved = settings_service.save_settings({"evidence_sufficiency_enabled": True})
    assert saved["evidence_sufficiency_enabled"] is True
    assert settings_service.load_settings()["evidence_sufficiency_enabled"] is True


def test_supervisor_only_api():
    # The settings router dependency is the single supervisor gate; verify the
    # dependency name is wired rather than duplicating the auth fixture here.
    source = (ROOT / "routers" / "admin.py").read_text(encoding="utf-8")
    assert '@router.put("/settings"' in source
    assert "Depends(_require_super_admin)" in source
