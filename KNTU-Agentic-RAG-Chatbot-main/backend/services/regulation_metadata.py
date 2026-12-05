"""Regulation metadata (year / approval date / title) extraction and front-matter helpers.

The regulation year is a first-class piece of evidence: answers must be able to
say *which* regulation and *which* year they are based on.  The metadata lives
in the Markdown YAML front-matter so it survives every existing layer:

    approved.md front-matter
        -> RAG engine ``PersianMarkdownParser`` (already reads front-matter)
        -> chunk metadata
        -> ChromaDB
        -> source cards + generation prompt

Extraction is deliberately deterministic and advisory: it proposes candidates
(with the source line as evidence), and the education officer confirms or edits
them in the ingestion review step.  Nothing here blocks publishing.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

import yaml

from fastapi import HTTPException

#: Front-matter keys this module owns, in display/storage order.
REGULATION_META_KEYS: Tuple[str, ...] = (
    "regulation_title",
    "regulation_key",
    "regulation_year",
    "approval_date",
    "issued_by",
    "is_current",
    "calendar",
    "source_filename",
)

#: Jalali years accepted for a regulation.  Older years exist (e.g. 1307 is the
#: university's founding year and must never be mistaken for a regulation year),
#: so extraction also scores the *context* of every date.
MIN_REGULATION_YEAR = 1300
MAX_REGULATION_YEAR = 1500

_FRONTMATTER_RE = re.compile(r"\A---\s*\n(.*?)\n---\s*\n?", re.DOTALL)

_DATE_RE = re.compile(
    r"(?<![\d۰-۹٠-٩])"
    r"([0-9۰-۹٠-٩]{4})\s*[/\-.]\s*([0-9۰-۹٠-٩]{1,2})\s*[/\-.]\s*([0-9۰-۹٠-٩]{1,2})"
    r"(?![\d۰-۹٠-٩])"
)

_YEAR_RE = re.compile(r"(?<![\d۰-۹٠-٩])(1[34][0-9۰-۹٠-٩]{2})(?![\d۰-۹٠-٩])")

_APPROVAL_WORDS = (
    "به تصویب",
    "تصویب رسید",
    "مصوب",
    "ابلاغ",
    "لازم الاجرا",
    "لازم‌الاجرا",
)
_DATE_CONTEXT_WORDS = ("مورخ", "تاریخ", "جلسه", "شماره")
_TITLE_KEYWORDS = ("آیین‌نامه", "آیین نامه", "دستورالعمل", "مقررات", "شیوه‌نامه", "شیوه نامه")

_DIGIT_MAP = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
_FA_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")


def normalize_digits(text: str) -> str:
    """Convert Persian/Arabic-Indic digits to ASCII digits."""
    return (text or "").translate(_DIGIT_MAP)


def to_persian_digits(value: Any) -> str:
    return str(value).translate(_FA_DIGITS)


def _to_int(value: Any) -> Optional[int]:
    if value is None or isinstance(value, bool):
        return None
    digits = normalize_digits(str(value)).strip()
    return int(digits) if digits.isdigit() else None


def _clean_text(text: Any) -> str:
    return " ".join(str(text or "").split()).strip()


def _normalise_key(title: str) -> str:
    text = _clean_text(title)
    text = text.replace("ي", "ی").replace("ك", "ک")
    text = re.sub(r"[\u200c\u200f\u200e]", " ", text)
    text = re.sub(r"[«»\"'“”]", "", text)
    text = re.sub(r"[^\w\s\u0600-\u06FF]", " ", text)
    return " ".join(text.split())


# ---------------------------------------------------------------------------
# Front-matter parsing
# ---------------------------------------------------------------------------


def split_frontmatter(markdown: str) -> Tuple[Dict[str, Any], str]:
    """Return ``(metadata, body)``; missing/invalid front-matter yields ``{}``."""
    match = _FRONTMATTER_RE.match(markdown or "")
    if not match:
        return {}, (markdown or "")
    try:
        data = yaml.safe_load(match.group(1))
    except yaml.YAMLError:
        return {}, markdown
    if not isinstance(data, dict):
        return {}, markdown
    return data, markdown[match.end() :]


def parse_frontmatter(markdown: str) -> Dict[str, Any]:
    data, _body = split_frontmatter(markdown)
    return coerce_metadata(data)


def coerce_metadata(raw: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Normalise a metadata mapping into the canonical typed shape."""
    data = dict(raw or {})
    year = _to_int(data.get("regulation_year"))
    date = _normalise_date(data.get("approval_date"))

    # The date is the stronger fact: if both are present, its year wins.
    if date:
        date_year = _to_int(date.split("/", 1)[0])
        if date_year is not None and MIN_REGULATION_YEAR <= date_year <= MAX_REGULATION_YEAR:
            year = date_year

    title = _clean_text(data.get("regulation_title"))
    key = _clean_text(data.get("regulation_key")) or _normalise_key(title)
    issued_by = _clean_text(data.get("issued_by"))

    return {
        "regulation_title": title or None,
        "regulation_key": key or None,
        "regulation_year": year if year and MIN_REGULATION_YEAR <= year <= MAX_REGULATION_YEAR else None,
        "approval_date": date,
        "issued_by": issued_by or None,
        "is_current": bool(data.get("is_current", True)),
        "calendar": _clean_text(data.get("calendar")) or "jalali",
        "source_filename": _clean_text(data.get("source_filename")) or None,
    }


def _normalise_date(value: Any) -> Optional[str]:
    raw = normalize_digits(str(value or "")).strip()
    if not raw:
        return None
    match = _DATE_RE.fullmatch(raw)
    if not match:
        # Also accept the date inside a longer string (e.g. a candidate label).
        found = _DATE_RE.search(raw)
        if not found:
            return None
        match = found
    year, month, day = (int(part) for part in match.groups())
    if not (MIN_REGULATION_YEAR <= year <= MAX_REGULATION_YEAR):
        return None
    if not (1 <= month <= 12 and 1 <= day <= 31):
        return None
    return f"{year:04d}/{month:02d}/{day:02d}"


def render_frontmatter(metadata: Dict[str, Any]) -> str:
    """Render the canonical keys as a YAML front-matter block.

    Unknown keys already present in an existing block are preserved (they may
    carry provenance such as ``title``/``converted_by`` from an older upload).
    """
    clean = coerce_metadata(metadata)
    payload = {
        key: clean[key]
        for key in REGULATION_META_KEYS
        if clean.get(key) not in (None, "")
    }
    for key, value in (metadata or {}).items():
        if key not in payload and key not in REGULATION_META_KEYS and value not in (None, ""):
            payload[key] = value
    if not payload:
        return ""
    yaml_text = yaml.safe_dump(
        payload,
        allow_unicode=True,
        sort_keys=False,
        default_flow_style=False,
    )
    return "---\n" + yaml_text + "---\n\n"


def upsert_frontmatter(markdown: str, metadata: Dict[str, Any]) -> str:
    """Replace (or add) the front-matter block while preserving the body.

    Existing keys not owned by this module are carried forward; canonical keys
    are overwritten with the supplied values.
    """
    existing, body = split_frontmatter(markdown)
    canonical = coerce_metadata(metadata)
    # Unknown provenance keys survive; canonical keys are exactly what the
    # caller supplied (so clearing a field actually removes it).
    merged: Dict[str, Any] = {
        key: value
        for key, value in existing.items()
        if key not in REGULATION_META_KEYS
    }
    for key, value in canonical.items():
        if value not in (None, ""):
            merged[key] = value
    block = render_frontmatter(merged)
    body = (body or "").lstrip("\n")
    return f"{block}{body}" if block else body


# ---------------------------------------------------------------------------
# Candidate extraction
# ---------------------------------------------------------------------------


def _line_excerpt(line: str, limit: int = 180) -> str:
    text = _clean_text(line)
    return text if len(text) <= limit else text[:limit] + "…"


def _extract_title(lines: List[str], fallback: str) -> List[Dict[str, Any]]:
    """Propose human-readable regulation titles from the document header."""
    candidates: List[Dict[str, Any]] = []
    seen = set()

    def add(title: str, score: int, line_no: int, reason: str) -> None:
        title = _clean_text(title).strip(" :؛،.-")
        if not title or len(title) < 6 or len(title) > 220:
            return
        key = _normalise_key(title)
        if not key or key in seen:
            return
        seen.add(key)
        candidates.append(
            {
                "title": title,
                "score": score,
                "line": line_no,
                "reason": reason,
            }
        )

    # A quoted title in a cover letter is often the most precise form.
    for line_no, line in enumerate(lines[:40], start=1):
        for match in re.finditer(r"[«\"“]([^»\"”]{6,220})[»\"”]", line):
            quoted = match.group(1)
            if any(word in quoted for word in _TITLE_KEYWORDS):
                add(quoted, 5, line_no, "عنوان داخل گیومه")

    # Otherwise a header line that names the document type.
    for line_no, line in enumerate(lines[:25], start=1):
        stripped = _clean_text(line).strip("#*- ")
        if any(word in stripped for word in _TITLE_KEYWORDS):
            add(stripped, 4 if line_no <= 12 else 2, line_no, "سرخط سند")

    # Last resort: the first substantial non-heading line, skipping letterhead
    # boilerplate that is never a regulation title.
    _generic_prefixes = (
        "بسمه",
        "جمهوری",
        "صفحه",
        "دانشگاه",
        "وزارت",
        "تاسیس",
        "تأسیس",
        "هدف از",
        "این ",
        "ماده ",
        "تبصره ",
    )
    for line_no, line in enumerate(lines[:12], start=1):
        stripped = _clean_text(line).strip("#*- ")
        if (
            8 <= len(stripped) <= 180
            and not stripped.startswith(_generic_prefixes)
        ):
            add(stripped, 1, line_no, "نخستین خط سند")

    if not candidates:
        stem = Path(fallback or "").stem.replace("_", " ").strip()
        if stem:
            add(stem, 0, 0, "نام فایل")

    candidates.sort(key=lambda c: (-c["score"], c["line"]))
    return candidates[:6]


def _extract_dates(lines: List[str]) -> List[Dict[str, Any]]:
    by_date: Dict[str, Dict[str, Any]] = {}

    for line_no, line in enumerate(lines, start=1):
        for match in _DATE_RE.finditer(line):
            year, month, day = (int(part) for part in match.groups())
            if not (MIN_REGULATION_YEAR <= year <= MAX_REGULATION_YEAR):
                continue
            if not (1 <= month <= 12 and 1 <= day <= 31):
                continue
            date = f"{year:04d}/{month:02d}/{day:02d}"

            score = 1
            reasons: List[str] = []
            if any(word in line for word in _APPROVAL_WORDS):
                score += 5
                reasons.append("عبارت تصویب/ابلاغ")
            if any(word in line for word in _DATE_CONTEXT_WORDS):
                score += 2
                reasons.append("عبارت تاریخ/مورخ/جلسه")
            if line_no <= 20 and "تاریخ" in line:
                score += 1
                reasons.append("تاریخ سرصفحه")
            if "تاسیس" in line or "تأسیس" in line or "ورودی" in line:
                score -= 5
                reasons.append("سال تاسیس/ورودی (نامرتبط)")
            if "به تصویب رسید" in line or "به تصویب نهایی رسید" in line:
                score += 1
                reasons.append("تصویب صریح")
            if "به تصویب نهایی" in line or "تصویب نهایی" in line:
                # An addendum's own final approval supersedes the base act's.
                score += 3
                reasons.append("تصویب نهایی")
            elif "این الحاقیه" in line:
                score += 1
                reasons.append("الحاقیه")

            # Tie-break inside a line that mentions several dates: the date
            # actually attached to «به تصویب» is the approval date, while a
            # later «مصوب مورخه …» is usually a reference to the base act.
            around = line[max(0, match.start() - 30) : match.end() + 45]
            if "به تصویب" in around:
                score += 2
                reasons.append("نزدیک عبارت تصویب")

            existing = by_date.get(date)
            if existing is None or score > existing["score"]:
                by_date[date] = {
                    "date": date,
                    "year": year,
                    "score": score,
                    "line": line_no,
                    "reason": "، ".join(reasons) or "تاریخ موجود در متن",
                    "excerpt": _line_excerpt(line),
                }

    return sorted(by_date.values(), key=lambda c: (-c["score"], c["line"]))


def _extract_years(lines: List[str]) -> List[Dict[str, Any]]:
    by_year: Dict[int, Dict[str, Any]] = {}
    patterns = (
        re.compile(r"(?:سال|مصوب|مصوبه|ابلاغ|ابلاغیه|بازنگری|اصلاحیه)[^\n]{0,30}?([0-9۰-۹٠-٩]{4})"),
        re.compile(r"([0-9۰-۹٠-٩]{4})[^\n]{0,20}?(?:مصوب|ابلاغ|بازنگری|اصلاحیه)"),
    )
    for line_no, line in enumerate(lines, start=1):
        for pattern in patterns:
            for match in pattern.finditer(line):
                year = int(match.group(1))
                if not (MIN_REGULATION_YEAR <= year <= MAX_REGULATION_YEAR):
                    continue
                if "تاسیس" in line or "تأسیس" in line or "ورودی" in line:
                    continue
                existing = by_year.get(year)
                if existing is None:
                    by_year[year] = {
                        "year": year,
                        "score": 2,
                        "line": line_no,
                        "reason": "سال ذکرشده در متن",
                        "excerpt": _line_excerpt(line),
                    }
    return sorted(by_year.values(), key=lambda c: (-c["score"], c["line"]))


def _extract_issuer(lines: List[str], best_date: Optional[Dict[str, Any]]) -> Optional[str]:
    if not best_date:
        return None
    index = best_date["line"] - 1
    # PDF-to-Markdown often wraps the approval sentence across lines, so check
    # the neighbouring lines too (previous first: the sentence starts there).
    candidate_indexes = [index, index - 1, index + 1]
    for pos in candidate_indexes:
        if pos < 0 or pos >= len(lines):
            continue
        line = lines[pos]
        match = re.search(r"(شورای[^\n،؛.]{2,120})", line)
        if match:
            raw = match.group(1)
            # Cut at the first administrative continuation, so the issuer is
            # «شورای آموزشی دانشگاه» rather than the rest of the sentence.
            raw = re.split(
                r"\s+(?:به شماره|با شماره|مورخ|مورخه|در تاریخ|به تصویب|و از تاریخ|برای|پیوست|در وزارت)\b",
                raw,
                maxsplit=1,
            )[0]
            issuer = _clean_text(raw).strip(" :؛،.-")
            if issuer:
                return issuer
        match = re.search(
            r"(?:در جلسه|توسط|از سوی)\s+(.{3,80}?)\s+(?:به|مورخ|در تاریخ|با شماره)",
            line,
        )
        if match:
            return _clean_text(match.group(1))
    return None


def extract_candidates(markdown: str, fallback_filename: str = "") -> Dict[str, Any]:
    """Extract advisory metadata candidates with their evidence.

    Returns::

        {
          "suggested": {regulation_title, regulation_key, regulation_year,
                        approval_date, issued_by},
          "title_candidates": [...],
          "date_candidates": [...],
          "year_candidates": [...],
        }

    The officer confirms or edits these.  No candidate is ever treated as a
    hard fact by itself.
    """
    _frontmatter, body = split_frontmatter(markdown or "")
    lines = body.splitlines()

    title_candidates = _extract_title(lines, fallback_filename)
    date_candidates = _extract_dates(lines)
    year_candidates = _extract_years(lines)

    best_title = title_candidates[0]["title"] if title_candidates else None
    # Prefer a date that actually looks like an approval date; a plain header
    # date is still better than nothing.
    best_date = date_candidates[0] if date_candidates else None
    best_year = best_date["year"] if best_date else (
        year_candidates[0]["year"] if year_candidates else None
    )

    suggested = coerce_metadata(
        {
            "regulation_title": best_title,
            "regulation_key": _normalise_key(best_title or ""),
            "regulation_year": best_year,
            "approval_date": best_date["date"] if best_date else None,
            "issued_by": _extract_issuer(lines, best_date),
            "is_current": True,
            "source_filename": fallback_filename,
        }
    )
    return {
        "suggested": suggested,
        "title_candidates": title_candidates,
        "date_candidates": date_candidates,
        "year_candidates": year_candidates,
    }


# ---------------------------------------------------------------------------
# Validation + model helpers
# ---------------------------------------------------------------------------


def validate_metadata(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Validate/normalise an officer-submitted metadata payload."""
    # Reject an out-of-range explicit year before coercion silently drops it.
    raw_year = _to_int((payload or {}).get("regulation_year"))
    if raw_year is not None and not (MIN_REGULATION_YEAR <= raw_year <= MAX_REGULATION_YEAR):
        raise HTTPException(
            status_code=400,
            detail=f"سال تصویب باید بین {MIN_REGULATION_YEAR} و {MAX_REGULATION_YEAR} باشد",
        )

    data = coerce_metadata(payload)

    title = data.get("regulation_title")
    if title and len(title) > 512:
        raise HTTPException(status_code=400, detail="عنوان آیین‌نامه طولانی‌تر از حد مجاز است")

    year = data.get("regulation_year")
    if year is not None and not (MIN_REGULATION_YEAR <= year <= MAX_REGULATION_YEAR):
        raise HTTPException(
            status_code=400,
            detail=f"سال تصویب باید بین {MIN_REGULATION_YEAR} و {MAX_REGULATION_YEAR} باشد",
        )

    raw_date = str((payload or {}).get("approval_date") or "").strip()
    if raw_date and not data.get("approval_date"):
        raise HTTPException(
            status_code=400,
            detail="تاریخ تصویب معتبر نیست؛ قالب درست مثل ۱۳۹۲/۱۰/۰۹ است",
        )
    if data.get("approval_date"):
        date_year = int(data["approval_date"][:4])
        if raw_year is not None and raw_year != date_year:
            raise HTTPException(
                status_code=400,
                detail="سال تصویب با سالِ تاریخ تصویب هم‌خوانی ندارد؛ یکی را اصلاح کنید",
            )
        if year is None:
            data["regulation_year"] = date_year

    if data.get("issued_by") and len(data["issued_by"]) > 256:
        raise HTTPException(status_code=400, detail="نام مرجع تصویب طولانی‌تر از حد مجاز است")
    return data


def metadata_from_object(obj: Any) -> Dict[str, Any]:
    """Read the canonical metadata columns off an ORM document/job object."""
    return coerce_metadata(
        {
            "regulation_title": getattr(obj, "regulation_title", None),
            "regulation_key": getattr(obj, "regulation_key", None),
            "regulation_year": getattr(obj, "regulation_year", None),
            "approval_date": getattr(obj, "approval_date", None),
            "issued_by": getattr(obj, "issued_by", None),
            "is_current": getattr(obj, "is_current", True),
            "calendar": "jalali",
        }
    )


def apply_metadata_to_object(obj: Any, metadata: Dict[str, Any]) -> None:
    data = coerce_metadata(metadata)
    obj.regulation_title = data.get("regulation_title")
    obj.regulation_key = data.get("regulation_key")
    obj.regulation_year = data.get("regulation_year")
    obj.approval_date = data.get("approval_date")
    obj.issued_by = data.get("issued_by")
    obj.is_current = bool(data.get("is_current", True))


def has_meaningful_metadata(metadata: Dict[str, Any]) -> bool:
    data = coerce_metadata(metadata)
    return bool(data.get("regulation_title") or data.get("regulation_year") or data.get("approval_date"))


def display_title(metadata: Dict[str, Any], fallback: str = "") -> str:
    data = coerce_metadata(metadata)
    title = data.get("regulation_title")
    if title:
        return title
    return Path(fallback or "").stem.replace("_", " ").strip() or (fallback or "سند")


def engine_document_name(metadata: Dict[str, Any], fallback: str = "") -> str:
    """Human-readable name sent to the RAG engine / shown on source cards."""
    data = coerce_metadata(metadata)
    title = display_title(data, fallback)
    year = data.get("regulation_year")
    return f"{title} (مصوب {to_persian_digits(year)})" if year else title


def metadata_warning(metadata: Dict[str, Any], confirmed: bool) -> Optional[str]:
    data = coerce_metadata(metadata)
    if not data.get("regulation_year"):
        return "سال تصویب این آیین‌نامه مشخص نشده است؛ پاسخ‌ها بدون ذکر سال ارائه می‌شوند."
    if not confirmed:
        return "این شناسنامه به‌صورت خودکار استخراج شده و هنوز توسط مسئول آموزش تأیید نشده است."
    return None


def iter_known_keys(mapping: Dict[str, Any]) -> Iterable[Tuple[str, Any]]:
    for key in REGULATION_META_KEYS:
        if key in mapping:
            yield key, mapping[key]
