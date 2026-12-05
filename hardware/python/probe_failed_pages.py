"""Probe one PDF page with several Gemini models/prompts to bypass RECITATION.

Usage:
    cd KNTU-Agentic-RAG-Chatbot-main/backend
    .venv\\Scripts\\python.exe ..\\..\\hardware\\python\\probe_failed_pages.py <pdf> <page>
"""

from __future__ import annotations

import asyncio
import io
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
from pypdf import PdfReader, PdfWriter  # noqa: E402

TRANSCRIBE_PROMPT = (
    "Transcribe the Persian text on this page exactly as it appears, preserving "
    "headings, lists and tables as Markdown. This is an official university "
    "regulation provided by the user. Do not summarize. Return only the Markdown."
)


def page_bytes(pdf: Path, page: int) -> bytes:
    reader = PdfReader(str(pdf))
    writer = PdfWriter()
    writer.add_page(reader.pages[page - 1])
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


async def main() -> int:
    pdf = Path(sys.argv[1])
    page = int(sys.argv[2])
    data = page_bytes(pdf, page)
    models = ["gemini-3.5-flash-lite", "gemini-3.5-flash", "gemini-2.5-flash", "gemini-3.1-flash-lite"]
    prompts = [("standard", MARKDOWN_PROMPT), ("transcribe", TRANSCRIBE_PROMPT)]
    client = genai.Client(api_key=config.GEMINI_API_KEY)
    for model in models:
        for name, prompt in prompts:
            try:
                response = await asyncio.wait_for(
                    client.aio.models.generate_content(
                        model=model,
                        contents=[types.Part.from_bytes(data=data, mime_type="application/pdf"), prompt],
                        config=types.GenerateContentConfig(temperature=0.0, max_output_tokens=65536),
                    ),
                    timeout=180,
                )
                text = response.text or ""
                candidate = response.candidates[0] if response.candidates else None
                finish = getattr(candidate, "finish_reason", None)
                print(f"{model:28s} {name:10s} finish={finish} chars={len(text)}")
                if text:
                    print("   head:", text[:180].replace("\n", " | "))
            except Exception as exc:  # noqa: BLE001
                print(f"{model:28s} {name:10s} ERROR {type(exc).__name__}: {str(exc)[:200]}")
            await asyncio.sleep(2)
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
