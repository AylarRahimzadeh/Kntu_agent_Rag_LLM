"""Convert the project's 22 PDFs to Markdown with Gemini.

The script is resumable and deliberately conservative:

* Skips a PDF when ``uploaded_docs/corpus/<stem>.md`` already exists (unless
  ``--force``).
* Splits a PDF into page chunks that respect both a page ceiling (default 10)
  and a byte ceiling (default 12 MB), so large scans and the 166-page
  curriculum PDF both work with Gemini's inline-bytes API.
* Recursively halves a chunk when Gemini returns ``MAX_TOKENS`` or empty text.
* Writes one canonical file per PDF under ``backend/uploaded_docs/corpus/``
  with a small provenance front-matter block.
* Records every attempt in ``hardware/data/gemini_batch_manifest.json``.

Run with the *backend* virtualenv (it has google-genai and pypdf):

    cd KNTU-Agentic-RAG-Chatbot-main/backend
    .venv\\Scripts\\python.exe ..\\..\\hardware\\python\\batch_convert_gemini.py

Useful flags:
    --dry-run          list what would be converted and the chunk plan
    --only 2_text      convert one PDF stem
    --force            reconvert even if the output exists
    --max-pages 8      smaller chunks (slower, safer for long docs)
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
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

PDF_DIRS = [ROOT / "final_database" / "Text_based", ROOT / "final_database" / "scanned"]
OUT_DIR = BACKEND / "uploaded_docs" / "corpus"
MANIFEST = ROOT / "hardware" / "data" / "gemini_batch_manifest.json"
LOG = ROOT / "hardware" / "data" / "gemini_batch.log"

MAX_ATTEMPTS = 5
RETRY_BASE_SECONDS = 4.0
REQUEST_TIMEOUT_SECONDS = 240


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def split_pdf(pdf_bytes: bytes, max_pages: int, max_mb: int) -> list[tuple[int, int, bytes]]:
    """Return [(start_page, end_page, chunk_bytes)] with 1-based inclusive pages."""
    reader = PdfReader(io.BytesIO(pdf_bytes))
    n = len(reader.pages)
    max_bytes = max_mb * 1024 * 1024
    chunks: list[tuple[int, int, bytes]] = []
    start = 0
    while start < n:
        end = min(start + max_pages, n)
        while end > start:
            writer = PdfWriter()
            for i in range(start, end):
                writer.add_page(reader.pages[i])
            buf = io.BytesIO()
            writer.write(buf)
            data = buf.getvalue()
            if len(data) <= max_bytes:
                break
            end -= 1
        if end == start:  # a single page is still over the byte ceiling
            end = start + 1
            writer = PdfWriter()
            writer.add_page(reader.pages[start])
            buf = io.BytesIO()
            writer.write(buf)
            data = buf.getvalue()
        chunks.append((start + 1, end, data))
        start = end
    return chunks


def build_frontmatter(pdf: Path, pages: int, chunks: int, sha: str) -> str:
    return (
        "---\n"
        f'source_pdf: "{pdf.name}"\n'
        f'source_sha256: "{sha}"\n'
        f"pages: {pages}\n"
        f"chunks: {chunks}\n"
        f'converter: "gemini"\n'
        f'model: "{config.GEMINI_MODEL}"\n'
        f'converted_at: "{datetime.now(timezone.utc).isoformat(timespec="seconds")}"\n'
        "---\n\n"
    )


class Converter:
    def __init__(self) -> None:
        self.client = genai.Client(api_key=config.GEMINI_API_KEY)
        self.calls = 0

    async def convert_chunk(self, data: bytes, label: str, attempt: int = 1) -> tuple[str, str]:
        """Return (markdown, finish_reason). Raises on unrecoverable errors."""
        if attempt > MAX_ATTEMPTS:
            raise RuntimeError(f"{label}: exhausted {MAX_ATTEMPTS} attempts")
        self.calls += 1
        try:
            response = await asyncio.wait_for(
                self.client.aio.models.generate_content(
                    model=config.GEMINI_MODEL,
                    contents=[
                        types.Part.from_bytes(data=data, mime_type="application/pdf"),
                        MARKDOWN_PROMPT,
                    ],
                    config=types.GenerateContentConfig(
                        temperature=0.0,
                        max_output_tokens=65536,
                    ),
                ),
                timeout=REQUEST_TIMEOUT_SECONDS,
            )
        except Exception as exc:  # noqa: BLE001 - retry transient API/transport errors
            wait = RETRY_BASE_SECONDS * (2 ** (attempt - 1))
            log(f"{label}: attempt {attempt} failed ({type(exc).__name__}: {str(exc)[:180]}); retry in {wait:.0f}s")
            await asyncio.sleep(wait)
            return await self.convert_chunk(data, label, attempt + 1)

        text = response.text or ""
        candidate = response.candidates[0] if response.candidates else None
        finish = getattr(candidate, "finish_reason", None)
        finish_name = getattr(finish, "name", str(finish))
        if not text.strip():
            wait = RETRY_BASE_SECONDS * (2 ** (attempt - 1))
            log(f"{label}: empty response (finish={finish_name}); retry in {wait:.0f}s")
            await asyncio.sleep(wait)
            return await self.convert_chunk(data, label, attempt + 1)
        return text, finish_name

    async def convert_pdf(self, pdf: Path, max_pages: int, max_mb: int) -> dict:
        started = time.time()
        raw = pdf.read_bytes()
        sha = hashlib.sha256(raw).hexdigest()
        chunks = split_pdf(raw, max_pages=max_pages, max_mb=max_mb)
        pages = len(PdfReader(io.BytesIO(raw)).pages)
        log(f"{pdf.name}: pages={pages} chunks={len(chunks)} size={len(raw)/1e6:.1f}MB")
        parts: list[str] = []
        finishes: list[str] = []
        for index, (start, end, data) in enumerate(chunks, 1):
            label = f"{pdf.name} pages {start}-{end} ({index}/{len(chunks)})"
            text, finish = await self.convert_chunk(data, label)
            # MAX_TOKENS / truncated output: split this chunk in half and retry.
            if finish in {"MAX_TOKENS", "FINISH_REASON_MAX_TOKENS"} and (end - start) > 1:
                log(f"{label}: finish={finish}; splitting again")
                mid = (start + end) // 2
                sub = split_pdf(raw, max_pages=max(1, mid - start + 1), max_mb=max_mb)
                # Fall back to a direct page-range split for this chunk.
                reader = PdfReader(io.BytesIO(raw))
                for a, b in ((start, mid), (mid + 1, end)):
                    writer = PdfWriter()
                    for i in range(a - 1, b):
                        writer.add_page(reader.pages[i])
                    buf = io.BytesIO()
                    writer.write(buf)
                    sub_text, sub_finish = await self.convert_chunk(
                        buf.getvalue(), f"{pdf.name} pages {a}-{b}", attempt=1
                    )
                    parts.append(sub_text.strip())
                    finishes.append(sub_finish)
                continue
            parts.append(text.strip())
            finishes.append(finish)
            await asyncio.sleep(1.0)
        body = "\n\n".join(p for p in parts if p)
        output = OUT_DIR / f"{pdf.stem}.md"
        output.write_text(build_frontmatter(pdf, pages, len(chunks), sha) + body + "\n", encoding="utf-8")
        return {
            "stem": pdf.stem,
            "source": str(pdf.relative_to(ROOT)),
            "sha256": sha,
            "pages": pages,
            "chunks": len(chunks),
            "chars": len(body),
            "finishes": finishes,
            "elapsed_s": round(time.time() - started, 1),
            "output": str(output.relative_to(ROOT)),
            "status": "converted",
        }


def log(message: str) -> None:
    stamp = datetime.now().strftime("%H:%M:%S")
    line = f"[{stamp}] {message}"
    print(line, flush=True)
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with LOG.open("a", encoding="utf-8") as fh:
        fh.write(line + "\n")


def load_manifest() -> dict:
    if MANIFEST.exists():
        return json.loads(MANIFEST.read_text(encoding="utf-8"))
    return {}


def save_manifest(manifest: dict) -> None:
    MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")


async def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--only", action="append", default=[], help="PDF stem, repeatable")
    parser.add_argument("--max-pages", type=int, default=10)
    parser.add_argument("--max-mb", type=int, default=12)
    args = parser.parse_args()

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    pdfs = sorted(p for d in PDF_DIRS for p in d.glob("*.pdf"))
    manifest = load_manifest()
    todo = []
    for pdf in pdfs:
        if args.only and pdf.stem not in args.only:
            continue
        out = OUT_DIR / f"{pdf.stem}.md"
        if out.exists() and out.stat().st_size > 500 and not args.force:
            continue
        todo.append(pdf)

    log(f"PDFs={len(pdfs)} todo={len(todo)} model={config.GEMINI_MODEL}")
    if args.dry_run:
        for pdf in todo:
            raw = pdf.read_bytes()
            chunks = split_pdf(raw, args.max_pages, args.max_mb)
            print(
                f"  {pdf.name:16s} {len(raw)/1e6:6.2f} MB  "
                f"{len(PdfReader(io.BytesIO(raw)).pages):3d} pages  "
                f"-> {len(chunks)} chunks"
            )
        return 0

    if not config.GEMINI_API_KEY:
        raise SystemExit("GEMINI_API_KEY is not set in backend/.env")

    converter = Converter()
    for pdf in todo:
        manifest.setdefault(pdf.stem, {})
        try:
            result = await converter.convert_pdf(pdf, args.max_pages, args.max_mb)
            manifest[pdf.stem] = result
            log(
                f"{pdf.name}: OK chars={result['chars']} chunks={result['chunks']} "
                f"elapsed={result['elapsed_s']}s"
            )
        except Exception as exc:  # noqa: BLE001
            manifest[pdf.stem] = {
                "stem": pdf.stem,
                "source": str(pdf.relative_to(ROOT)),
                "status": "failed",
                "error": f"{type(exc).__name__}: {str(exc)[:500]}",
            }
            log(f"{pdf.name}: FAILED {type(exc).__name__}: {str(exc)[:300]}")
        save_manifest(manifest)

    ok = sum(1 for v in manifest.values() if v.get("status") == "converted")
    failed = [k for k, v in manifest.items() if v.get("status") == "failed"]
    log(f"done: converted={ok} failed={len(failed)} calls={converter.calls}")
    if failed:
        log(f"failed: {', '.join(failed)}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
