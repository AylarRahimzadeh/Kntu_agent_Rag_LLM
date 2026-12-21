"""PDF to Markdown prompt.

Ported verbatim from the thesis MVP (``D:\\Thesis\\MVP``, roadmap section 8).
The prompt is deliberately simple, explicit and deterministic: its purpose is
to reproduce the structure of the document, not to summarize it or answer
questions about it. Do not reword it — output quality is evaluated against it.
"""
from __future__ import annotations

from typing import Dict

from prompts import registry as prompt_registry

_MARKDOWN_SPEC = prompt_registry.get_prompt_spec("pdf.markdown")
PROMPT_ID = _MARKDOWN_SPEC.id
PROMPT_VERSION = _MARKDOWN_SPEC.version
PROMPT_SHA256 = _MARKDOWN_SPEC.template_sha256
MARKDOWN_PROMPT = _MARKDOWN_SPEC.template


def prompt_metadata() -> Dict[str, str]:
    """Stable identity of the PDF-to-Markdown conversion prompt."""
    return _MARKDOWN_SPEC.metadata()
