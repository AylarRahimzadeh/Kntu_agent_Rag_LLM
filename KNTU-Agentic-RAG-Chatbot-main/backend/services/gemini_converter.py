"""Gemini-backed PDF → Markdown converter.

Ported from the thesis MVP (``D:\\Thesis\\MVP\\backend\\app\\services\\gemini_service.py``)
and adapted to this project's flat imports and Persian error contract.

This replaces the earlier local ``pypdf`` converter as the engine for the
ingestion wizard's step 1. Gemini is **mandatory**: it is the converter for
every upload, there is no local fallback. When ``GEMINI_API_KEY`` is not set the
conversion fails with a clear, actionable Persian error (HTTP 503) rather than
silently producing a lower-quality result.

The PDF is sent to Gemini as inline bytes and read through the model's native
vision, which is what makes tables, images and the Persian layout survive the
conversion. Errors are raised as ``HTTPException`` with a ``{"detail": ...}``
body, matching the contract the ingestion router already uses.
"""

from __future__ import annotations

import asyncio
import io
import logging
import math
import os
import time
from typing import Any, Dict

import config
import pypdf
from fastapi import HTTPException
from prompts.markdown_prompt import MARKDOWN_PROMPT
from services.gemini_rate_limiter import estimate_tokens, gemini_rate_limiter

# The SDK is imported defensively: this module is imported by
# ``services.ingestion_service`` at application startup, so a hard ImportError
# here would stop the whole server from booting. Instead the dependency is
# recorded and only the conversion endpoint reports it, as a clear 503.
try:
    from google import genai
    from google.genai import errors as genai_errors
    from google.genai import types

    _GENAI_AVAILABLE = True
    # An empty tuple matches nothing, so the ``except`` clauses below stay valid
    # even when the SDK is missing.
    _GENAI_API_ERROR: tuple = (genai_errors.APIError,)
except ImportError:  # pragma: no cover - exercised only without the SDK
    genai = None  # type: ignore[assignment]
    genai_errors = None  # type: ignore[assignment]
    types = None  # type: ignore[assignment]
    _GENAI_AVAILABLE = False
    _GENAI_API_ERROR = ()

logger = logging.getLogger(__name__)

# The PDF goes into the request body inline.
PDF_MIME_TYPE = "application/pdf"

# 429 (RESOURCE_EXHAUSTED): retrying immediately makes the quota problem worse,
# so this is a small fixed count with a reported-delay wait.
MAX_ATTEMPTS = 3

# Used only when Gemini reports 429 or 5xx without a retryDelay.
DEFAULT_RETRY_DELAY_SECONDS = 5

# Headroom kept back for the response to travel back and be handled, so the
# backend always answers before the client's own timeout fires. The client
# waits 120s; one Gemini call is capped at GEMINI_TIMEOUT_SECONDS (90s).
RESPONSE_MARGIN_SECONDS = 10
CLIENT_TIMEOUT_SECONDS = 120


def _configure_proxy_environment() -> None:
    """Send outbound calls through the local proxy when one is configured.

    The SDK reads the standard proxy variables through httpx internally, so
    they are set here rather than hand-rolling a proxy per request.
    ``setdefault`` is deliberate: a proxy already configured in the service
    environment must win over the default from ``.env``.
    """
    if config.GEMINI_PROXY_URL:
        for variable in ("HTTP_PROXY", "HTTPS_PROXY"):
            os.environ.setdefault(variable, config.GEMINI_PROXY_URL)


# The client is built lazily on first use. Constructing it at import time would
# raise whenever the key is unset and stop the whole app from starting, which
# would take down every other endpoint too.
_client: "genai.Client | None" = None


def _get_client() -> "genai.Client":
    """Return the shared Gemini client, or fail with a clear message.

    Gemini is mandatory, so a missing key is reported as a configuration error
    the officer can act on, not as a generic 500.
    """
    global _client
    if not _GENAI_AVAILABLE:
        logger.error("Conversion requested but the google-genai SDK is not installed.")
        raise HTTPException(
            status_code=503,
            detail=(
                "کتابخانه google-genai نصب نشده است. برای فعال شدن تبدیل، "
                "دستور «pip install google-genai» را در محیط بکاند اجرا کنید."
            ),
        )
    if not config.GEMINI_API_KEY:
        logger.error("Conversion requested but GEMINI_API_KEY is not set.")
        raise HTTPException(
            status_code=503,
            detail=(
                "سرویس تبدیل مبتنی بر Gemini پیکربندی نشده است: متغیر محیطی "
                "GEMINI_API_KEY تنظیم نشده است. لطفاً کلید را در فایل backend/.env "
                "قرار دهید و سرور را دوباره اجرا کنید."
            ),
        )
    if _client is None:
        _configure_proxy_environment()
        _client = genai.Client(api_key=config.GEMINI_API_KEY)
    return _client


def _remaining(deadline: float) -> float:
    """Seconds left in this request's budget, never negative."""
    return max(0.0, deadline - time.monotonic())


def parse_retry_delay(raw: object) -> float | None:
    """Parse a Gemini ``RetryInfo.retryDelay`` such as ``"17s"`` or ``"1.5s"``."""
    if raw is None:
        return None
    text = str(raw).strip()
    if text.endswith("s"):
        text = text[:-1]
    try:
        seconds = float(text)
    except (TypeError, ValueError):
        return None
    return seconds if seconds >= 0 else None


def _reported_retry_delay(exc: genai_errors.APIError) -> float | None:
    """Read RetryInfo.retryDelay from a Gemini error response, if present."""
    details = getattr(exc, "details", None)
    if not isinstance(details, dict):
        return None
    error = details.get("error", details)
    for item in error.get("details", []) or []:
        if str(item.get("@type", "")).endswith("RetryInfo"):
            return parse_retry_delay(item.get("retryDelay"))
    return None


def validate_pdf(pdf_bytes: bytes, original_filename: str | None) -> int:
    """Validate magic bytes, size and page ceiling; return the page count.

    Runs before any Gemini call, so a bad upload is rejected immediately and
    never spends quota.
    """
    max_bytes = config.CONVERT_MAX_FILE_SIZE_MB * 1024 * 1024
    if len(pdf_bytes) > max_bytes:
        raise HTTPException(
            status_code=413,
            detail=(
                "حجم فایل بیش از حد مجاز است "
                f"(حداکثر {config.CONVERT_MAX_FILE_SIZE_MB} مگابایت)."
            ),
        )
    if not pdf_bytes.startswith(b"%PDF-"):
        raise HTTPException(
            status_code=400,
            detail="فایل ارسالی فرمت PDF معتبر ندارد (فاقد هدر استاندارد PDF).",
        )

    try:
        reader = pypdf.PdfReader(io.BytesIO(pdf_bytes))
    except Exception as exc:  # noqa: BLE001 - any parse failure means corrupt
        raise HTTPException(
            status_code=400,
            detail=f"فایل PDF قابل خواندن نیست یا رمزنگاری شده است: {exc}",
        ) from exc

    if reader.is_encrypted:
        raise HTTPException(
            status_code=400,
            detail="فایل PDF دارای گذرواژه است؛ لطفاً نسخه بدون رمز را بارگذاری کنید.",
        )

    page_count = len(reader.pages)
    if page_count == 0:
        raise HTTPException(status_code=400, detail="فایل PDF فاقد هرگونه صفحه است.")

    if page_count > config.CONVERT_MAX_PAGES:
        raise HTTPException(
            status_code=400,
            detail=(
                f"تعداد صفحات فایل ({page_count}) بیش از حد مجاز "
                f"({config.CONVERT_MAX_PAGES} صفحه) است."
            ),
        )

    return page_count


# ---------------------------------------------------------------------------
# Part-wise conversion
# ---------------------------------------------------------------------------
# Gemini accepts only a small inline payload per call, and a single response
# has a bounded output budget. Large regulations (a 166-page timetable, a
# 26MB scan) therefore cannot be converted in one request even when the upload
# ceiling is raised. Instead of rejecting them, the PDF is split into
# page-range parts and the Markdown fragments are concatenated in order.

# Appended to the verbatim conversion prompt for part 2..n. It tells the model
# which slice it is looking at and, crucially, forbids page/part markers that
# would pollute the Markdown body.
_PART_NOTE = (
    "\n\nThis PDF contains pages {first}-{last} of a larger document "
    "(part {index} of {total}). Convert only these pages. "
    "Do not add page numbers, part markers, or explanations."
)


def _slice_pdf_pages(reader: pypdf.PdfReader, start: int, end: int) -> bytes:
    """Serialise pages ``start``..``end`` (0-based, half-open) as a new PDF."""
    writer = pypdf.PdfWriter()
    for index in range(start, end):
        writer.add_page(reader.pages[index])
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def _standalone_page_sizes(reader: pypdf.PdfReader) -> list[int]:
    """Approximate each page's serialised byte size.

    Summing standalone page sizes over-estimates a multi-page part (shared
    objects are duplicated), which is the safe direction: a part may be a
    little smaller than the ceiling, never larger.
    """
    return [
        len(_slice_pdf_pages(reader, index, index + 1))
        for index in range(len(reader.pages))
    ]


def split_pdf_for_conversion(
    pdf_bytes: bytes,
    *,
    max_pages: int | None = None,
    max_bytes: int | None = None,
) -> list[tuple[int, int, bytes]]:
    """Split a PDF into parts that fit one Gemini request.

    Returns ``(first_page, last_page, part_bytes)`` triples with **1-based,
    inclusive** page numbers. A part never exceeds ``max_pages`` or
    ``max_bytes``; a single page larger than ``max_bytes`` is kept whole
    because a page cannot be cut without corrupting its content.

    The function is pure (no network, no config side effects) so it can be
    unit-tested and reused by the dataset import script.
    """
    reader = pypdf.PdfReader(io.BytesIO(pdf_bytes))
    page_limit = max(
        1,
        int(max_pages if max_pages is not None else config.CONVERT_PART_MAX_PAGES),
    )
    byte_limit = max(
        1,
        int(max_bytes if max_bytes is not None else config.CONVERT_PART_MAX_MB * 1024 * 1024),
    )
    page_sizes = _standalone_page_sizes(reader)

    parts: list[tuple[int, int, bytes]] = []
    total = len(reader.pages)
    start = 0
    while start < total:
        end = start
        size = 0
        while end < total and (end - start) < page_limit:
            candidate = size + page_sizes[end]
            if end > start and candidate > byte_limit:
                break
            size = candidate
            end += 1
        parts.append((start + 1, end, _slice_pdf_pages(reader, start, end)))
        start = end
    return parts


async def _call_once(pdf_bytes: bytes, prompt: str, deadline: float):
    """One attempt against Gemini, bounded by the remaining budget."""
    timeout = min(float(config.GEMINI_TIMEOUT_SECONDS), _remaining(deadline))
    client = _get_client()

    try:
        return await asyncio.wait_for(
            client.aio.models.generate_content(
                model=config.GEMINI_MODEL,
                contents=[
                    types.Part.from_bytes(data=pdf_bytes, mime_type=PDF_MIME_TYPE),
                    prompt,
                ],
            ),
            timeout=timeout,
        )
    except asyncio.TimeoutError as exc:
        raise HTTPException(
            status_code=504,
            detail="پردازش در سرویس هوش مصنوعی بیش از حد مجاز طول کشید.",
        ) from exc
    except _GENAI_API_ERROR as exc:
        raise _translate(exc) from exc
    except HTTPException:
        raise
    except (TimeoutError, ConnectionError, OSError) as exc:
        # Transport-level failures: the proxy being unreachable or slow, or DNS
        # refusing to resolve. A stopped proxy is treated as a Gemini error.
        raise HTTPException(
            status_code=502,
            detail=(
                "ارتباط با سرویس تبدیل (Gemini) برقرار نشد. لطفاً فعال بودن "
                "پروکسی/اتصال شبکه را بررسی کنید."
            ),
        ) from exc
    except Exception as exc:  # noqa: BLE001 - any other SDK failure
        raise HTTPException(
            status_code=502,
            detail="سرویس تبدیل (Gemini) خطای پیشبینینشده بازگرداند.",
        ) from exc


def _translate(exc: genai_errors.APIError) -> HTTPException:
    """Map a Gemini API error onto the project's Persian error contract."""
    code = getattr(exc, "code", None)

    if code == 504:
        return HTTPException(
            status_code=504,
            detail="پردازش در سرویس هوش مصنوعی بیش از حد مجاز طول کشید.",
        )

    if code == 429:
        reported = _reported_retry_delay(exc)
        wait = reported if reported is not None else DEFAULT_RETRY_DELAY_SECONDS
        return HTTPException(
            status_code=429,
            detail=(
                "ظرفیت سرویس تبدیل در حال حاضر تکمیل است. "
                "لطفاً کمی بعد دوباره تلاش کنید."
            ),
            headers={"Retry-After": str(max(1, math.ceil(wait)))},
        )

    if code == 400:
        return HTTPException(
            status_code=400,
            detail="درخواست تبدیل نامعتبر است؛ لطفاً از سالم بودن فایل مطمئن شوید.",
        )

    return HTTPException(
        status_code=502,
        detail="سرویس تبدیل (Gemini) خطا بازگرداند. لطفاً دوباره تلاش کنید.",
    )


def _extract_markdown(response) -> str:
    """Pull the Markdown out of the response."""
    markdown = getattr(response, "text", None)
    if not markdown:
        raise HTTPException(
            status_code=502,
            detail="سرویس هوش مصنوعی پاسخ خالی بازگرداند.",
        )
    return markdown


def _total_tokens(response) -> int | None:
    """Total tokens reported for the call, for the rate limiter."""
    usage = getattr(response, "usage_metadata", None)
    if usage is None:
        return None
    total = getattr(usage, "total_token_count", None)
    if total:
        return int(total)
    prompt = getattr(usage, "prompt_token_count", 0) or 0
    candidates = getattr(usage, "candidates_token_count", 0) or 0
    return int(prompt) + int(candidates) or None


async def _convert_part(
    pdf_bytes: bytes, page_count: int, prompt: str
) -> str:
    """Convert one part with the existing retry/rate-limit policy."""
    deadline = time.monotonic() + (
        CLIENT_TIMEOUT_SECONDS - RESPONSE_MARGIN_SECONDS
    )
    token_estimate = estimate_tokens(page_count)

    last_error: HTTPException | None = None

    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            reservation = await gemini_rate_limiter.acquire(
                token_cost=token_estimate,
                max_wait_seconds=_remaining(deadline),
            )
        except Exception as exc:  # RateLimitExceeded
            retry_after = getattr(exc, "retry_after", None)
            raise HTTPException(
                status_code=429,
                detail=(
                    "ظرفیت سرویس تبدیل در حال حاضر تکمیل است. "
                    "لطفاً کمی بعد دوباره تلاش کنید."
                ),
                headers={"Retry-After": str(retry_after)} if retry_after else None,
            ) from exc

        try:
            logger.info("Gemini conversion started (attempt %d)", attempt)
            response = await _call_once(pdf_bytes, prompt, deadline)
        except HTTPException as exc:
            last_error = exc
            # An attempt that failed cost no tokens.
            await gemini_rate_limiter.reconcile(reservation, 0)

            retryable = exc.status_code in (429, 502, 504) and attempt < MAX_ATTEMPTS
            if not retryable:
                raise

            delay = DEFAULT_RETRY_DELAY_SECONDS
            # A 429 carries its own Retry-After.
            retry_after_header = (exc.headers or {}).get("Retry-After")
            if retry_after_header:
                try:
                    delay = int(float(retry_after_header))
                except (TypeError, ValueError):
                    delay = DEFAULT_RETRY_DELAY_SECONDS

            if delay > _remaining(deadline):
                raise
            logger.warning(
                "Gemini attempt %d/%d failed (%s); retrying in %ds",
                attempt,
                MAX_ATTEMPTS,
                exc.detail,
                delay,
            )
            await asyncio.sleep(delay)
            continue

        await gemini_rate_limiter.reconcile(reservation, _total_tokens(response))
        logger.info("Gemini conversion response received")
        return _extract_markdown(response)

    raise last_error or HTTPException(
        status_code=502, detail="سرویس تبدیل (Gemini) در دسترس نیست."
    )


async def convert_pdf_to_markdown_gemini(
    pdf_bytes: bytes, original_filename: str | None = None
) -> Dict[str, Any]:
    """Convert raw PDF bytes to Markdown using Gemini.

    Documents that fit one inline request are converted in a single call.
    Larger ones are split by page and converted part by part; the returned
    Markdown fragments are concatenated in page order, so the caller still
    receives one document.

    Returns a dict shaped like the local converter's result — ``markdown`` and
    ``page_count`` at minimum — so the ingestion service can consume it
    uniformly::

        {"markdown": str, "page_count": int, "char_count": int, "parts": int}

    Raises:
        HTTPException: with the matching status and a Persian ``detail`` for
            every failure mode (413 oversize, 400 invalid, 429 capacity,
            502 upstream, 504 timeout, 503 missing key).
    """
    page_count = validate_pdf(pdf_bytes, original_filename)
    parts = split_pdf_for_conversion(pdf_bytes)

    if len(parts) == 1:
        markdown = await _convert_part(pdf_bytes, page_count, MARKDOWN_PROMPT)
    else:
        logger.info(
            "Splitting %s into %d parts for Gemini (%d pages, %.1fMB)",
            original_filename or "PDF",
            len(parts),
            page_count,
            len(pdf_bytes) / (1024 * 1024),
        )
        converted: list[str] = []
        for index, (first, last, part_bytes) in enumerate(parts, 1):
            logger.info(
                "Gemini conversion part %d/%d (pages %d-%d)",
                index,
                len(parts),
                first,
                last,
            )
            prompt = MARKDOWN_PROMPT + _PART_NOTE.format(
                first=first, last=last, index=index, total=len(parts)
            )
            part_markdown = await _convert_part(
                part_bytes, last - first + 1, prompt
            )
            if part_markdown.strip():
                converted.append(part_markdown.strip())
        markdown = "\n\n".join(converted)

    return {
        "markdown": markdown,
        "page_count": page_count,
        "char_count": len(markdown),
        "parts": len(parts),
    }
