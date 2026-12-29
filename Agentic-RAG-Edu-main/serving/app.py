"""FastAPI app exposing the RAG engine — the remote contract the web app calls.

Endpoints (must match ``backend/services/rag_remote.py`` in the web app):
    GET  /health
    POST /search          {question, top_k?, agent_mode}  → {sources, agent_steps}
    GET  /settings        → current effective settings
    PUT  /settings        {settings...}                    → {settings, requires_reindex, collection}
    POST /settings/reset                                   → {settings, ...}
    GET  /models          → {embedding:{...}, reranker:{...}}
    POST /index                                            → {indexed_chunks, ...}
    POST /chunks          {chunks, build_id, replace_all, finalize}
                                                           → {indexed_chunks, bm25_count, ...}
    GET  /chunks/status   ?build_id=                       → {phase3_count, bm25_count, ...}
    POST /documents       {name, content}                  → {doc_id, name, indexed_chunks}
    DELETE /documents/{id}                                 → {doc_id, removed_chunks, indexed_chunks}

Config via environment (set in the Kaggle cell):
    RAG_DOCS_DIR        path to the .md corpus (e.g. a Kaggle dataset dir)
    RAG_WORK_DIR        writable scratch dir   (default /kaggle/working/serving)
    RAG_DEVICE          cuda | cpu             (default cuda)
    RAG_BATCH_SIZE      embedding batch        (default 32)
    RAG_SERVICE_API_KEY bearer token — REQUIRED in practice because the ngrok
                        URL is public. When set, every request must send
                        ``Authorization: Bearer <key>``. The web app sends it via
                        its own RAG_REMOTE_API_KEY.

Build the app with :func:`create_app` (it loads models + indexes, so it blocks
while the engine warms up — that is intentional and visible in the Kaggle cell).
"""

from __future__ import annotations

import logging
import os
from typing import Any, Dict, List, Optional

from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel

from serving.engine_manager import EngineManager
from serving.registry import models_payload

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s — %(name)s — %(levelname)s — %(message)s",
)
logger = logging.getLogger("rag_service")


# Locked best-known retrieval architecture (Phase-1 result): Adaptive +
# Hybrid 0.5/0.5 + ParsBERT (bert-fa-base) + SaforA reranker. The web app
# overrides these on every settings save, so this is just a sensible standalone
# default (and avoids downloading unused BGE models on CPU-only servers).
DEFAULT_SETTINGS: Dict[str, Any] = {
    "chunking_strategy": "adaptive",
    "chunking_mode": "auto",
    "max_chunk_tokens": 512,
    "min_chunk_tokens": 384,
    "overlap_tokens": 64,
    "retrieval_top_k": 8,
    "rerank_enabled": True,
    "rerank_top_k": 4,
    "dense_weight": 0.5,
    "sparse_weight": 0.5,
    "reranker_model": "safora/reranker-xlm-roberta-large",
    "embedding_model": "HooshvareLab/bert-fa-base-uncased",
    "agent_mode_default": "rag",
    "temperature": 0.2,
}


class SearchRequest(BaseModel):
    question: str
    top_k: Optional[int] = None
    agent_mode: str = "rag"
    # Phase 3: optional Chroma-style metadata filter, constructed by the
    # laptop backend from the student's explicit degree fact.
    filters: Optional[Dict[str, Any]] = None
    # D1: None → engine's admin setting; False → skip the engine-side
    # cross-encoder because the client will batch one /rerank over both arms.
    rerank: Optional[bool] = None


class DocumentIn(BaseModel):
    name: str
    content: str


class ChunksIn(BaseModel):
    """Batch of frozen Phase-2 chunks for the Phase-3 indexer.

    Records are intentionally typed as dicts: the JSONL schema already has a
    single source of truth in ``dataset-audit/knowledge/chunks.jsonl`` and
    duplicating 30+ fields in Pydantic would drift immediately.
    """

    chunks: List[Dict[str, Any]]
    build_id: str = "phase3-v1"
    replace_all: bool = False
    finalize: bool = True


class RerankRequest(BaseModel):
    queries: List[str]
    passages: List[str]


def create_app(
    *,
    docs_dir: Optional[str] = None,
    work_dir: Optional[str] = None,
    device: Optional[str] = None,
    batch_size: Optional[int] = None,
    default_settings: Optional[Dict[str, Any]] = None,
    manager: Optional[EngineManager] = None,
) -> FastAPI:
    """Build the engine, then assemble the FastAPI app around it.

    ``manager`` may be injected (e.g. a stub in tests) to assemble the routes
    without loading models; when ``None`` a real :class:`EngineManager` is built
    from the arguments / environment.
    """
    api_key = os.environ.get("RAG_SERVICE_API_KEY", "")

    if manager is None:
        docs_dir = docs_dir or os.environ.get("RAG_DOCS_DIR") or None
        # Default the vector store to /tmp (always-writable tmpfs) rather than
        # /kaggle/working: Kaggle restores a saved /kaggle/working from a prior
        # session on a READ-ONLY layer, which makes ChromaDB's SQLite raise
        # "attempt to write a readonly database" (chmod can't fix a read-only
        # mount). /tmp is fresh + writable every session — ideal for the
        # re-upload-each-run demo flow.
        work_dir = work_dir or os.environ.get("RAG_WORK_DIR", "/tmp/kntu_rag_serving")
        device = device or os.environ.get("RAG_DEVICE", "cuda")
        batch_size = batch_size or int(os.environ.get("RAG_BATCH_SIZE", "32"))
        settings = dict(default_settings or DEFAULT_SETTINGS)
        # RAG_INDEX_SEED=0 → start with an EMPTY collection (admin uploads the
        # corpus live from the web app). Default on (auto-index the seed corpus).
        seed_index = os.environ.get("RAG_INDEX_SEED", "1").strip().lower() not in (
            "0", "false", "no", "off",
        )
        logger.info("Warming up engine — device=%s docs_dir=%s seed_index=%s",
                    device, docs_dir, seed_index)
        manager = EngineManager(
            docs_dir=docs_dir, work_dir=work_dir, device=device,
            batch_size=batch_size, default_settings=settings, seed_index=seed_index,
            phase3_chunks_path=os.environ.get("RAG_PHASE3_CHUNKS") or None,
        )
        logger.info("Engine ready: %s", manager.health())

    app = FastAPI(title="KNTU RAG Engine", version="1.0.0")

    def require_key(authorization: Optional[str] = Header(default=None)) -> None:
        """Bearer-token gate. No-op when RAG_SERVICE_API_KEY is unset."""
        if not api_key:
            return
        expected = f"Bearer {api_key}"
        if authorization != expected:
            raise HTTPException(status_code=401, detail="invalid or missing API key")

    @app.get("/health")
    def health() -> Dict[str, Any]:
        # Health is intentionally unauthenticated so the laptop can ping/probe.
        return manager.health()

    @app.post("/search")
    def search(body: SearchRequest, _: None = Depends(require_key)) -> Dict[str, Any]:
        try:
            return manager.search(
                body.question,
                top_k=body.top_k,
                agent_mode=body.agent_mode,
                filters=body.filters,
                rerank=body.rerank,
            )
        except Exception as exc:  # noqa: BLE001 — surface as 500 with detail
            logger.exception("search failed")
            raise HTTPException(status_code=500, detail=f"search failed: {exc}")

    @app.post("/rerank")
    def rerank(body: RerankRequest, _: None = Depends(require_key)) -> Dict[str, Any]:
        """Batched cross-encoder scoring for the agentic dual retrieval.

        Scores every (query, passage) pair with the active reranker in one
        round-trip. 409 when reranking is disabled (client falls back to rank
        fusion) — surfaced loudly in the Kaggle log either way.
        """
        try:
            return manager.rerank(body.queries, body.passages)
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc))
        except Exception as exc:  # noqa: BLE001 — surface as 500 with detail
            logger.exception("rerank failed")
            raise HTTPException(status_code=500, detail=f"rerank failed: {exc}")

    @app.get("/settings")
    def get_settings(_: None = Depends(require_key)) -> Dict[str, Any]:
        return manager.get_settings()

    @app.put("/settings")
    def put_settings(body: Dict[str, Any], _: None = Depends(require_key)) -> Dict[str, Any]:
        try:
            return manager.update_settings(body or {})
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        except Exception as exc:  # noqa: BLE001 — bad switch kept the old engine
            raise HTTPException(status_code=503, detail=f"settings apply failed: {exc}")

    @app.post("/settings/reset")
    def reset_settings(_: None = Depends(require_key)) -> Dict[str, Any]:
        return manager.reset_settings(DEFAULT_SETTINGS)

    @app.get("/models")
    def models(_: None = Depends(require_key)) -> Dict[str, Any]:
        return models_payload()

    @app.post("/index")
    def index(_: None = Depends(require_key)) -> Dict[str, Any]:
        try:
            return manager.reindex()
        except RuntimeError as exc:
            raise HTTPException(status_code=409, detail=str(exc))
        except Exception as exc:  # noqa: BLE001
            logger.exception("reindex failed")
            raise HTTPException(status_code=500, detail=f"reindex failed: {exc}")

    @app.post("/chunks")
    def index_chunks(body: ChunksIn, _: None = Depends(require_key)) -> Dict[str, Any]:
        """Upsert frozen Phase-2 chunks (idempotent by ``chunk_id``).

        The laptop may send the 1,861 records in batches: first call with
        ``replace_all=true``, middle calls with ``finalize=false``, last call
        with ``finalize=true`` to rebuild BM25 from the stored rows.
        """
        try:
            return manager.index_chunks(
                body.chunks,
                build_id=body.build_id,
                replace_all=body.replace_all,
                finalize=body.finalize,
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc))
        except Exception as exc:  # noqa: BLE001
            logger.exception("chunk indexing failed")
            raise HTTPException(status_code=500, detail=f"chunk indexing failed: {exc}")

    @app.get("/chunks/status")
    def chunks_status(
        build_id: Optional[str] = None,
        _: None = Depends(require_key),
    ) -> Dict[str, Any]:
        return manager.chunks_status(build_id=build_id)

    @app.post("/documents")
    def add_document(body: DocumentIn, _: None = Depends(require_key)) -> Dict[str, Any]:
        try:
            return manager.add_document(body.name, body.content)
        except RuntimeError as exc:
            raise HTTPException(status_code=409, detail=str(exc))
        except Exception as exc:  # noqa: BLE001
            logger.exception("index document failed")
            raise HTTPException(status_code=500, detail=f"index document failed: {exc}")

    @app.delete("/documents/{doc_id}")
    def delete_document(doc_id: str, _: None = Depends(require_key)) -> Dict[str, Any]:
        try:
            return manager.delete_document(doc_id)
        except RuntimeError as exc:
            raise HTTPException(status_code=409, detail=str(exc))
        except Exception as exc:  # noqa: BLE001
            logger.exception("delete document failed")
            raise HTTPException(status_code=500, detail=f"delete document failed: {exc}")

    return app


# Convenience for `uvicorn serving.app:app` style runs (env-configured).
# On Kaggle prefer the runbook, which runs uvicorn in a thread + opens ngrok.
app: Optional[FastAPI] = None
if os.environ.get("RAG_AUTOBUILD") == "1":
    app = create_app()
