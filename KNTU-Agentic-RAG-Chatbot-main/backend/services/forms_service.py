# -*- coding: utf-8 -*-
"""University-form attachments and offers for chat turns.

The form registry is a sidecar JSON file (``forms_registry.json``) built from
the frozen dataset by ``dataset-audit/build_forms_registry.py``.  This module
turns retrieved form sources and the student's wording into two deterministic
payloads attached to a chat turn:

* ``attachments`` — forms that MUST be sent now because the student directly
  asked for a form (e.g. «فرم خروج از کشور دکتری رو بفرست»).
* ``form_offers`` — forms whose topic the question is about, when the student
  did NOT directly ask for the file; the answer is followed by an offer and a
  one-click download card.

Version rule: if two versions of a form exist, the newer version is the
default; the older one is exposed under ``other_versions`` with a note/button
so the student can choose it.  A direct request for the older version (its
version label or year) inverts the choice.
"""
from __future__ import annotations

import json
import logging
import mimetypes
import re
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

import config

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Registry loading
# ---------------------------------------------------------------------------

_CACHE: Dict[str, Any] = {"path": None, "mtime": None, "forms": [], "by_id": {}}


def reset_cache() -> None:
    """Drop the mtime cache (tests / after regenerating the registry)."""
    _CACHE.update({"path": None, "mtime": None, "forms": [], "by_id": {}})


def registry_path() -> Path:
    return Path(getattr(config, "DATASET_FORMS_REGISTRY", ""))


def _load_registry() -> Tuple[List[Dict[str, Any]], Dict[str, Dict[str, Any]]]:
    path = registry_path()
    try:
        mtime = path.stat().st_mtime_ns
    except OSError:
        if _CACHE["forms"]:
            logger.warning("forms registry disappeared: %s", path)
        _CACHE.update({"path": str(path), "mtime": None, "forms": [], "by_id": {}})
        return [], {}
    if (
        _CACHE["path"] == str(path)
        and _CACHE["mtime"] == mtime
        and _CACHE["forms"]
    ):
        return _CACHE["forms"], _CACHE["by_id"]
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        forms = [
            item for item in (data.get("forms") or []) if isinstance(item, dict)
        ]
    except (OSError, ValueError, TypeError) as exc:
        logger.warning("forms registry could not be loaded (%s): %s", path, exc)
        forms = []
    by_id = {str(item.get("doc_id")): item for item in forms if item.get("doc_id")}
    _CACHE.update(
        {"path": str(path), "mtime": mtime, "forms": forms, "by_id": by_id}
    )
    return forms, by_id


def list_forms() -> List[Dict[str, Any]]:
    forms, _ = _load_registry()
    return list(forms)


def get_form(doc_id: Any) -> Optional[Dict[str, Any]]:
    if not doc_id:
        return None
    _, by_id = _load_registry()
    return by_id.get(str(doc_id))


# ---------------------------------------------------------------------------
# Text normalisation / matching
# ---------------------------------------------------------------------------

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
_PUNCT_RE = re.compile(r"[،,.;:؛!?؟()\[\]{}«»\"'`\-_/\\|]+")
_SPACE_RE = re.compile(r"\s+")


def normalize_text(value: Any) -> str:
    text = str(value or "").translate(_TRANSLATE)
    for invisible in ("\u200c", "\u200d", "\u200e", "\u200f", "\u00a0"):
        text = text.replace(invisible, " ")
    # Strip Arabic diacritics (e.g. لطفاً → لطفا) before punctuation cleanup.
    text = re.sub(r"[\u064B-\u065F\u0670]", "", text)
    text = _PUNCT_RE.sub(" ", text)
    return _SPACE_RE.sub(" ", text).strip().casefold()


_DEGREE_LABELS: Tuple[Tuple[str, str], ...] = (
    ("کارشناسی ارشد", "master"),
    ("کارشناسی", "bachelor"),
    ("دکتری", "doctorate"),
    ("دکترا", "doctorate"),
    ("bachelor", "bachelor"),
    ("master", "master"),
    ("doctorate", "doctorate"),
    ("phd", "doctorate"),
    ("ارشد", "master"),
)


def _degree_from_text(value: Any) -> Optional[str]:
    text = normalize_text(value)
    if not text:
        return None
    for label, degree in sorted(
        _DEGREE_LABELS, key=lambda item: len(item[0]), reverse=True
    ):
        if normalize_text(label) in text:
            return degree
    return None


def _degree_from_facts(student_facts: Optional[Dict[str, Any]]) -> Optional[str]:
    if not student_facts:
        return None
    for key in ("مقطع", "مقطع تحصیلی", "degree", "level"):
        value = student_facts.get(key)
        if value and str(value).strip():
            return _degree_from_text(value)
    return None


# ---------------------------------------------------------------------------
# Explicit request detection
# ---------------------------------------------------------------------------

_EXPLICIT_REQUEST_RE = re.compile(
    r"(?:بفرست(?:ید)?|بده(?:ید)?|ارسال\s*کن(?:ید)?|پیوست\s*کن(?:ید)?|"
    r"فرم\s*را\s*بده|می\s*خوام|میخوام|می\s*خواهم|میخواهم|"
    r"می\s*خواستم|میخواستم|نیاز\s*دارم|لازم\s*دارم|لطفا\s*بده|"
    r"پیوست\s*کن|لینک|دانلود\s*کن(?:ید)?)"
    r"(?!\w)"
)
_IMPERATIVE_RE = re.compile(
    r"(?:بفرست(?:ید)?|بده(?:ید)?|ارسال\s*کن(?:ید)?|ارسال\s*شود|"
    r"پیوست\s*کن(?:ید)?|دانلود\s*کن(?:ید)?)(?!\w)"
)
_INFO_RE = re.compile(
    r"(?:از\s*کجا|چیست|چیه|چطور|چگونه|چه\s*زمانی|چه\s*موقع|آیا|کجا|"
    r"چند|توضیح|شرایط|کاربرد|مهلت|چرا|کدام|چیدمان|مدارک\s*لازم)"
)
_DONT_WANT_INFO_RE = re.compile(
    r"می\s*خوام\s*(?:بدونم|بفهمم|بپرسم|بشناسم)|"
    r"میخوام\s*(?:بدونم|بفهمم|بپرسم|بشناسم)|"
    r"می\s*خواهم\s*(?:بدانم|بفهمم|بپرسم|بشناسم)"
)
_OLD_VERSION_RE = re.compile(r"(?:قدیمی|قدیمی\s*تر|قبلی|نسخه\s*قدیم|نسخه\s*قبلی)")
# A comparative question may mention the old edition only as a reference point
# («تفاوت با نسخه قبلی چیست؟»); that must not flip the default to the old file.
_VERSION_COMPARISON_RE = re.compile(
    r"(?:تفاوت|تفاوت‌ها|تفاوت\s*ها|فرق|مقایسه|جدیدتر|جدیدترین|تازه‌تر|"
    r"چه\s*فرقی|چه\s*تفاوتی)"
)


def match_forms_in_text(text: Any) -> List[Dict[str, Any]]:
    """Registry forms whose title/alias appears in ``text`` (most specific first)."""
    needle = normalize_text(text)
    if not needle:
        return []
    matched: List[Tuple[int, str, Dict[str, Any]]] = []
    for form in list_forms():
        terms = [form.get("title") or ""] + list(form.get("aliases") or [])
        best = 0
        for term in terms:
            normalized = normalize_text(term)
            if len(normalized) < 5:
                continue
            if normalized in needle:
                best = max(best, len(normalized))
        if best:
            matched.append((best, str(form.get("doc_id") or ""), form))
    matched.sort(key=lambda item: (-item[0], item[1]))
    return [item[2] for item in matched]


def is_explicit_form_request(question: Any) -> bool:
    """True when the student is asking to receive/download a form now.

    Informational questions about a form («فرم ... چیست؟»، «از کجا بگیرم؟»،
    «چطور دانلود کنم؟») are NOT direct requests; they trigger the offer path.
    """
    normalized = normalize_text(question)
    if not normalized:
        return False
    if _DONT_WANT_INFO_RE.search(normalized):
        return False
    has_request = bool(_EXPLICIT_REQUEST_RE.search(normalized)) or (
        "لطفا" in normalized.split()
    )
    if has_request:
        if _INFO_RE.search(normalized) and not _IMPERATIVE_RE.search(normalized):
            return False
        return True
    # A bare form name/short phrase typed as the whole query counts as a request.
    if re.search(r"[?؟]", str(question or "")):
        return False
    if len(normalized.split()) <= 8 and not _INFO_RE.search(normalized):
        return bool(match_forms_in_text(question))
    return False


# ---------------------------------------------------------------------------
# Attachment / offer payloads
# ---------------------------------------------------------------------------

def _is_form_source(source: Any) -> bool:
    if not isinstance(source, dict):
        return False
    return (
        str(source.get("doc_type") or "").strip().lower() == "form"
        or str(source.get("chunk_kind") or "").strip().lower() == "form"
    )


def _source_form(source: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    doc_id = source.get("doc_id")
    form = get_form(doc_id)
    if form is not None:
        return form
    for key in ("regulation_title", "title", "doc_name"):
        value = source.get(key)
        if not value:
            continue
        matched = match_forms_in_text(value)
        if len(matched) == 1:
            return matched[0]
    return None


def forms_from_sources(sources: Optional[Sequence[Any]]) -> List[Dict[str, Any]]:
    """Retrieved sources that are forms, in rank order (deduped by doc_id)."""
    forms: List[Dict[str, Any]] = []
    seen = set()
    for source in sources or []:
        if not _is_form_source(source):
            continue
        form = _source_form(source)
        if not form:
            continue
        doc_id = str(form.get("doc_id"))
        if doc_id in seen:
            continue
        seen.add(doc_id)
        forms.append(form)
    return forms


def sanitize_download_filename(title: Any, ext: Any) -> str:
    name = re.sub(r'[\\/:*?"<>|\r\n\t]+', " ", str(title or ""))
    name = _SPACE_RE.sub(" ", name).strip(" .")
    if not name:
        name = "form"
    suffix = str(ext or "").strip()
    if suffix and not suffix.startswith("."):
        suffix = "." + suffix
    if suffix and not name.lower().endswith(suffix.lower()):
        name += suffix
    return name[:180]


def download_filename(form: Dict[str, Any]) -> str:
    return sanitize_download_filename(form.get("title"), form.get("file_ext"))


def download_url(form: Dict[str, Any]) -> str:
    return "/api/forms/{}/file".format(form.get("doc_id"))


def _mime_type(form: Dict[str, Any]) -> str:
    explicit = str(form.get("mime_type") or "").strip()
    if explicit and explicit != "application/octet-stream":
        return explicit
    guessed = mimetypes.guess_type(
        "form{}".format(form.get("file_ext") or "")
    )[0]
    return guessed or "application/octet-stream"


def _version_siblings(form: Dict[str, Any]) -> List[Dict[str, Any]]:
    group = form.get("version_group")
    if not group:
        return []
    siblings = [
        item
        for item in list_forms()
        if item.get("version_group") == group
        and item.get("doc_id") != form.get("doc_id")
    ]
    siblings.sort(
        key=lambda item: (
            -int(item.get("version_rank") or 0),
            str(item.get("doc_id") or ""),
        )
    )
    return siblings


def _form_payload(form: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "doc_id": str(form.get("doc_id") or ""),
        "title": str(form.get("title") or ""),
        "degree": str(form.get("degree") or ""),
        "available_degrees": list(form.get("available_degrees") or []),
        "file_ext": str(form.get("file_ext") or ""),
        "mime_type": _mime_type(form),
        "filename": download_filename(form),
        "download_url": download_url(form),
        "version_label": form.get("version_label"),
        "other_versions": [],
    }


def _attachment_payload(form: Dict[str, Any]) -> Dict[str, Any]:
    payload = _form_payload(form)
    payload["other_versions"] = [
        _form_payload(sibling) for sibling in _version_siblings(form)
    ]
    return payload


def _dedupe_forms(forms: Iterable[Dict[str, Any]]) -> List[Dict[str, Any]]:
    result: List[Dict[str, Any]] = []
    seen = set()
    for form in forms:
        doc_id = str(form.get("doc_id") or "")
        if not doc_id or doc_id in seen:
            continue
        seen.add(doc_id)
        result.append(form)
    return result


def _filter_by_degree(
    forms: Sequence[Dict[str, Any]],
    question: Any,
    student_facts: Optional[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    forms = list(forms)
    if not forms:
        return []
    explicit_degree = _degree_from_text(question)
    if explicit_degree:
        filtered = [
            form
            for form in forms
            if explicit_degree
            in (form.get("available_degrees") or [form.get("degree")])
        ]
        # An explicit degree that matches none of the candidates is a hard
        # mismatch: never send the wrong-degree form.
        return filtered
    fact_degree = _degree_from_facts(student_facts)
    if fact_degree and len({str(f.get("degree") or "") for f in forms}) > 1:
        filtered = [
            form
            for form in forms
            if fact_degree
            in (form.get("available_degrees") or [form.get("degree")])
        ]
        if filtered:
            return filtered
    return forms


def _requests_old_version(question: Any) -> bool:
    """True only when the wording asks for the old edition itself.

    Comparative questions mention the previous edition as a reference point
    («چه تفاوتی با نسخه قبلی دارد؟»); they must keep the newest version as
    the default. An explicit request/download of the old version still flips
    the choice.
    """
    normalized = normalize_text(question)
    if not normalized or not _OLD_VERSION_RE.search(normalized):
        return False
    if (
        _VERSION_COMPARISON_RE.search(normalized)
        and not _IMPERATIVE_RE.search(normalized)
    ):
        return False
    return True


def _expand_version_siblings(
    forms: Sequence[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """Add registry siblings of the same version group before collapsing.

    A single cited source (e.g. the older seminar form) must not hide the
    newer edition from the version-collapse decision.
    """
    expanded: List[Dict[str, Any]] = []
    seen = set()
    for form in forms or []:
        group = form.get("version_group")
        members = [form]
        if group:
            siblings = [
                item
                for item in list_forms()
                if item.get("version_group") == group
            ]
            if siblings:
                members = siblings
        for item in members:
            doc_id = str(item.get("doc_id") or "")
            if not doc_id or doc_id in seen:
                continue
            seen.add(doc_id)
            expanded.append(item)
    return expanded


def _collapse_versions(
    forms: Sequence[Dict[str, Any]], question: Any
) -> List[Dict[str, Any]]:
    """Pick one (primary) form per version group; other versions stay as links."""
    question_norm = normalize_text(question)
    ordered: List[Dict[str, Any]] = []
    groups: Dict[str, List[Dict[str, Any]]] = {}
    group_order: List[str] = []
    for form in forms:
        group = form.get("version_group")
        if not group:
            ordered.append(form)
            continue
        if group not in groups:
            groups[group] = []
            group_order.append(str(group))
        groups[group].append(form)

    for group in group_order:
        members = groups[group]
        if len(members) == 1:
            ordered.append(members[0])
            continue
        mentioned = []
        for form in members:
            markers = []
            if form.get("version_label"):
                label_norm = normalize_text(form["version_label"])
                markers.append(label_norm)
                # Also accept a bare edition year («۱۳۹۳») in the question.
                markers.extend(re.findall(r"\d{2,}", label_norm))
            if form.get("year"):
                markers.append(normalize_text(form["year"]))
            if any(marker and marker in question_norm for marker in markers):
                mentioned.append(form)
        if len(mentioned) == 1:
            ordered.append(mentioned[0])
            continue
        ranked = sorted(
            members,
            key=lambda item: (
                int(item.get("version_rank") or 0),
                str(item.get("doc_id") or ""),
            ),
        )
        if _requests_old_version(question_norm):
            ordered.append(ranked[0])
        else:
            ordered.append(ranked[-1])
    return ordered


def _form_mentioned(form: Dict[str, Any], text: Any) -> bool:
    normalized = normalize_text(text)
    if not normalized:
        return False
    terms = [form.get("title") or ""] + list(form.get("aliases") or [])
    for term in terms:
        term_norm = normalize_text(term)
        if len(term_norm) >= 5 and term_norm in normalized:
            return True
    return False


def _offer_text(offers: Sequence[Dict[str, Any]]) -> str:
    if not offers:
        return ""
    titles = ["«{}»".format(item.get("title") or "") for item in offers[:2]]
    if len(titles) == 1:
        return "آیا مایلید فایل {} برایتان ارسال شود؟".format(titles[0])
    return "آیا مایلید فایل فرم‌های {} برایتان ارسال شود؟".format(
        " و ".join(titles)
    )


def build_turn_forms(
    question: Any,
    *,
    answer: Any = "",
    sources: Optional[Sequence[Any]] = None,
    cited_sources_only: bool = False,
    student_facts: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Return ``{"attachments": [...], "form_offers": [...], "offer_text": str}``.

    ``cited_sources_only`` is True when ``sources`` already contains only the
    sources the answer cited (agentic-v2 final event), so any form source there
    is directly relevant.  Stable-pipeline sources are the full retrieved list,
    so an offer there also requires the form to be mentioned in the question or
    answer.
    """
    if not list_forms():
        return {"attachments": [], "form_offers": [], "offer_text": ""}

    form_sources = forms_from_sources(sources)
    matched = match_forms_in_text(question)
    explicit = is_explicit_form_request(question)

    if explicit:
        if matched:
            candidates = _filter_by_degree(matched, question, student_facts)
            if candidates and form_sources:
                source_ids = {str(f.get("doc_id")) for f in form_sources}
                overlap = [
                    form
                    for form in candidates
                    if str(form.get("doc_id")) in source_ids
                ]
                if overlap:
                    candidates = overlap
        else:
            candidates = _filter_by_degree(
                form_sources, question, student_facts
            )
        candidates = _expand_version_siblings(candidates)
        candidates = _collapse_versions(candidates, question)
        attachments = [
            _attachment_payload(form)
            for form in _dedupe_forms(candidates)[:3]
        ]
        return {
            "attachments": attachments,
            "form_offers": [],
            "offer_text": "",
        }

    candidates = []
    if form_sources:
        if cited_sources_only:
            candidates = list(form_sources)
        else:
            candidates = [
                form
                for form in form_sources
                if _form_mentioned(form, question)
                or _form_mentioned(form, answer)
            ]
    if not candidates and matched:
        candidates = list(matched)
    if not candidates:
        return {"attachments": [], "form_offers": [], "offer_text": ""}

    candidates = _filter_by_degree(candidates, question, student_facts)
    candidates = _expand_version_siblings(candidates)
    candidates = _collapse_versions(candidates, question)
    offers = [
        _attachment_payload(form) for form in _dedupe_forms(candidates)[:2]
    ]
    return {
        "attachments": [],
        "form_offers": offers,
        "offer_text": _offer_text(offers),
    }


__all__ = [
    "build_turn_forms",
    "download_filename",
    "download_url",
    "forms_from_sources",
    "get_form",
    "is_explicit_form_request",
    "list_forms",
    "match_forms_in_text",
    "normalize_text",
    "registry_path",
    "reset_cache",
    "sanitize_download_filename",
]
