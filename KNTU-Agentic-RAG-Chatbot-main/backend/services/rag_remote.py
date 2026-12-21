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
import copy
import hashlib
import json
import logging
import random
import ssl
import threading
import time
import weakref
from typing import Any, Dict, Optional

import httpx

import config
from services import observability
from services.cache import MISS, TTLCache

logger = logging.getLogger(__name__)


class RemoteUnavailable(RuntimeError):
    """Raised when the remote RAG service cannot be reached or returns an error."""


# Free ngrok tunnels are occasionally flaky — a TLS connection can be torn down
# mid-request ("EOF occurred in violation of protocol"). Those are transport
# errors (not HTTP status errors), so they are retried with jitter inside a
# fixed budget, then the breaker opens instead of hammering a dead tunnel.
_RETRIES = 3                # legacy default; runtime uses config.RAG_REMOTE_RETRIES
_RETRY_BACKOFF = 0.8        # legacy default; runtime uses config.RAG_REMOTE_RETRY_BACKOFF


def _retries() -> int:
    """Extra attempts after the first (0 disables retries)."""
    return max(0, int(getattr(config, "RAG_REMOTE_RETRIES", _RETRIES)))


def _retry_delay(attempt: int) -> float:
    """Exponential backoff with jitter, capped by ``RAG_REMOTE_RETRY_MAX_DELAY``.

    ``attempt`` is 0-based. Full jitter (uniform in ``[base/2, base]``) keeps
    concurrent turns from retrying in lock-step after a tunnel hiccup.
    """
    base = float(getattr(config, "RAG_REMOTE_RETRY_BACKOFF", _RETRY_BACKOFF))
    cap = float(getattr(config, "RAG_REMOTE_RETRY_MAX_DELAY", 4.0))
    delay = min(cap, base * (2 ** max(0, attempt)))
    if delay <= 0:
        return 0.0
    return random.uniform(delay / 2, delay)


class CircuitBreaker:
    """Tiny consecutive-failure breaker for the remote engine.

    ``closed`` → calls flow; after ``threshold`` transport failures it opens for
    ``cooldown`` seconds; the next call is a single ``half_open`` probe — success
    closes it, failure re-opens it. Kept dependency-free so the async and sync
    call paths can share one instance.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.reset()

    def reset(self) -> None:
        with self._lock:
            self.state = "closed"
            self.failures = 0
            self.opened_at = 0.0
            self.trips = 0

    def allow(self) -> bool:
        with self._lock:
            if self.state != "open":
                return True
            cooldown = float(getattr(config, "RAG_REMOTE_BREAKER_COOLDOWN", 30.0))
            if time.monotonic() - self.opened_at >= cooldown:
                self.state = "half_open"
                logger.info("Remote RAG circuit half-open: probing the engine.")
                return True
            return False

    def record_success(self) -> None:
        with self._lock:
            if self.state != "closed":
                logger.info("Remote RAG circuit closed after a successful call.")
            self.state = "closed"
            self.failures = 0

    def record_failure(self) -> None:
        with self._lock:
            threshold = int(getattr(config, "RAG_REMOTE_BREAKER_THRESHOLD", 5))
            if threshold <= 0:
                return
            self.failures += 1
            if self.state == "half_open" or self.failures >= threshold:
                self.state = "open"
                self.opened_at = time.monotonic()
                self.trips += 1
                logger.warning(
                    "Remote RAG circuit OPEN after %d consecutive failures "
                    "(cooldown %.0fs).",
                    self.failures,
                    float(getattr(config, "RAG_REMOTE_BREAKER_COOLDOWN", 30.0)),
                )


_BREAKER = CircuitBreaker()


def breaker_state() -> str:
    """Exposed for /admin/metrics and tests."""
    return _BREAKER.state


def reset_breaker() -> None:
    """Clear breaker state (tests and admin recovery)."""
    _BREAKER.reset()


class _CircuitOpen(RemoteUnavailable):
    """Raised when the breaker refuses a call (never leaves the process)."""


def _guard_circuit(path: str) -> None:
    if not _BREAKER.allow():
        raise _CircuitOpen(
            f"remote RAG '{path}' skipped: circuit open after repeated failures"
        )


# ---------------------------------------------------------------------------
# Shared HTTP clients (D3)
# ---------------------------------------------------------------------------
# One AsyncClient per running event loop and one process-wide sync client — a
# fresh TLS handshake per request was the main latency cost on the tunnel.
_async_clients: "weakref.WeakKeyDictionary[Any, httpx.AsyncClient]" = (
    weakref.WeakKeyDictionary()
)
_sync_client: Optional[httpx.Client] = None
_clients_lock = threading.Lock()


def _async_client() -> httpx.AsyncClient:
    loop = asyncio.get_running_loop()
    client = _async_clients.get(loop)
    if client is None or client.is_closed:
        client = httpx.AsyncClient(timeout=config.RAG_REMOTE_TIMEOUT, verify=_SSL_CONTEXT)
        _async_clients[loop] = client
    return client


def _sync_http_client() -> httpx.Client:
    global _sync_client
    with _clients_lock:
        if _sync_client is None or _sync_client.is_closed:
            _sync_client = httpx.Client(
                timeout=config.RAG_REMOTE_TIMEOUT, verify=_SSL_CONTEXT
            )
        return _sync_client


async def aclose() -> None:
    """Close every async client (FastAPI shutdown). Safe to call repeatedly."""
    for client in list(_async_clients.values()):
        try:
            await client.aclose()
        except Exception:  # noqa: BLE001 — shutdown must not raise
            logger.debug("async client close failed", exc_info=True)
    _async_clients.clear()


def close() -> None:
    """Close the shared sync client (FastAPI shutdown)."""
    global _sync_client
    with _clients_lock:
        if _sync_client is not None:
            try:
                _sync_client.close()
            except Exception:  # noqa: BLE001
                logger.debug("sync client close failed", exc_info=True)
            _sync_client = None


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
# Search response cache (#1): short-lived TTL + LRU, in-process only
# ---------------------------------------------------------------------------
_SEARCH_CACHE = TTLCache(ttl_seconds=60.0, max_entries=256)


def _search_cache_enabled() -> bool:
    return bool(getattr(config, "RAG_SEARCH_CACHE_ENABLED", True)) and float(
        getattr(config, "RAG_SEARCH_CACHE_TTL_SECONDS", 60.0)
    ) > 0


def _cache_key(payload: Dict[str, Any]) -> str:
    canonical = json.dumps(
        payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")
    )
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    # The URL is part of the key so switching to a new tunnel/engine never
    # serves a response cached from the previous process.
    return "{}|{}".format(getattr(config, "RAG_REMOTE_URL", ""), digest)


def clear_search_cache() -> None:
    """Drop every cached /search response (settings/document mutations, tests)."""
    _SEARCH_CACHE.clear()


def search_cache_stats() -> Dict[str, Any]:
    stats = _SEARCH_CACHE.stats()
    stats["enabled"] = _search_cache_enabled()
    return stats


# ---------------------------------------------------------------------------
# Async — used on the chat hot path
# ---------------------------------------------------------------------------

async def _post_json(path: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    """POST with a bounded, jittered retry budget and the shared breaker."""
    _guard_circuit(path)
    attempts = _retries()
    last_exc: Exception = RemoteUnavailable(f"{path} not attempted")
    for attempt in range(attempts + 1):
        try:
            resp = await _async_client().post(
                _url(path), json=payload, headers=_headers()
            )
            resp.raise_for_status()
            data = resp.json()
            _BREAKER.record_success()
            return data
        except httpx.TransportError as exc:          # connect/read/SSL — transient
            last_exc = exc
            if attempt < attempts:
                await asyncio.sleep(_retry_delay(attempt))
                continue
            _BREAKER.record_failure()
            raise _wrap_errors(path, exc) from exc
        except (httpx.HTTPError, ValueError) as exc:  # status/parse — don't retry
            # The tunnel answered, so connectivity is fine; only transport
            # failures should count towards opening the breaker.
            _BREAKER.record_success()
            raise _wrap_errors(path, exc) from exc
    raise _wrap_errors(path, last_exc)


async def search(
    question: str,
    top_k: Optional[int] = None,
    agent_mode: str = "rag",
    filters: Optional[Dict[str, Any]] = None,
    rerank: Optional[bool] = None,
) -> Dict[str, Any]:
    """Retrieve ranked sources for a question. Raises RemoteUnavailable on failure.

    ``filters`` is an optional Chroma-style metadata filter.  The Phase-3
    degree filter is built in :mod:`services.rag_service`; keeping the wire
    contract here generic means the engine remains the only place that knows
    Chroma's filter syntax.
    """
    payload: Dict[str, Any] = {
        "question": (question or "").strip(),
        "agent_mode": agent_mode,
    }
    if top_k is not None:
        payload["top_k"] = top_k
    if filters:
        payload["filters"] = filters
    if rerank is not None:
        payload["rerank"] = bool(rerank)
    use_cache = _search_cache_enabled()
    cache_key = _cache_key(payload) if use_cache else None
    ttl = float(getattr(config, "RAG_SEARCH_CACHE_TTL_SECONDS", 60.0))
    if use_cache:
        cached = _SEARCH_CACHE.get(cache_key, ttl_seconds=ttl)
        if cached is not MISS:
            observability.incr("search_cache_hit")
            return copy.deepcopy(cached)
        observability.incr("search_cache_miss")
    data = await _post_json("/search", payload)
    if use_cache:
        _SEARCH_CACHE.set(
            cache_key,
            copy.deepcopy(data),
            ttl_seconds=ttl,
            max_entries=int(
                getattr(config, "RAG_SEARCH_CACHE_MAX_ENTRIES", 256)
            ),
        )
    return data


async def rerank(queries: list, passages: list) -> Dict[str, Any]:
    """Batched cross-encoder scoring on the engine (agentic dual retrieval).

    Sends BOTH query forms (raw + condensed) and the deduped candidate texts in
    one round-trip; returns ``{"scores": [[...] per query], "model": str}``.
    Raises RemoteUnavailable on ANY failure — including a 404 from an older
    engine build or a 409 when reranking is disabled — so the caller can fall
    back to rank fusion (CW-RRF) and surface the degradation.
    """
    payload: Dict[str, Any] = {"queries": list(queries or []), "passages": list(passages or [])}
    return await _post_json("/rerank", payload)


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
    _guard_circuit(path)
    attempts = _retries()
    last_exc: Exception = RemoteUnavailable(f"{path} not attempted")
    for attempt in range(attempts + 1):
        try:
            resp = _sync_http_client().request(
                method,
                _url(path),
                json=body,
                headers=_headers(),
                timeout=timeout or config.RAG_REMOTE_TIMEOUT,
            )
            resp.raise_for_status()
            data = resp.json()
            _BREAKER.record_success()
            return data
        except httpx.TransportError as exc:          # connect/read/SSL — transient, retry
            last_exc = exc
            if attempt < attempts:
                time.sleep(_retry_delay(attempt))
                continue
            _BREAKER.record_failure()
            raise _wrap_errors(path, exc) from exc
        except (httpx.HTTPError, ValueError) as exc:  # status/parse — don't retry
            _BREAKER.record_success()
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
    # Deliberately bypasses the breaker: the probe is how an operator (and the
    # dashboard) discovers that the tunnel is back after the breaker opened.
    try:
        resp = _sync_http_client().get(
            _url("/health"), headers=_headers(), timeout=timeout
        )
        resp.raise_for_status()
        data = resp.json()
        _BREAKER.record_success()
        return data
    except (httpx.HTTPError, ValueError) as exc:
        raise RemoteUnavailable(f"health probe failed: {exc}") from exc


def get_settings() -> Dict[str, Any]:
    return _get("/settings")


def put_settings(settings: Dict[str, Any]) -> Dict[str, Any]:
    data = _send("PUT", "/settings", settings)
    clear_search_cache()
    return data


def reset_settings() -> Dict[str, Any]:
    data = _send("POST", "/settings/reset")
    clear_search_cache()
    return data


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
    data = _send(
        "POST", "/documents", {"name": name, "content": content},
        timeout=_DOC_TIMEOUT,
    )
    clear_search_cache()
    return data


def delete_document(doc_id: str) -> Dict[str, Any]:
    """Remove one document's chunks from the active collection."""
    data = _send("DELETE", f"/documents/{doc_id}", timeout=_DOC_TIMEOUT)
    clear_search_cache()
    return data


def reindex() -> Dict[str, Any]:
    """Rebuild the whole active collection from the engine's seed corpus (POST /index)."""
    data = _send("POST", "/index", timeout=600.0)
    clear_search_cache()
    return data
