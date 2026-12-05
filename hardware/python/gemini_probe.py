"""Probe Gemini PDF->Markdown capacity (output length, finish reason, timing).

Run with the backend virtualenv so ``google-genai`` and ``pypdf`` are available:

    cd KNTU-Agentic-RAG-Chatbot-main/backend
    .venv\\Scripts\\python.exe ..\\..\\hardware\\python\\gemini_probe.py

The probe calls the real API once.  It is only used to choose the page chunk
size for the batch converter, not by the batch converter itself.
"""

from __future__ import annotations

import asyncio
import os
import sys
import time
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[2] / "KNTU-Agentic-RAG-Chatbot-main" / "backend"
sys.path.insert(0, str(BACKEND))

import config  # noqa: E402
from prompts.markdown_prompt import MARKDOWN_PROMPT  # noqa: E402

if config.GEMINI_PROXY_URL:
    os.environ.setdefault("HTTP_PROXY", config.GEMINI_PROXY_URL)
    os.environ.setdefault("HTTPS_PROXY", config.GEMINI_PROXY_URL)

from google import genai  # noqa: E402
from google.genai import types  # noqa: E402


async def main() -> int:
    if len(sys.argv) > 1:
        pdf = Path(sys.argv[1])
    else:
        corpus = Path(__file__).resolve().parents[2] / "final_database"
        pdf = next((path for path in corpus.rglob("*.pdf")), None)
        if pdf is None:
            print("usage: gemini_probe.py <path-to-pdf>")
            return 2
    client = genai.Client(api_key=config.GEMINI_API_KEY)
    started = time.time()
    response = await client.aio.models.generate_content(
        model=config.GEMINI_MODEL,
        contents=[
            types.Part.from_bytes(data=pdf.read_bytes(), mime_type="application/pdf"),
            MARKDOWN_PROMPT,
        ],
        config=types.GenerateContentConfig(
            temperature=0.0,
            max_output_tokens=65536,
        ),
    )
    elapsed = time.time() - started
    text = response.text or ""
    candidate = response.candidates[0] if response.candidates else None
    finish = getattr(candidate, "finish_reason", None)
    usage = response.usage_metadata
    print(f"file={pdf.name} elapsed={elapsed:.1f}s chars={len(text)} finish={finish}")
    print(
        "prompt_tokens=", getattr(usage, "prompt_token_count", None),
        "candidates_tokens=", getattr(usage, "candidates_token_count", None),
        "total_tokens=", getattr(usage, "total_token_count", None),
    )
    print("head:", text[:300].replace("\n", " | "))
    print("tail:", text[-300:].replace("\n", " | "))
    return 0 if text else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
