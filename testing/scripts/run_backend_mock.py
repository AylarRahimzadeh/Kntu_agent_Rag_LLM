"""Start the backend in FORCED mock mode for the testing phase.

Why a launcher instead of ``$env:RAG_REMOTE_URL=""``?
    Windows drops empty environment variables when they are written with
    ``SetEnvironmentVariable(name, "")``, which would make ``config.load_dotenv``
    fill ``RAG_REMOTE_URL`` back in from ``backend/.env``.  Setting the key
    in-process *before* importing ``main`` guarantees an empty (falsy) value,
    and python-dotenv's ``override=False`` then leaves it alone.

This file is a TEST HARNESS. It does not import or modify application code.
"""

from __future__ import annotations

import logging
import os
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[2] / "KNTU-Agentic-RAG-Chatbot-main" / "backend"
sys.path.insert(0, str(BACKEND))
os.chdir(BACKEND)

# Hard mock: no Kaggle / ngrok contact at all.
os.environ["RAG_REMOTE_URL"] = ""
os.environ["RAG_REMOTE_API_KEY"] = ""
os.environ["LMSTUDIO_BASE_URL"] = "http://127.0.0.1:9/v1"  # unreachable on purpose

# Keep the shipped default pipeline selection (rag_settings.json decides v2).
os.environ.pop("AGENTIC_V2", None)

import uvicorn  # noqa: E402

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    print("MOCK MODE — RAG_REMOTE_URL='' (no external engine)", flush=True)
    uvicorn.run(
        "main:app",
        host="127.0.0.1",
        port=int(os.environ.get("MOCK_PORT", "8000")),
        log_level="info",
        access_log=False,
    )
