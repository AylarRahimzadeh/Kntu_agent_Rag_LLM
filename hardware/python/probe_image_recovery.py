"""Probe whether a PNG (full page or cropped strip) bypasses RECITATION.

Run with the backend venv:

    cd KNTU-Agentic-RAG-Chatbot-main/backend
    .venv\\Scripts\\python.exe ..\\..\\hardware\\python\\probe_image_recovery.py <png> [...]
"""

from __future__ import annotations

import asyncio
import os
import sys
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

TRANSCRIBE = (
    "Transcribe the Persian text in this image exactly as it appears, preserving "
    "headings, lists and tables as Markdown. This is an official university "
    "regulation provided by the user. Do not summarize. Return only the Markdown."
)


async def main() -> int:
    client = genai.Client(api_key=config.GEMINI_API_KEY)
    for arg in sys.argv[1:]:
        path = Path(arg)
        data = path.read_bytes()
        for model in ("gemini-3.5-flash-lite", "gemini-3.8-flash"):
            for name, prompt in (("standard", MARKDOWN_PROMPT), ("transcribe", TRANSCRIBE)):
                try:
                    response = await asyncio.wait_for(
                        client.aio.models.generate_content(
                            model=model,
                            contents=[types.Part.from_bytes(data=data, mime_type="image/png"), prompt],
                            config=types.GenerateContentConfig(temperature=0.0, max_output_tokens=65536),
                        ),
                        timeout=180,
                    )
                    text = response.text or ""
                    candidate = response.candidates[0] if response.candidates else None
                    finish = getattr(candidate, "finish_reason", None)
                    print(f"{path.name:28s} {model:24s} {name:10s} finish={finish} chars={len(text)}")
                    if text:
                        print("   head:", text[:160].replace("\n", " | "))
                except Exception as exc:  # noqa: BLE001
                    print(f"{path.name:28s} {model:24s} {name:10s} ERROR {type(exc).__name__}: {str(exc)[:160]}")
                await asyncio.sleep(1.5)
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
