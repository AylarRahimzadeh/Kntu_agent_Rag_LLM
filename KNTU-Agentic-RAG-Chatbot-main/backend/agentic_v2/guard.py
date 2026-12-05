# -*- coding: utf-8 -*-
"""Phase 0.5 (R8): fallback guard shared by all agentic eval entry points.

Every evaluation script must assert BEFORE starting that it is talking to the
real engine and the real generator — otherwise a run can silently measure the
mock responder or an offline notice, and the numbers are invalid.

Checks (in order, abort on first failure):
  1. ``RAG_REMOTE_URL`` is set (non-empty) — else the backend would fall back
     to the mock responder.
  2. Engine ``GET /health`` answers 200 with non-empty ``indexed_chunks`` —
     the seed corpus must actually be indexed.
  3. Canary ``POST /search`` returns sources whose first item carries
     ``covered_node_ids`` — proves the engine build is post-f7d55a5 and the
     response is shaped for node-level scoring.
  4. (generation runs only) the generation endpoint answers ``GET /models`` —
     proves the generator is reachable; the model-alias check below proves it
     is the RIGHT model.
  5. (generation runs only) the served model id contains the expected alias
     (default ``gemma-4-e4b``) — LM Studio serves whatever is loaded when a
     single model is up, so without this check a run could measure the wrong
     model and still look green.

On success returns a dict of the verified facts (for run manifests). On any
failure raises ``SystemExit`` with a copy-pasteable fix — never returns False
for the caller to ignore.

Usage:
    from agentic_v2.guard import assert_real_stack
    facts = await assert_real_stack(run_generation=True)
"""

from __future__ import annotations

from typing import Any, Dict

import httpx

import config
from services import rag_remote

CANARY_QUESTION = "حداقل واحد فارغ‌التحصیلی"
EXPECTED_MODEL_ALIAS = "gemma-4-e4b"


def _gen_headers() -> Dict[str, str]:
    h: Dict[str, str] = {"ngrok-skip-browser-warning": "true"}
    if config.LMSTUDIO_API_KEY:
        h["Authorization"] = "Bearer {}".format(config.LMSTUDIO_API_KEY)
    return h


async def assert_real_stack(
    *,
    run_generation: bool,
    canary_question: str = CANARY_QUESTION,
    expected_model_alias: str = EXPECTED_MODEL_ALIAS,
) -> Dict[str, Any]:
    """Verify the real engine + (optionally) real generator. See module doc."""
    facts: Dict[str, Any] = {}

    # 1) URL configured — else every rag_remote call falls back to mock.
    url = (config.RAG_REMOTE_URL or "").strip()
    if not url:
        raise SystemExit(
            "R8 GUARD: RAG_REMOTE_URL is empty — the backend would use the mock "
            "responder and this run would measure a fake. Set it to the Kaggle "
            "engine tunnel URL from run-backend-rag-system.ipynb cell 4:\n"
            '  set RAG_REMOTE_URL=https://<your-tunnel>.ngrok-free.dev')
    facts["rag_remote_url"] = url

    # 2) engine health + indexed corpus.
    try:
        health = rag_remote.health()
    except rag_remote.RemoteUnavailable as exc:
        raise SystemExit(
            "R8 GUARD: engine /health unreachable at {} — is the Kaggle "
            "session still running and the ngrok URL fresh? (URLs rotate on "
            "every restart.) Underlying error: {}".format(url, exc))
    indexed = health.get("indexed_chunks") or 0
    if not indexed:
        raise SystemExit(
            "R8 GUARD: engine answered /health but indexed_chunks is empty — "
            "re-run the Kaggle notebook with RAG_INDEX_SEED=1 so the seed "
            "corpus auto-indexes at startup.")
    facts["engine_collection"] = health.get("collection")
    facts["engine_indexed_chunks"] = indexed
    facts["engine_embedding"] = health.get("embedding_model")
    facts["engine_reranker"] = health.get("reranker_model")
    print("R8 guard: engine OK — collection={} indexed_chunks={}".format(
        facts["engine_collection"], indexed))

    # 3) canary search proves the real retrieval shape.
    try:
        probe = await rag_remote.search(canary_question, top_k=1)
    except rag_remote.RemoteUnavailable as exc:
        raise SystemExit(
            "R8 GUARD: canary /search failed — engine health passed but "
            "retrieval does not. Underlying error: {}".format(exc))
    sources = probe.get("sources") or []
    first = sources[0] if sources else {}
    if not first.get("covered_node_ids"):
        raise SystemExit(
            "R8 GUARD: engine answered /search but the first source has no "
            "covered_node_ids — the Kaggle session is running a STALE engine "
            "build. Re-run run-backend-rag-system.ipynb from cell 0 so the "
            "latest commit is cloned.")
    facts["canary_sources"] = len(sources)
    print("R8 guard: canary /search OK — covered_node_ids present ✓")

    # 4+5) generator reachable AND serving the expected model.
    if run_generation:
        gen_url = (config.LMSTUDIO_BASE_URL or "").rstrip("/")
        try:
            async with httpx.AsyncClient(timeout=30) as client:
                r = await client.get(gen_url + "/models",
                                     headers=_gen_headers())
                r.raise_for_status()
                models = r.json()
        except Exception as exc:
            raise SystemExit(
                "R8 GUARD: generation endpoint unreachable at {}/models — "
                "start LM Studio's local server (or the Kaggle generation "
                "tunnel) first. Underlying error: {}".format(gen_url, exc))
        served = json_model_ids(models)
        facts["generator_url"] = gen_url
        facts["generator_models"] = served
        if not any(expected_model_alias.lower() in m.lower() for m in served):
            raise SystemExit(
                "R8 GUARD: generator is up but serves {} — expected model "
                "alias containing {!r}. LM Studio answers with whatever is "
                "loaded when a single model is up, so load the {} GGUF "
                "(thinking OFF) before measuring.".format(
                    served or "nothing", expected_model_alias,
                    expected_model_alias))
        print("R8 guard: generator OK — serves {} ✓".format(served))
    return facts


def json_model_ids(models_payload: Any) -> list:
    """Extract model ids from an OpenAI-compatible /models payload."""
    if isinstance(models_payload, dict):
        data = models_payload.get("data") or []
        return [m.get("id", "") for m in data if isinstance(m, dict)]
    return []
