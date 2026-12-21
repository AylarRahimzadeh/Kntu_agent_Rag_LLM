# -*- coding: utf-8 -*-
"""Shared source-presentation data for the two live prompt paths.

The stable citation prompt and the agentic-v2 policy prompt intentionally
render source blocks differently (``[i]`` versus ``SOURCE ID [i]``, Persian
digit conversion versus raw metadata, header layout).  This module owns the
data preparation that must stay identical across both paths: regulation
identity lines, validity/status lines, form markers and the stale/expired
warning.  The path-specific renderers remain in ``generation_service`` and
``policy_prompt`` so their byte-level prompt output does not change.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Tuple

from services import source_metadata

_DIGIT_TRANSLATION = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")


def to_persian_digits(value: Any) -> str:
    return str(value).translate(_DIGIT_TRANSLATION)


@dataclass(frozen=True)
class SourcePresentation:
    body: str
    node_path: str
    identity: Tuple[str, ...]
    warning: str


def prepare_source(
    source: Dict[str, Any], *, persian_digits: bool = False
) -> SourcePresentation:
    """Build the shared identity/validity/warning fields for one source.

    ``persian_digits`` reproduces the stable path's Persian-digit formatting
    of year/date fields; the v2 policy path keeps raw digits.
    """
    if persian_digits:
        def fmt(value: Any) -> str:
            return to_persian_digits(value)
    else:
        def fmt(value: Any) -> str:
            return str(value)

    body = (source.get("excerpt") or "").strip()
    node_path = (source.get("node_path") or "").strip()
    identity: List[str] = []
    if source.get("regulation_title"):
        identity.append("آیین‌نامه: {}".format(source["regulation_title"]))
    if source.get("regulation_year"):
        identity.append("سال تصویب: {}".format(fmt(source["regulation_year"])))
    if source.get("approval_date"):
        identity.append("تاریخ تصویب: {}".format(fmt(source["approval_date"])))
    if source.get("issued_by"):
        identity.append("مرجع تصویب: {}".format(source["issued_by"]))
    if (
        str(source.get("doc_type") or "").strip().lower() == "form"
        or str(source.get("chunk_kind") or "").strip().lower() == "form"
    ):
        identity.append("نوع سند: فرم")
    identity.extend(
        source_metadata.validity_fields(source, to_persian_digits=persian_digits)
    )
    warning = source_metadata.warning_note(source)
    return SourcePresentation(
        body=body,
        node_path=node_path,
        identity=tuple(identity),
        warning=warning,
    )


__all__ = ["SourcePresentation", "prepare_source", "to_persian_digits"]
