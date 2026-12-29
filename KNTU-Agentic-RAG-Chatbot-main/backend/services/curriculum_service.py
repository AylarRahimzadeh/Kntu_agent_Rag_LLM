# -*- coding: utf-8 -*-
"""Deterministic curriculum-table expansion for list/enumeration questions.

The frozen corpus stores curriculum tables as one atomic chunk per course cell
(``table_row``).  The policy prompt only receives ``rerank_top_k`` chunks, so a
question such as «دروس تخصصی الزامی گرایش الکترونیک چیست؟» could never see the
whole group.  This service builds a compact, complete group listing directly
from the frozen ``chunks_table.jsonl`` (read-only, cached by mtime) and adds it
as one synthetic evidence source.  No index/corpus rebuild is required and the
canonical 4,040-chunk count stays untouched.
"""
from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

import config

logger = logging.getLogger(__name__)

CURRICULUM_PREFIXES = ("bachelor-curriculum-", "master-curriculum-")
_MAX_LISTING_CHARS = 5500

GROUP_SHARED = "تخصصی الزامی — مشترک"
GROUP_PACKAGE = "تخصصی الزامی — مختص بسته"
GROUP_REQUIRED = "تخصصی الزامی"
GROUP_ELECTIVE = "تخصصی اختیاری"
GROUP_GENERAL = "دروس عمومی"
GROUP_BASIC = "دروس پایه"
GROUP_SKILL = "دروس مهارتی-اشتغال‌پذیری"
GROUP_PROJECT = "پروژه"
GROUP_COMPENSATORY = "دروس جبرانی"

_GROUP_LABELS = {
    GROUP_SHARED: "دروس تخصصی الزامی (دروس مشترک بین همه بسته‌های تخصصی)",
    GROUP_PACKAGE: "دروس تخصصی الزامی (مختص هر بسته تخصصی)",
    GROUP_REQUIRED: "دروس تخصصی الزامی",
    GROUP_ELECTIVE: "دروس تخصصی اختیاری",
    GROUP_GENERAL: "دروس عمومی",
    GROUP_BASIC: "دروس پایه",
    GROUP_SKILL: "دروس مهارتی-اشتغال‌پذیری",
    GROUP_PROJECT: "پروژه",
    GROUP_COMPENSATORY: "دروس جبرانی",
}

_TRANSLATE = str.maketrans(
    {
        "ي": "ی",
        "ى": "ی",
        "ك": "ک",
        "ۀ": "ه",
        "ة": "ه",
        "۰": "0",
        "۱": "1",
        "۲": "2",
        "۳": "3",
        "۴": "4",
        "۵": "5",
        "۶": "6",
        "۷": "7",
        "۸": "8",
        "۹": "9",
        "٠": "0",
        "١": "1",
        "٢": "2",
        "٣": "3",
        "٤": "4",
        "٥": "5",
        "٦": "6",
        "٧": "7",
        "٨": "8",
        "٩": "9",
    }
)
_DIGITS_RE = re.compile(r"\d+")
_ROW_ID_RE = re.compile(r":tbl(\d+):r(\d+)")
_CHUNK_TAIL_RE = re.compile(r":(?:c|g|s)(\d+)$")
_FA_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")

# Track → curriculum document. Order matters: the senior/master digital
# electronics title must win before the generic «الکترونیک» bachelor title.
_TRACK_DOC_PATTERNS: Tuple[Tuple[str, Tuple[str, ...]], ...] = (
    (
        "master-curriculum-007",
        (
            r"الکترونیک\s*دیجیتال",
            r"سیستم\s*های\s*الکترونیک\s*دیجیتال",
            r"سيستم\s*هاي\s*الكترونيك\s*ديجيتال",
        ),
    ),
    ("bachelor-curriculum-005", (r"بیوالکتریک",)),
    ("bachelor-curriculum-006", (r"سیستم\s*های\s*دیجیتال",)),
    ("bachelor-curriculum-007", (r"گرایش\s*قدرت", r"قدرت")),
    ("bachelor-curriculum-008", (r"مخابرات",)),
    ("bachelor-curriculum-009", (r"کنترل",)),
    ("bachelor-curriculum-004", (r"الکترونیک",)),
)

_LIST_CUE_RE = re.compile(
    r"(?:جدول|فهرست|لیست|برنامه\s*درسی|برنامه\s*آموزشی|دروس|چه\s*درس|"
    r"چند\s*درس|جمع\s*واحد|تعداد\s*واحدهای|کل\s*واحد)"
)
_REFERENTIAL_RE = re.compile(
    r"(?<![\w])(?:این|آن|همان|همین|مگه|مگر|چرا|میگی|می‌گی|گفتی|"
    r"جواب|پاسخ|همچنین|ادامه|دیگه|دیگر)(?![\w])"
)

_CACHE: Dict[str, Any] = {"path": None, "mtime": None, "docs": {}}


def reset_cache() -> None:
    _CACHE.update({"path": None, "mtime": None, "docs": {}})


def _registry_path() -> Path:
    return Path(
        getattr(
            config,
            "DATASET_TABLE_CHUNKS",
            Path(getattr(config, "DATASET_DIR", "."))
            / "knowledge_table_v2"
            / "chunks_table.jsonl",
        )
    )


def normalize_text(value: Any) -> str:
    text = str(value or "").translate(_TRANSLATE)
    text = text.replace("\u200c", " ").replace("\u200d", " ")
    text = re.sub(r"[\u064B-\u065F\u0670]", "", text)
    return re.sub(r"\s+", " ", text).strip()


def _fa_digits(value: Any) -> str:
    return str(value or "").translate(_FA_DIGITS)


def _canonical_group(raw: Any) -> str:
    n = normalize_text(raw)
    if not n:
        return ""
    if "تخصصی" in n and "الزامی" in n:
        if "مشترک" in n:
            return GROUP_SHARED
        if "مختص" in n or "بسته" in n:
            return GROUP_PACKAGE
        return GROUP_REQUIRED
    if "تخصصی" in n and ("اختیاری" in n or "انتخابی" in n):
        return GROUP_ELECTIVE
    if "جبرانی" in n:
        return GROUP_COMPENSATORY
    if "عمومی" in n:
        return GROUP_GENERAL
    if "پایه" in n:
        return GROUP_BASIC
    if "مهارتی" in n or "اشتغال" in n:
        return GROUP_SKILL
    if "پروژه" in n:
        return GROUP_PROJECT
    return n.strip(" -")


def _parse_int(value: Any) -> Optional[int]:
    text = normalize_text(value)
    match = _DIGITS_RE.search(text)
    if not match:
        return None
    try:
        return int(match.group(0))
    except ValueError:
        return None


def _group_from_path(path: Any) -> Optional[str]:
    segments = [part.strip() for part in str(path or "").split(">") if part.strip()]
    for segment in segments[1:]:
        if segment.startswith("جدول:"):
            continue
        canonical = _canonical_group(segment)
        if canonical in _GROUP_LABELS:
            return canonical
        if any(
            key in normalize_text(segment)
            for key in (
                "دروس عمومی",
                "دروس پایه",
                "دروس تخصصی",
                "دروس مهارتی",
                "دروس جبرانی",
                "پروژه",
            )
        ):
            return canonical
    return None


def _chunk_order(chunk_id: str, fallback: int) -> Tuple[int, int, int, int]:
    match = _ROW_ID_RE.search(chunk_id or "")
    if match:
        tail = _CHUNK_TAIL_RE.search(chunk_id or "")
        return (
            int(match.group(1)),
            int(match.group(2)),
            int(tail.group(1)) if tail else 0,
            fallback,
        )
    return (999, 999, 0, fallback)


def _load_index() -> Dict[str, Dict[str, Any]]:
    path = _registry_path()
    try:
        mtime = path.stat().st_mtime_ns
    except OSError:
        return {}
    if (
        _CACHE["path"] == str(path)
        and _CACHE["mtime"] == mtime
        and _CACHE["docs"]
    ):
        return _CACHE["docs"]

    docs: Dict[str, Dict[str, Any]] = {}
    pending_rows: Dict[str, List[Tuple[Tuple[int, int, int, int], str, str, int]]] = {}
    sums: Dict[str, Dict[str, int]] = {}
    try:
        with path.open("r", encoding="utf-8") as handle:
            for idx, line in enumerate(handle):
                line = line.strip()
                if not line:
                    continue
                try:
                    chunk = json.loads(line)
                except ValueError:
                    continue
                doc_id = str(chunk.get("doc_id") or "")
                if not doc_id.startswith(CURRICULUM_PREFIXES):
                    continue
                doc = docs.get(doc_id)
                if doc is None:
                    title = str(chunk.get("title") or "").strip()
                    if not title:
                        path_head = str(chunk.get("hierarchy_path") or "").split(">")[0]
                        title = path_head.strip() or doc_id
                    doc = {
                        "doc_id": doc_id,
                        "title": title,
                        "meta": chunk,
                        "groups": {},
                        "group_order": [],
                        "sums": {},
                    }
                    docs[doc_id] = doc
                    pending_rows[doc_id] = []
                    sums[doc_id] = {}

                if str(chunk.get("chunk_kind") or "") != "table_row":
                    continue
                text = str(chunk.get("text") or "")
                if not text.strip():
                    continue

                lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
                first = lines[0] if lines else ""

                if first.startswith("جمع واحدها:"):
                    label = first.split(":", 1)[1].strip()
                    amount = None
                    for ln in lines[1:]:
                        if ln.startswith("مقدار:"):
                            amount = _parse_int(ln.split(":", 1)[1])
                            break
                    canonical = _canonical_group(label)
                    if canonical and amount is not None:
                        sums[doc_id][canonical] = amount
                    continue

                fields: Dict[str, str] = {}
                for ln in lines:
                    if ":" not in ln:
                        continue
                    key, value = ln.split(":", 1)
                    key = key.strip()
                    value = value.strip()
                    if key and value and key not in fields:
                        fields[key] = value

                name = fields.get("نام درس")
                group_raw = fields.get("گروه")
                if not name:
                    for key, value in fields.items():
                        norm_key = normalize_text(key)
                        if norm_key.startswith("دروس ") and value:
                            name = value
                            group_raw = group_raw or key
                            break
                if not name:
                    continue
                units = _parse_int(
                    fields.get("تعداد واحد") or fields.get("واحد") or ""
                )
                # Footnote/label rows (e.g. «گذراندن سه آزمایشگاه الزامی است»)
                # carry no unit count and must not enter the course list.
                if units is None:
                    continue
                canonical = _canonical_group(
                    group_raw or _group_from_path(chunk.get("hierarchy_path"))
                )
                if not canonical:
                    continue
                order = _chunk_order(str(chunk.get("chunk_id") or ""), idx)
                pending_rows[doc_id].append((order, canonical, name, units))

        for doc_id, doc in docs.items():
            rows_by_group: Dict[str, List[Tuple[str, int]]] = {}
            seen: Dict[str, set] = {}
            for _order, canonical, name, units in sorted(
                pending_rows.get(doc_id, []), key=lambda item: item[0]
            ):
                bucket = rows_by_group.setdefault(canonical, [])
                seen_bucket = seen.setdefault(canonical, set())
                key = normalize_text(name)
                if key in seen_bucket:
                    continue
                seen_bucket.add(key)
                bucket.append((name, units))
                if canonical not in doc["groups"]:
                    doc["groups"][canonical] = bucket
                    doc["group_order"].append(canonical)
            doc["sums"] = sums.get(doc_id, {})
    except OSError:
        return {}

    _CACHE.update({"path": str(path), "mtime": mtime, "docs": docs})
    return docs


def _detect_degree(text: str) -> Optional[str]:
    if "کارشناسی ارشد" in text or "ارشد" in text or "تحصیلات تکمیلی" in text:
        return "master"
    if "دکتری" in text or "دکترا" in text:
        return "doctorate"
    if "کارشناسی" in text:
        return "bachelor"
    return None


def _match_track_doc(text: str) -> Optional[str]:
    for doc_id, patterns in _TRACK_DOC_PATTERNS:
        if any(re.search(pattern, text) for pattern in patterns):
            return doc_id
    return None


def _doc_matches_degree(
    doc_id: str, degree: Optional[str], docs: Dict[str, Dict[str, Any]]
) -> bool:
    if not degree:
        return True
    doc = docs.get(doc_id)
    if not doc:
        return False
    degrees = doc["meta"].get("degree") or []
    if isinstance(degrees, str):
        degrees = [degrees]
    return degree in degrees


def detect_groups(text: Any) -> List[str]:
    """Canonical group keys mentioned by a curriculum-list question."""
    n = normalize_text(text)
    if not n:
        return []
    if "الزامی" in n and ("تخصصی" in n or "دروس" in n):
        if "مشترک" in n:
            return [GROUP_SHARED]
        if "مختص" in n or "بسته" in n:
            return [GROUP_PACKAGE]
        return [GROUP_SHARED, GROUP_PACKAGE, GROUP_REQUIRED]
    if "اختیاری" in n and ("تخصصی" in n or "دروس" in n):
        return [GROUP_ELECTIVE]
    if "جبرانی" in n:
        return [GROUP_COMPENSATORY]
    if "تخصصی" in n and "دروس" in n:
        return [GROUP_SHARED, GROUP_PACKAGE, GROUP_REQUIRED, GROUP_ELECTIVE]
    if "عمومی" in n and any(
        cue in n for cue in ("دروس", "جدول", "فهرست", "لیست", "واحد")
    ):
        return [GROUP_GENERAL]
    if "پایه" in n and any(cue in n for cue in ("دروس", "جدول", "فهرست", "لیست")):
        return [GROUP_BASIC]
    if "مهارتی" in n or "اشتغال پذیری" in n:
        return [GROUP_SKILL]
    if "پروژه" in n and any(cue in n for cue in ("دروس", "جدول", "فهرست", "لیست")):
        return [GROUP_PROJECT]
    return []


def _is_list_query(text: str) -> bool:
    return bool(_LIST_CUE_RE.search(text or ""))


def _looks_short_or_referential(question: str) -> bool:
    text = normalize_text(question)
    if not text:
        return False
    if len(text.split()) <= 4:
        return True
    return bool(_REFERENTIAL_RE.search(text))


def _recent_user_context(history: Optional[Sequence[Any]], limit: int = 2) -> str:
    recent: List[str] = []
    for message in reversed(list(history or [])):
        if not isinstance(message, dict):
            continue
        if message.get("role") != "user":
            continue
        content = normalize_text(message.get("content") or "")
        if content:
            recent.append(content)
        if len(recent) >= limit:
            break
    recent.reverse()
    return " ".join(recent)


def analyze_query(
    question: Any,
    history: Optional[Sequence[Any]] = None,
    sources: Optional[Sequence[Any]] = None,
    docs: Optional[Dict[str, Dict[str, Any]]] = None,
) -> Optional[Dict[str, Any]]:
    """Resolve the target curriculum document and requested group keys.

    History is used only for short/referential continuations (e.g.
    «گرایش کنترل» or «تخصصی الزامی»), so standalone questions cannot inherit
    an unrelated degree/track from earlier turns.
    """
    if docs is None:
        docs = _load_index()
    if not docs:
        return None

    own = normalize_text(question)
    if not own:
        return None

    context = own
    if history and _looks_short_or_referential(own):
        recent = _recent_user_context(history)
        if recent:
            context = recent + " " + own

    groups = detect_groups(own)
    if not groups and context != own:
        groups = detect_groups(context)
    list_query = _is_list_query(own) or (
        context != own and _is_list_query(context)
    )
    if not groups and not list_query:
        return None
    if not list_query and not groups:
        return None

    degree = _detect_degree(own)
    track_doc = _match_track_doc(own)
    if context != own and not (degree and track_doc):
        degree = degree or _detect_degree(context)
        track_doc = track_doc or _match_track_doc(context)

    doc_id: Optional[str] = None
    if track_doc:
        if degree and not _doc_matches_degree(track_doc, degree, docs):
            return None
        doc_id = track_doc
    else:
        candidates: List[str] = []
        for source in sources or []:
            if not isinstance(source, dict):
                continue
            candidate = str(source.get("doc_id") or "")
            if (
                candidate in docs
                and candidate not in candidates
                and _doc_matches_degree(candidate, degree, docs)
            ):
                candidates.append(candidate)
        if len(candidates) == 1:
            doc_id = candidates[0]
    if not doc_id or doc_id not in docs:
        return None

    doc = docs[doc_id]
    doc_groups = doc["groups"]
    requested: List[str] = []
    for group in groups:
        if group in doc_groups and group not in requested:
            requested.append(group)
    if requested:
        selected = [g for g in doc["group_order"] if g in requested]
        mode = "groups"
    elif list_query and not groups:
        selected = list(doc["group_order"])
        mode = "all"
    elif list_query and groups:
        # The doc does not have the exact requested subgroup; list the
        # compatible existing groups (e.g. «تخصصی الزامی» without shared/pkg
        # qualifiers in a master curriculum).
        compatible = [
            g
            for g in doc["group_order"]
            if any(
                word in g
                for word in ("تخصصی", "الزامی", "اختیاری", "جبرانی")
            )
        ]
        if not compatible:
            return None
        selected = compatible
        mode = "groups"
    else:
        return None

    if not selected or not any(doc_groups.get(g) for g in selected):
        return None
    return {
        "doc_id": doc_id,
        "doc_title": doc["title"],
        "degree": doc["meta"].get("degree") or [],
        "groups": selected,
        "mode": mode,
    }


def _format_group(group: str, rows: Sequence[Tuple[str, int]], total: Optional[int]) -> str:
    label = _GROUP_LABELS.get(group, group)
    lines = [f"گروه: {label} ({_fa_digits(len(rows))} درس)"]
    for name, units in rows:
        lines.append(f"- {name} ({_fa_digits(units)} واحد)")
    if total is not None:
        lines.append(f"جمع واحدها: {_fa_digits(total)} واحد")
    return "\n".join(lines)


def _build_listing(
    doc: Dict[str, Any], groups: Sequence[str], *, full: bool
) -> str:
    if full:
        header = f"فهرست کامل دروس — {doc['title']}"
    elif len(groups) == 1:
        header = f"فهرست کامل {_GROUP_LABELS.get(groups[0], groups[0])} — {doc['title']}"
    elif all("تخصصی الزامی" in group for group in groups):
        header = f"فهرست کامل دروس تخصصی الزامی — {doc['title']}"
    else:
        header = f"فهرست کامل دروس — {doc['title']}"
    blocks = [header]
    for group in groups:
        rows = doc["groups"].get(group) or []
        if not rows:
            continue
        total = (doc.get("sums") or {}).get(group)
        blocks.append(_format_group(group, rows, total))
    listing = "\n\n".join(blocks)
    if len(listing) > _MAX_LISTING_CHARS:
        listing = listing[: _MAX_LISTING_CHARS - 60].rstrip()
        listing += "\n… (ادامه فهرست در سند اصلی موجود است)"
    return listing


def _slug(value: str) -> str:
    return re.sub(r"\s+", "-", normalize_text(value))[:40] or "group"


def _build_source(
    doc: Dict[str, Any],
    *,
    groups: Sequence[str],
    listing: str,
    top_source: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    meta = doc.get("meta") or {}
    title = doc["title"]
    year_raw = str(meta.get("year") or "").strip()
    year = _parse_int(year_raw) if year_raw else None
    degree = meta.get("degree") or []
    if isinstance(degree, str):
        degree = [degree]
    status = str(meta.get("status") or "current")
    approval = str(meta.get("approval_date") or "").strip()
    if approval in ("-", ""):
        approval = None
    issued_by = str(meta.get("approving_body") or "").strip()
    if issued_by in ("-", ""):
        issued_by = None

    group_label = "+".join(groups) if len(groups) <= 2 else "all"
    source = {
        "doc_name": title,
        "excerpt": listing,
        "node_path": f"{title} > {(_GROUP_LABELS.get(groups[0], groups[0]) if len(groups) == 1 else 'فهرست دروس')}",
        "score": float((top_source or {}).get("score") or 0.99),
        "retriever": "curriculum_expand",
        "chunk_id": f"{doc['doc_id']}:group:{_slug(group_label)}",
        "doc_id": doc["doc_id"],
        "regulation_title": title,
        "regulation_key": doc["doc_id"],
        "regulation_year": year,
        "approval_date": approval,
        "amendment_date": None,
        "issued_by": issued_by,
        "is_current": status == "current",
        "status": status,
        "effective_date": meta.get("effective_date"),
        "valid_until": meta.get("valid_until"),
        "parent_doc_id": None,
        "superseded_by": None,
        "image_url": None,
        "page": None,
        "article_no": None,
        "note_no": None,
        "chunk_kind": "group_listing",
        "topic": meta.get("topic"),
        "doc_type": meta.get("doc_type") or "curriculum",
        "degree": degree,
        "year_label": str(year) if year else None,
        "filter_fallback": bool((top_source or {}).get("filter_fallback", False)),
        "covered_node_ids": [],
    }
    return source


def _is_curriculum_source(source: Any) -> bool:
    if not isinstance(source, dict):
        return False
    doc_id = str(source.get("doc_id") or "")
    return doc_id.startswith(CURRICULUM_PREFIXES) or (
        str(source.get("doc_type") or "").strip().lower() == "curriculum"
    )


def expand_sources(
    question: Any,
    sources: Optional[Sequence[Dict[str, Any]]],
    history: Optional[Sequence[Any]] = None,
) -> Tuple[List[Dict[str, Any]], Optional[Dict[str, Any]]]:
    """Prepend a deterministic complete listing for curriculum-list questions.

    Returns ``(sources, meta)``.  When the question is not a resolvable
    curriculum-list query (or the frozen table file is unavailable), the input
    list is returned unchanged with ``meta=None``.
    """
    current = list(sources or [])
    try:
        docs = _load_index()
        analysis = analyze_query(
            question, history=history, sources=current, docs=docs
        )
        if not analysis:
            return current, None
        doc = docs[analysis["doc_id"]]
        full = analysis["mode"] == "all"
        listing = _build_listing(doc, analysis["groups"], full=full)
        if not listing.strip():
            return current, None
        top_source = current[0] if current else None
        expanded_source = _build_source(
            doc,
            groups=analysis["groups"],
            listing=listing,
            top_source=top_source,
        )
        # Drop wrong-track curriculum chunks (e.g. a «مخابرات» row matching the
        # word «الکترونیک») and partial per-course rows from the target doc.
        kept = [
            source
            for source in current
            if not _is_curriculum_source(source)
            or (
                str(source.get("doc_id") or "") == analysis["doc_id"]
                and str(source.get("chunk_kind") or "") != "table_row"
            )
        ]
        result = [expanded_source] + kept
        meta = {
            "doc_id": analysis["doc_id"],
            "groups": list(analysis["groups"]),
            "mode": analysis["mode"],
            "drops": len(current) - len(kept),
        }
        return result, meta
    except Exception:  # noqa: BLE001 — expansion must never break retrieval
        logger.exception("curriculum expansion failed; using original sources")
        return current, None


__all__ = [
    "analyze_query",
    "detect_groups",
    "expand_sources",
    "normalize_text",
    "reset_cache",
]
