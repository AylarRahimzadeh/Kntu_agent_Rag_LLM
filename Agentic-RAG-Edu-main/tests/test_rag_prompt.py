"""Tests for modules.generation.rag_prompt.CitationPromptBuilder.

Pure: chunks are duck-typed SimpleNamespaces (only ``.text`` / ``.hierarchy_path``
are read), so no models or the Chunk class are needed.  Verifies the [i]
numbering, breadcrumb formatting, atomic dropping, and that ``build`` returns the
exact chunks shown so the citation parser can map ``[i]`` → ``kept[i-1]``.
"""
from __future__ import annotations

from types import SimpleNamespace

from modules.generation.rag_prompt import CitationPromptBuilder


def _chunk(text, path="", metadata=None):
    return SimpleNamespace(
        text=text, hierarchy_path=path, metadata=metadata or {}
    )


def test_numbered_context_is_one_indexed_in_order():
    builder = CitationPromptBuilder(include_breadcrumbs=False)
    chunks = [_chunk("aaa"), _chunk("bbb"), _chunk("ccc")]
    ctx = builder.format_numbered_context(chunks)
    assert "[1] aaa" in ctx
    assert "[2] bbb" in ctx
    assert "[3] ccc" in ctx
    # order preserved: [1] before [2] before [3]
    assert ctx.index("[1]") < ctx.index("[2]") < ctx.index("[3]")


def test_breadcrumb_prefix_when_enabled():
    builder = CitationPromptBuilder(include_breadcrumbs=True)
    ctx = builder.format_numbered_context([_chunk("body", "Fasl-1 > Maadeh-2")])
    assert "[منبع: Fasl-1 > Maadeh-2]" in ctx
    assert "body" in ctx


def test_atomic_drop_stops_at_first_overflow():
    # token_counter returns a fixed 10 per chunk; budget 25 → keep 2, drop rest.
    builder = CitationPromptBuilder(
        max_context_tokens=25, token_counter=lambda s: 10)
    chunks = [_chunk("a"), _chunk("b"), _chunk("c")]
    kept = builder.select_chunks_atomic(chunks)
    assert len(kept) == 2


def test_build_returns_prompt_and_shown_chunks():
    builder = CitationPromptBuilder(
        include_breadcrumbs=False, max_context_tokens=15,
        token_counter=lambda s: 10)
    chunks = [_chunk("first"), _chunk("second")]
    prompt, kept = builder.build("سوال؟", chunks)
    assert len(kept) == 1                     # budget 15, each 10 → only first
    assert kept[0] is chunks[0]
    assert "first" in prompt
    assert "سوال؟" in prompt
    # the [i] instruction is present so the model knows to cite numerically
    assert "[۱]" in prompt or "[1]" in prompt


def test_template_placeholders_filled():
    builder = CitationPromptBuilder(include_breadcrumbs=False)
    prompt, _ = builder.build("Q", [_chunk("ctx")])
    assert "{context}" not in prompt and "{question}" not in prompt


def test_compact_citation_header_uses_v2_metadata():
    builder = CitationPromptBuilder(include_breadcrumbs=False)
    metadata = {
        "regulation_title": "شیوه نامه اجرایی آموزش",
        "regulation_year": 1402,
        "approval_date": "1402/04/25",
        "article_no": 43,
        "note_no": 2,
        "clause_no": 1,
        "page": 17,
        "status": "current",
        "amendment_date": "1402/06/01",
        "effective_date": "1402/05/01",
        "valid_until": "1404/12/29",
        "parent_doc_id": "all-regulation-000",
        "topic": "آموزشی",
        # Bulky audit-only fields: must never appear in the prompt.
        "text_original": "متن اصلی محرمانه",
        "corrections": [{"old": "غلط‌یابی", "new": "غلط‌گیری"}],
        "clauses": ["بند محرمانه"],
        "dates": [{"raw": "محرمانه"}],
    }
    ctx = builder.format_numbered_context(
        [_chunk("متن اصلاح‌شده ماده چهل و سه.", metadata=metadata)]
    )
    for expected in (
        "سند: شیوه نامه اجرایی آموزش",
        "سال: 1402",
        "تصویب: 1402/04/25",
        "ماده: 43",
        "تبصره: 2",
        "بند: 1",
        "صفحه: 17",
        "وضعیت: جاری",
        "اصلاحیه: 1402/06/01",
        "اجرا: 1402/05/01",
        "اعتبار تا: 1404/12/29",
        "سند والد: all-regulation-000",
        "موضوع: آموزشی",
        "متن اصلاح‌شده ماده چهل و سه.",
    ):
        assert expected in ctx
    assert "متن اصلی محرمانه" not in ctx
    assert "غلط‌یابی" not in ctx
    assert "بند محرمانه" not in ctx
    assert "dates" not in ctx


if __name__ == "__main__":  # standalone runner (pytest not required)
    import io
    import sys
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8",
                                  errors="replace")
    passed = failed = 0
    for name in [n for n in dir() if n.startswith("test_")]:
        try:
            globals()[name]()
            print(f"  PASS  {name}")
            passed += 1
        except Exception as e:  # noqa: BLE001
            print(f"  FAIL  {name}: {e!r}")
            failed += 1
    print(f"\n{passed} passed, {failed} failed")
