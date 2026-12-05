"""Serving layer — the GPU-side FastAPI that exposes the RAG engine over HTTP.

This package wraps :class:`pipeline.rag_orchestrator.RAGOrchestrator` behind a
small, robust HTTP API so the KNTU web app (running on the laptop) can use the
real Persian retrieval pipeline remotely (Option A — remote retrieval service).

Only retrieval is exposed for now; generation stays local (LM Studio) and is
wired separately.
"""
