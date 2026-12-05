"""
Settings Service — admin-editable RAG engine config.

Local persistence (`rag_settings.json`) stays the source of truth for the admin
panel, so the page always renders even when the GPU host is offline. When a
remote RAG service is configured, every save/reset is ALSO pushed to it so the
engine rebuilds the orchestrator: switching the embedding model points
retrieval at that model's own Chroma collection (re-index required), while
switching the reranker is a hot swap (no re-index). A remote failure never
blocks the local save — it is logged and surfaced via the returned payload.
"""

from __future__ import annotations

import json
import logging
import os
import re
from typing import Any, Dict

from config import (
    DEFAULT_RAG_SETTINGS,
    EMBEDDING_MODELS,
    INDEX_STATE_FILE,
    RERANKER_MODELS,
    SETTINGS_FILE,
)
from services import rag_remote

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Engine settings sync
#
# The remote engine keeps its settings IN MEMORY and resets to its own defaults
# whenever the Kaggle server restarts. To guarantee the student chat always
# reflects what the admin configured here, we re-push the persisted settings
# whenever we notice a new engine boot id (i.e. a restart). The boot id rides
# along on the /search and /health responses, so detecting a restart costs no
# extra round-trip on the hot path.
# ---------------------------------------------------------------------------

_last_synced_boot_id: str | None = None


def sync_to_remote() -> bool:
    """Push the locally-persisted settings to the engine (best-effort).

    Records the engine's current boot id on success so :func:`note_engine_boot`
    won't trigger a redundant re-sync for the same engine process. Returns True
    when the push succeeded.
    """
    global _last_synced_boot_id
    if not rag_remote.is_enabled():
        return False
    try:
        rag_remote.put_settings(load_settings())
        try:
            _last_synced_boot_id = rag_remote.health().get("boot_id")
        except rag_remote.RemoteUnavailable:
            pass
        logger.info("Settings synced to engine (boot_id=%s).", _last_synced_boot_id)
        return True
    except rag_remote.RemoteUnavailable:
        logger.warning("Could not sync settings to engine — it is unreachable.")
        return False


def note_engine_boot(boot_id: str | None) -> bool:
    """Return True when ``boot_id`` is a NEW engine process (needs a re-sync).

    Called with the boot id seen on a /search (or /health) response. A change
    means the engine restarted and reset its settings to defaults, so the caller
    should re-push via :func:`sync_to_remote`.
    """
    return bool(boot_id) and boot_id != _last_synced_boot_id


# ---------------------------------------------------------------------------
# Re-index pending flag
#
# Set when the admin switches the embedding model (the new model's collection
# is empty until a full rebuild) and cleared once "rebuild all" succeeds. Read
# by BOTH the settings page and the documents page so a pending re-index is
# always visible to the admin.
# ---------------------------------------------------------------------------

def is_reindex_pending() -> bool:
    """Whether the documents still need a full re-index into the active model."""
    try:
        if INDEX_STATE_FILE.exists():
            data = json.loads(INDEX_STATE_FILE.read_text(encoding="utf-8"))
            return bool(data.get("pending_reindex", False))
    except (json.JSONDecodeError, OSError):
        pass
    return False


def set_reindex_pending(value: bool) -> None:
    """Atomically persist the display flag (temp file + os.replace)."""
    tmp = INDEX_STATE_FILE.with_name(INDEX_STATE_FILE.name + ".tmp")
    try:
        tmp.write_text(
            json.dumps({"pending_reindex": bool(value)}), encoding="utf-8"
        )
        os.replace(tmp, INDEX_STATE_FILE)
    except OSError as exc:
        logger.warning("could not persist reindex flag: %s", exc)
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass


def load_settings() -> Dict:
    """Return persisted settings merged over defaults (defaults fill any gaps)."""
    merged = dict(DEFAULT_RAG_SETTINGS)
    if SETTINGS_FILE.exists():
        try:
            stored = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
            if isinstance(stored, dict):
                merged.update({k: v for k, v in stored.items() if k in DEFAULT_RAG_SETTINGS})
        except (json.JSONDecodeError, OSError):
            pass
    return merged


def _persist(settings: Dict) -> None:
    SETTINGS_FILE.write_text(
        json.dumps(settings, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def save_settings(new_settings: Dict) -> Dict:
    """Validate against known keys, persist locally, push to the remote engine."""
    previous = load_settings()
    merged = dict(previous)
    merged.update({k: v for k, v in new_settings.items() if k in DEFAULT_RAG_SETTINGS})
    _persist(merged)

    # Forward to the engine so it actually switches models/collections. The
    # local save above already succeeded, so a remote hiccup is non-fatal.
    if rag_remote.is_enabled():
        try:
            rag_remote.put_settings(merged)
            if requires_reindex(previous, merged):
                logger.info(
                    "Embedding model changed %r → %r — remote will use that "
                    "model's collection; a re-index of documents is required.",
                    previous.get("embedding_model"), merged.get("embedding_model"),
                )
        except rag_remote.RemoteUnavailable:
            logger.warning(
                "Settings saved locally but the remote RAG engine was "
                "unreachable; the engine will pick them up on next sync."
            )

    return merged


def reset_settings() -> Dict:
    """Restore factory defaults locally and on the remote engine."""
    defaults = dict(DEFAULT_RAG_SETTINGS)
    _persist(defaults)
    if rag_remote.is_enabled():
        try:
            rag_remote.reset_settings()
        except rag_remote.RemoteUnavailable:
            logger.warning("Local settings reset, but remote engine was unreachable.")
    return defaults


# ---------------------------------------------------------------------------
# Model registry + re-index helpers
# ---------------------------------------------------------------------------

def requires_reindex(old: Dict, new: Dict) -> bool:
    """True when the change implies re-indexing every document.

    Only the embedding model affects stored vectors; everything else (reranker,
    weights, top_k, chunking knobs at query time) is applied without re-indexing.
    """
    return old.get("embedding_model") != new.get("embedding_model")


def collection_for(embedding_model: str) -> str:
    """Deterministic per-embedding-model Chroma collection name.

    Each embedding model gets its own collection (vectors of different models
    are not comparable), so switching models never mixes vector spaces.
    """
    slug = re.sub(r"[^a-z0-9]+", "_", (embedding_model or "").lower()).strip("_")
    return f"persian_rag__{slug}"


def get_model_registry() -> Dict[str, Any]:
    """Available embedding/reranker models for the admin pickers.

    Prefers the engine's live registry (single source of truth) and falls back
    to the static mirror in config so the panel still renders offline.
    """
    if rag_remote.is_enabled():
        try:
            return rag_remote.get_models()
        except rag_remote.RemoteUnavailable:
            logger.info("Remote /models unavailable — using static registry mirror.")
    return {"embedding": EMBEDDING_MODELS, "reranker": RERANKER_MODELS}
