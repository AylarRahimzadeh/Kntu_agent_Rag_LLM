import logging
from contextlib import asynccontextmanager
from typing import List

from fastapi import FastAPI, Depends
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.orm import Session

import config
import database
import schemas
import services
from fastapi.middleware.cors import CORSMiddleware

import config
from config import UPLOAD_DIR
from database import Base, engine, ensure_schema
from routers import (
    admin,
    auth,
    calendar,
    chat,
    dataset,
    documents,
    forms,
    ingestion,
    notifications,
)
from services import rag_remote, settings_service
from services import chat_turn_service, document_service
from services import landing_service

logger = logging.getLogger("kntu")
logging.basicConfig(level=logging.INFO)


def _log_remote_status() -> None:
    """At startup, show which engine URL is in use and whether it's reachable.

    The most common upload/search failure is the laptop pointing at a stale
    ngrok URL (free ngrok hands out a new url every Kaggle run). Surfacing this
    on boot turns a confusing "خطا" into an obvious "engine not reachable".
    """
    if not config.remote_enabled():
        logger.warning("RAG ENGINE: DISABLED (RAG_REMOTE_URL empty) — answers are MOCK.")
        return
    logger.info("RAG ENGINE URL: %s", config.RAG_REMOTE_URL)
    try:
        h = rag_remote.health()
        logger.info("RAG ENGINE: reachable OK — indexed_chunks=%s collection=%s",
                    h.get("indexed_chunks"), h.get("collection"))
        # The engine boots with its own default settings — push the admin's
        # persisted settings now so the very first student query already
        # reflects the panel (not the engine defaults).
        if settings_service.sync_to_remote():
            logger.info("RAG ENGINE: admin settings pushed on startup.")
    except rag_remote.RemoteUnavailable as exc:
        logger.warning(
            "RAG ENGINE: NOT REACHABLE at %s — uploads/search fall back to mock. "
            "Is this the CURRENT ngrok url from your last Cell-4 run? (%s)",
            config.RAG_REMOTE_URL, exc,
        )


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Create DB tables, run additive migrations, and ensure upload dir on startup.
    # DATA_DIR is configurable (KNTU_DATA_DIR) and may point at a fresh mount.
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    Base.metadata.create_all(bind=engine)
    ensure_schema()
    # Phase 2: a job left RUNNING by a killed process becomes INTERRUPTED; its
    # unfinished items are marked FAILED. Startup must not fail if this query
    # hits an old/incomplete schema.
    try:
        recovered = document_service.recover_interrupted_jobs()
        if recovered:
            logger.warning("Recovered %s interrupted reindex job(s).", recovered)
    except Exception:  # noqa: BLE001 — recovery must not block boot
        logger.exception("reindex job recovery failed")
    # Follow-up to Phase 4: turns left pending/streaming by a killed process are
    # failed at startup (single-worker deployment). Empty placeholders are
    # removed so the UI never shows a permanent "generating" bubble.
    try:
        recovered_turns = chat_turn_service.recover_interrupted_turns()
        if recovered_turns:
            logger.warning("Recovered %s interrupted chat turn(s).", recovered_turns)
    except Exception:  # noqa: BLE001 — recovery must not block boot
        logger.exception("chat turn recovery failed")
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    _log_remote_status()
    if not config.gemini_enabled():
        logger.warning(
            "GEMINI CONVERTER: GEMINI_API_KEY is not set — the ingestion wizard's "
            "PDF→Markdown conversion will fail with a configuration error until "
            "the key is added to backend/.env."
        )
    yield

    # D3: release pooled connections to the engine cleanly.
    try:
        await rag_remote.aclose()
        rag_remote.close()
    except Exception:  # noqa: BLE001 — shutdown must not raise
        logger.debug("remote RAG client shutdown failed", exc_info=True)


app = FastAPI(
    title="KNTU RAG Chatbot API",
    description="Academic RAG Chatbot for K. N. Toosi University of Technology",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Phase 3: reconstructed images referenced by source cards / the admin browser.
# The mount is skipped (with a warning) when the corpus lives on another host.
if config.DATASET_ASSETS_DIR.exists():
    app.mount(
        "/static/assets",
        StaticFiles(directory=str(config.DATASET_ASSETS_DIR)),
        name="dataset-assets",
    )
else:
    logger.warning(
        "DATASET ASSETS: %s does not exist — /static/assets is unavailable",
        config.DATASET_ASSETS_DIR,
    )

app.include_router(auth.router, prefix="/api")
app.include_router(chat.router, prefix="/api")
app.include_router(documents.router, prefix="/api")
app.include_router(ingestion.router, prefix="/api")
app.include_router(admin.router, prefix="/api")
app.include_router(dataset.router, prefix="/api")
app.include_router(forms.router, prefix="/api")
app.include_router(calendar.router, prefix="/api")
app.include_router(calendar.public_router, prefix="/api")
app.include_router(notifications.router, prefix="/api")


@app.get("/")
def root():
    return {"message": "KNTU RAG API is running"}


@app.get("/healthz")
def healthz():
    """Liveness: the process is up (no DB/network dependency)."""
    return {"status": "ok", "service": "kntu-rag"}


@app.get("/readyz")
def readyz():
    """Readiness: DB reachable and the additive schema is present.

    Deliberately does not call the optional RAG engine (a slow tunnel must not
    fail a readiness probe); this keeps worker rollouts deterministic.
    """
    checks = {
        "database": False,
        "schema": False,
        "quota_backend": config.TOKEN_QUOTA_BACKEND,
        "dialect": engine.dialect.name,
    }
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
            checks["database"] = True
            conn.execute(text("SELECT 1 FROM chat_turns LIMIT 1"))
            checks["schema"] = True
    except Exception:  # noqa: BLE001 — readiness returns 503, never raises
        logging.getLogger("kntu").exception("readiness check failed")

    ready = checks["database"] and checks["schema"]
    return JSONResponse(
        status_code=200 if ready else 503,
        content={"status": "ready" if ready else "not_ready", **checks},
    )


@app.get("/api/announcements/active", response_model=List[schemas.AnnouncementOut])
def list_active_announcements(db: Session = Depends(database.get_db)):
    return services.announcement_service.list_active(db)


@app.get("/api/public/landing-stats", response_model=schemas.LandingStatsOut)
def public_landing_stats(db: Session = Depends(database.get_db)):
    """Aggregate corpus counts for the public landing page (roadmap 1.4)."""
    return landing_service.get_public_stats(db)
