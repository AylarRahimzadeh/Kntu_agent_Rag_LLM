"""
Remote RAG client — the single seam between this laptop-side backend and the
GPU host that runs the real thesis pipeline (Option A: remote retrieval service).

Both `rag_service` (chat/search) and `settings_service` (engine config) talk to
the remote through this module, so URL building, auth headers, timeouts, and
error normalisation live in exactly one place (DRY / SOLID).

The remote contract (what the GPU-side FastAPI must expose):

    GET  /health
        → {"status": "ok", "embedding_model": str, "reranker_model": str,
           "collection": str}

    POST /search          body: {"question": str, "top_k": int|null,
                                  "agent_mode": "rag"|"multi",
                                  "filters": dict|null}
        → {"sources": [{"doc_name": str, "excerpt": str, "node_path": str,
                        "score": float, "retriever": str,
                        "image_url": str|null, ...}, ...],
           "agent_steps": [...] | null, "filters_applied": dict|null,
           "filter_fallback": bool}
        (Generation is deferred — /search is retrieval-only and maps to
         RAGOrchestrator.search(); the remote already shapes chunks into the
         frontend's source format.)

    GET  /settings        → effective engine settings (RagSettings-shaped)
    PUT  /settings        body: settings dict
        → {"settings": {...}, "requires_reindex": bool, "collection": str}
        (The remote selects/creates the per-embedding-model Chroma collection
         and hot-swaps the reranker.)
    POST /settings/reset  → effective engine settings
    GET  /models          → {"embedding": {...}, "reranker": {...}}  (registry)

    POST /documents       body: {"name": str, "content": str}
        → {"doc_id": str, "name": str, "indexed_chunks": int}
        (Index one uploaded markdown doc into the active collection. doc_id is
         the engine content hash — store it to delete/re-index later.)
    DELETE /documents/{doc_id}
        → {"doc_id": str, "removed_chunks": int, "indexed_chunks": int}
    POST /index           → rebuild the whole active collection (seed corpus)

Every call raises `RemoteUnavailable` on connection/timeout/HTTP/parse errors so
callers can fall back to the mock without catching httpx internals.
"""

from __future__ import annotations

import asyncio
import logging
import ssl
import time
from typing import Any, Dict, Optional

import httpx

import config

logger = logging.getLogger(__name__)

# Free ngrok tunnels are occasionally flaky — a TLS connection can be torn down
# mid-request ("EOF occurred in violation of protocol"). Those are transport
# errors (not HTTP status errors), so they are safe to retry a couple of times
# before giving up and falling back to the mock.
_RETRIES = 3                # extra attempts after the first (4 total) — flaky VPN insurance
_RETRY_BACKOFF = 0.8        # seconds, multiplied by attempt number


def _build_ssl_context() -> ssl.SSLContext:
    """TLS context that tolerates server-initiated renegotiation.

    On filtered networks (e.g. behind a VPN), the tunnel can request a mid-stream
    TLS renegotiation. Windows curl/schannel handles it fine, but Python's
    OpenSSL 3 rejects it by default and the request dies with
    "EOF occurred in violation of protocol". OP_LEGACY_SERVER_CONNECT (0x4)
    re-enables it. Certificate verification stays ON (the cert chain is the real
    ngrok one — curl validated it), so this is safe.
    """
    ctx = ssl.create_default_context()
    ctx.options |= getattr(ssl, "OP_LEGACY_SERVER_CONNECT", 0x4)
    return ctx


# Built once and reused by every request (sync + async).
_SSL_CONTEXT = _build_ssl_context()


class RemoteUnavailable(RuntimeError):
    """Raised when the remote RAG service cannot be reached or returns an error."""


def is_enabled() -> bool:
    """True when a remote RAG service is configured (RAG_REMOTE_URL set)."""
    return config.remote_enabled()


def _url(path: str) -> str:
    return f"{config.RAG_REMOTE_URL}{path}"


def _headers() -> Dict[str, str]:
    headers = {
        "Accept": "application/json",
        # Free ngrok domains otherwise inject an HTML interstitial for
        # non-browser clients; this header asks ngrok to pass the request straight through.
        "ngrok-skip-browser-warning": "true",
    }
    if config.RAG_REMOTE_API_KEY:
        headers["Authorization"] = f"Bearer {config.RAG_REMOTE_API_KEY}"
    return headers


def _wrap_errors(path: str, exc: Exception) -> "RemoteUnavailable":
    """Normalise any httpx/parse failure into RemoteUnavailable with context."""
    logger.warning("Remote RAG call failed. path=%s error=%s", path, exc)
    return RemoteUnavailable(f"remote RAG '{path}' failed: {exc}")


# ---------------------------------------------------------------------------
# Async — used on the chat hot path
# ---------------------------------------------------------------------------

async def search(
    question: str,
    top_k: Optional[int] = None,
    agent_mode: str = "rag",
    filters: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Retrieve ranked sources for a question. Raises RemoteUnavailable on failure.

    ``filters`` is an optional Chroma-style metadata filter.  The Phase-3
    degree filter is built in :mod:`services.rag_service`; keeping the wire
    contract here generic means the engine remains the only place that knows
    Chroma's filter syntax.
    """
    payload: Dict[str, Any] = {"question": question, "agent_mode": agent_mode}
    if top_k is not None:
        payload["top_k"] = top_k
    if filters:
        payload["filters"] = filters
    last_exc: Exception = RemoteUnavailable("/search not attempted")
    for attempt in range(_RETRIES + 1):
        try:
            async with httpx.AsyncClient(
                timeout=config.RAG_REMOTE_TIMEOUT, verify=_SSL_CONTEXT,
            ) as client:
                resp = await client.post(_url("/search"), json=payload, headers=_headers())
                resp.raise_for_status()
                return resp.json()
        except httpx.TransportError as exc:          # connect/read/SSL — transient
            last_exc = exc
            if attempt < _RETRIES:
                await asyncio.sleep(_RETRY_BACKOFF * (attempt + 1))
                continue
            raise _wrap_errors("/search", exc) from exc
        except (httpx.HTTPError, ValueError) as exc:  # status/parse — don't retry
            raise _wrap_errors("/search", exc) from exc
    raise _wrap_errors("/search", last_exc)


async def rerank(queries: list, passages: list) -> Dict[str, Any]:
    """Batched cross-encoder scoring on the engine (agentic dual retrieval).

    Sends BOTH query forms (raw + condensed) and the deduped candidate texts in
    one round-trip; returns ``{"scores": [[...] per query], "model": str}``.
    Raises RemoteUnavailable on ANY failure — including a 404 from an older
    engine build or a 409 when reranking is disabled — so the caller can fall
    back to rank fusion (CW-RRF) and surface the degradation.
    """
    payload: Dict[str, Any] = {"queries": list(queries or []), "passages": list(passages or [])}
    last_exc: Exception = RemoteUnavailable("/rerank not attempted")
    for attempt in range(_RETRIES + 1):
        try:
            async with httpx.AsyncClient(
                timeout=config.RAG_REMOTE_TIMEOUT, verify=_SSL_CONTEXT,
            ) as client:
                resp = await client.post(_url("/rerank"), json=payload, headers=_headers())
                resp.raise_for_status()
                return resp.json()
        except httpx.TransportError as exc:          # connect/read/SSL — transient
            last_exc = exc
            if attempt < _RETRIES:
                await asyncio.sleep(_RETRY_BACKOFF * (attempt + 1))
                continue
            raise _wrap_errors("/rerank", exc) from exc
        except (httpx.HTTPError, ValueError) as exc:  # status/parse — don't retry
            raise _wrap_errors("/rerank", exc) from exc
    raise _wrap_errors("/rerank", last_exc)


# ---------------------------------------------------------------------------
# Sync — used by the admin settings + document paths
# ---------------------------------------------------------------------------

def _request_sync(
    method: str,
    path: str,
    body: Optional[Dict[str, Any]] = None,
    timeout: Optional[float] = None,
) -> Dict[str, Any]:
    """One sync request with retry on transient transport (TLS/connection) errors."""
    last_exc: Exception = RemoteUnavailable(f"{path} not attempted")
    for attempt in range(_RETRIES + 1):
        try:
            with httpx.Client(
                timeout=timeout or config.RAG_REMOTE_TIMEOUT, verify=_SSL_CONTEXT,
            ) as client:
                resp = client.request(method, _url(path), json=body, headers=_headers())
                resp.raise_for_status()
                return resp.json()
        except httpx.TransportError as exc:          # connect/read/SSL — transient, retry
            last_exc = exc
            if attempt < _RETRIES:
                time.sleep(_RETRY_BACKOFF * (attempt + 1))
                continue
            raise _wrap_errors(path, exc) from exc
        except (httpx.HTTPError, ValueError) as exc:  # status/parse — don't retry
            raise _wrap_errors(path, exc) from exc
    raise _wrap_errors(path, last_exc)


def _get(path: str) -> Dict[str, Any]:
    return _request_sync("GET", path)


def _send(
    method: str,
    path: str,
    body: Optional[Dict[str, Any]] = None,
    timeout: Optional[float] = None,
) -> Dict[str, Any]:
    return _request_sync(method, path, body, timeout)


def health() -> Dict[str, Any]:
    return _get("/health")


def probe_health(timeout: float = 3.0) -> Dict[str, Any]:
    """One short /health attempt for dashboards (no retries, no warning log).

    The chat path keeps using :func:`health` with its retry policy; the admin
    dashboard only needs a fast yes/no, and a dead ngrok tunnel must not hold
    the page for the full retry window.
    """
    try:
        with httpx.Client(timeout=timeout, verify=_SSL_CONTEXT) as client:
            resp = client.get(_url("/health"), headers=_headers())
            resp.raise_for_status()
            return resp.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise RemoteUnavailable(f"health probe failed: {exc}") from exc


def get_settings() -> Dict[str, Any]:
    return _get("/settings")


def put_settings(settings: Dict[str, Any]) -> Dict[str, Any]:
    return _send("PUT", "/settings", settings)


def reset_settings() -> Dict[str, Any]:
    return _send("POST", "/settings/reset")


def get_models() -> Dict[str, Any]:
    return _get("/models")


# --- Document management (admin uploads) -----------------------------------
# Indexing can take a few seconds on the GPU, so these use a longer timeout
# than the default search/settings calls.
_DOC_TIMEOUT = 120.0


def index_document(name: str, content: str) -> Dict[str, Any]:
    """Index one uploaded markdown doc into the active collection.

    Returns ``{doc_id, name, indexed_chunks}``. The ``doc_id`` (engine content
    hash) must be stored so the document can later be deleted/re-indexed.
    """
    return _send("POST", "/documents", {"name": name, "content": content},
                 timeout=_DOC_TIMEOUT)


def delete_document(doc_id: str) -> Dict[str, Any]:
    """Remove one document's chunks from the active collection."""
    return _send("DELETE", f"/documents/{doc_id}", timeout=_DOC_TIMEOUT)


def reindex() -> Dict[str, Any]:
    """Rebuild the whole active collection from the engine's seed corpus (POST /index)."""
    return _send("POST", "/index", timeout=600.0)
