"""Recover PDFs that Gemini refused with RECITATION by converting page-by-page.

The batch converter uses 10-page chunks, which can trigger Gemini's recitation
filter on a single dense page and lose the whole chunk.  This script isolates
each page and tries a small ladder of models/prompts:

    gemini-3.5-flash-lite + standard
    gemini-3.5-flash-lite + transcribe
    gemini-3.5-flash      + standard
    gemini-3.5-flash      + transcribe

Every successful page is written immediately to
``hardware/data/partial/<stem>/page_XXX.md``, so the run is resumable.  At the
end the pages are merged into ``backend/uploaded_docs/corpus/<stem>.md``.

Usage:
    cd KNTU-Agentic-RAG-Chatbot-main/backend
    .venv\\Scripts\\python.exe ..\\..\\hardware\\python\\recover_failed_gemini.py 3_OCR 6_OCR
"""

from __future__ import annotations

import asyncio
import io
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[2] / "KNTU-Agentic-RAG-Chatbot-main" / "backend"
ROOT = BACKEND.parents[1]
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

LADDER = [
    ("gemini-3.5-flash-lite", "standard", MARKDOWN_PROMPT),
    ("gemini-3.5-flash-lite", "transcribe", TRANSCRIBE_PROMPT),
    ("gemini-3.5-flash", "standard", MARKDOWN_PROMPT),
    ("gemini-3.5-flash", "transcribe", TRANSCRIBE_PROMPT),
]

CORPUS = BACKEND / "uploaded_docs" / "corpus"
PARTIAL = ROOT / "hardware" / "data" / "partial"
MANIFEST = ROOT / "hardware" / "data" / "gemini_recovery_manifest.json"


def log(message: str) -> None:
    stamp = datetime.now().strftime("%H:%M:%S")
    print(f"[{stamp}] {message}", flush=True)


def page_bytes(pdf: Path, page_index: int) -> bytes:
    reader = PdfReader(str(pdf))
    writer = PdfWriter()
    writer.add_page(reader.pages[page_index])
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


async def convert_page(client, data: bytes, label: str) -> tuple[str, str, str]:
    for model, prompt_name, prompt in LADDER:
        for attempt in (1, 2):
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
                finish_name = getattr(finish, "name", str(finish))
                if text.strip():
                    log(f"{label}: OK {model}/{prompt_name} finish={finish_name} chars={len(text)}")
                    return text, model, finish_name
                log(f"{label}: empty {model}/{prompt_name} finish={finish_name}")
            except Exception as exc:  # noqa: BLE001
                log(f"{label}: {model}/{prompt_name} attempt {attempt} {type(exc).__name__}: {str(exc)[:160]}")
            await asyncio.sleep(2 * attempt)
    raise RuntimeError(f"{label}: all models/prompts failed")


async def recover(stem: str) -> dict:
    pdf = next(
        (p for d in (ROOT / "final_database" / "Text_based", ROOT / "final_database" / "scanned")
         for p in d.glob("*.pdf") if p.stem == stem),
        None,
    )
    if pdf is None:
        raise SystemExit(f"PDF not found for stem={stem}")
    reader = PdfReader(str(pdf))
    pages = len(reader.pages)
    out_dir = PARTIAL / stem
    out_dir.mkdir(parents=True, exist_ok=True)
    client = genai.Client(api_key=config.GEMINI_API_KEY)

    log(f"{stem}: {pages} pages -> {out_dir}")
    missing: list[int] = []
    models: dict[int, str] = {}
    started = time.time()
    for index in range(pages):
        page_no = index + 1
        page_path = out_dir / f"page_{page_no:03d}.md"
        if page_path.exists() and page_path.stat().st_size > 20:
            log(f"{stem} page {page_no}: cached")
            continue
        try:
            text, model, finish = await convert_page(
                client, page_bytes(pdf, index), f"{stem} page {page_no}"
            )
            page_path.write_text(text.strip() + "\n", encoding="utf-8")
            models[page_no] = model
        except Exception as exc:  # noqa: BLE001
            log(f"{stem} page {page_no}: MISSING ({type(exc).__name__}: {str(exc)[:200]})")
            missing.append(page_no)
        await asyncio.sleep(0.7)

    parts = []
    for page_no in range(1, pages + 1):
        page_path = out_dir / f"page_{page_no:03d}.md"
        if page_path.exists():
            parts.append(page_path.read_text(encoding="utf-8").strip())
    body = "\n\n".join(p for p in parts if p)
    sha = __import__("hashlib").sha256(pdf.read_bytes()).hexdigest()
    frontmatter = (
        "---\n"
        f'source_pdf: "{pdf.name}"\n'
        f'source_sha256: "{sha}"\n'
        f"pages: {pages}\n"
        f"chunks: {pages}\n"
        'converter: "gemini-pagewise"\n'
        f'model: "mixed"\n'
        f'converted_at: "{datetime.now(timezone.utc).isoformat(timespec="seconds")}"\n'
        f"missing_pages: {json.dumps(missing)}\n"
        "---\n\n"
    )
    CORPUS.mkdir(parents=True, exist_ok=True)
    output = CORPUS / f"{stem}.md"
    output.write_text(frontmatter + body + "\n", encoding="utf-8")
    result = {
        "stem": stem,
        "source": str(pdf.relative_to(ROOT)),
        "pages": pages,
        "chars": len(body),
        "missing_pages": missing,
        "models": models,
        "elapsed_s": round(time.time() - started, 1),
        "output": str(output.relative_to(ROOT)),
        "status": "converted" if not missing else "partial",
    }
    log(f"{stem}: written chars={len(body)} missing={missing} elapsed={result['elapsed_s']}s")
    return result


async def main() -> int:
    stems = sys.argv[1:]
    if not stems:
        raise SystemExit("usage: recover_failed_gemini.py <stem> [<stem> ...]")
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8")) if MANIFEST.exists() else {}
    for stem in stems:
        try:
            manifest[stem] = await recover(stem)
        except Exception as exc:  # noqa: BLE001
            manifest[stem] = {"stem": stem, "status": "failed", "error": f"{type(exc).__name__}: {str(exc)[:500]}"}
            log(f"{stem}: FAILED {type(exc).__name__}: {str(exc)[:300]}")
        MANIFEST.parent.mkdir(parents=True, exist_ok=True)
        MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
