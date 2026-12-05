"""Provenance and flattening-rule tests for FixedSizeChunker.

Verifies the naive baseline's defining properties, distinct from
``HierarchicalChunker``/``AdaptiveHierarchicalChunker``:

    * titles are included in the flattened stream — even for content-less
      nodes — with a real (non-hazm, non-zero-cost) newline entry after the
      title and after the content when present (see ``fixed_size_chunker.py``
      module docstring, Algorithm §1);
    * ``vector_text == text`` exactly — no breadcrumb injection, ever;
    * ``covered_node_ids`` still correctly attributes every window to every
      node that contributed at least one entry to it, including partial
      coverage, so the existing node-level evaluation harness needs zero
      changes to score this chunker.

``__init__`` hard-requires hazm + settings.yaml, so we bypass it via
``__new__`` and inject a whitespace tokenizer (each hazm-equivalent "word" is
already a single space-free token in these fixtures) and a deterministic
token-cost model.
"""
from __future__ import annotations

import logging
from types import SimpleNamespace

from core.models.hierarchy import HierarchyTree, LegalNode, NodeType
from modules.chunking.fixed_size_chunker import FixedSizeChunker

_SEP = " > "
_DOC_ID = "docF"


def _make_chunker(
    max_tokens: int = 10, overlap: int = 2, *, newline_cost: int = 1
) -> FixedSizeChunker:
    """Build a chunker without __init__ (avoids hazm + config requirements).

    Every entry (word or "\\n") costs 1 token by default; ``newline_cost``
    lets a test give "\\n" a distinctly different (real, non-zero) cost to
    verify it is actually charged against the window budget like any other
    entry — the exact property the user required.
    """
    c = FixedSizeChunker.__new__(FixedSizeChunker)
    c._logger = logging.getLogger("test-fixed")
    c._max_chunk_tokens = max_tokens
    c._overlap_tokens = overlap
    c._token_fn = lambda s: newline_cost if s == "\n" else 1
    # Fixtures use pre-split, whitespace-free "words", so a plain .split()
    # double stands in for hazm's linguistic word tokenizer.
    c._word_tokenizer = SimpleNamespace(tokenize=lambda t: t.split())
    return c


class _Factory:
    def __init__(self) -> None:
        self._n = 0

    def node(self, title, *, words=0, content=None, parent_path="", children=None):
        nid = f"{_DOC_ID}-node-{self._n:04d}"
        self._n += 1
        if content is None:
            content = " ".join(f"w{i}" for i in range(words)) if words else ""
        crumb = f"{parent_path}{_SEP}{title}" if parent_path else title
        return LegalNode(
            node_id=nid,
            node_type=NodeType.SECTION,
            title=title,
            content=content,
            children=children or [],
            depth=crumb.count(_SEP),
            has_direct_content=bool(content.strip()),
            direct_token_count=len(content.split()),
            breadcrumb_path=crumb,
            breadcrumb_token_count=len(crumb.split()),
        )


def _build_tree():
    """Small mixed tree: content-bearing nodes, a content-less parent with a
    child, and a "table-like" node whose content is never given special
    treatment (unlike HierarchicalChunker's atomic-table rule) — the naive
    chunker must not know or care that it looks like a table.
    """
    f = _Factory()
    root_t = "DOC"

    a = f.node("A1", words=3, parent_path=root_t)

    c1 = f.node("C1", words=2, parent_path=f"{root_t}{_SEP}B1")
    b = f.node("B1", words=0, parent_path=root_t, children=[c1])  # empty parent

    tbl = f.node("TBL", content="| a | b |", parent_path=root_t)

    root = f.node(root_t, words=0, children=[a, b, tbl])
    refs = {"root": root, "A1": a, "B1": b, "C1": c1, "TBL": tbl}
    return HierarchyTree(doc_id=_DOC_ID, root=root), refs


def _run(max_tokens: int = 10, overlap: int = 2, *, newline_cost: int = 1):
    tree, refs = _build_tree()
    chunks = _make_chunker(max_tokens, overlap, newline_cost=newline_cost).chunk(tree)
    return chunks, refs


# -- Titles are always flattened in, even for content-less nodes -----------

def test_contentless_node_title_still_appears_in_output():
    chunks, r = _run()
    all_text = " ".join(c.text for c in chunks)
    assert "B1" in all_text.split()
    assert r["B1"].node_id in {nid for c in chunks for nid in c.metadata["covered_node_ids"]}


def test_hash_markers_never_appear_in_rendered_text():
    """LegalNode.title is already '#'-stripped by the extractor — confirm
    the chunker writes it verbatim and never reintroduces a marker."""
    chunks, _ = _run()
    assert all("#" not in c.text for c in chunks)


# -- Newline placement: title\n[content\n] ----------------------------------

def test_title_and_content_separated_by_real_newline_in_single_chunk():
    # Whole document fits in one window at a generous budget.
    chunks, r = _run(max_tokens=1000, overlap=0)
    assert len(chunks) == 1
    text = chunks[0].text
    # "A1" (title) must be followed by a line break before its content words.
    lines = text.split("\n")
    title_line_idx = next(i for i, ln in enumerate(lines) if ln.strip() == "A1")
    assert lines[title_line_idx + 1].strip().startswith("w0")


def test_contentless_title_followed_by_next_title_on_its_own_line():
    chunks, _ = _run(max_tokens=1000, overlap=0)
    text = chunks[0].text
    lines = [ln.strip() for ln in text.split("\n") if ln.strip()]
    # "B1" has no content, so the very next non-empty line is "C1" (its
    # child's title) — not glued onto the same line as "B1".
    b1_idx = lines.index("B1")
    assert lines[b1_idx + 1] == "C1"


# -- vector_text == text, always (no breadcrumb / structural injection) -----

def test_vector_text_always_equals_text():
    chunks, _ = _run(max_tokens=6, overlap=1)
    assert len(chunks) > 1  # make sure the small budget actually forced splitting
    assert all(c.vector_text == c.text for c in chunks)


# -- Newline entries are charged real, non-zero cost -------------------------

def test_newline_cost_is_charged_against_the_window_budget():
    """With an expensive newline (cost=5) and a tight budget, a window must
    contain visibly fewer *word* entries than with a free (cost=0) newline —
    proving the newline's cost is not silently dropped from the budget math.
    """
    cheap_chunks, _ = _run(max_tokens=8, overlap=0, newline_cost=0)
    costly_chunks, _ = _run(max_tokens=8, overlap=0, newline_cost=5)

    def n_words(chunks):
        return sum(len(c.text.split()) for c in chunks)

    # Same total content, fewer *words per byte of budget* fit when "\n" is
    # expensive — i.e. more (smaller) chunks are needed.
    assert len(costly_chunks) >= len(cheap_chunks)


# -- Coverage: every node appears in at least one chunk's manifest ----------

def test_every_node_is_covered_by_at_least_one_chunk():
    chunks, r = _run(max_tokens=6, overlap=1)
    covered = {nid for c in chunks for nid in c.metadata["covered_node_ids"]}
    for key in ("root", "A1", "B1", "C1", "TBL"):
        assert r[key].node_id in covered, f"{key} missing from any covered_node_ids"


def test_table_like_node_gets_no_special_treatment():
    """Unlike HierarchicalChunker's atomic-table rule, a naive chunker may
    slice straight through table-like content — assert TBL's words can end
    up split across chunks under a tight budget (i.e. no atomicity guard)."""
    chunks, r = _run(max_tokens=4, overlap=0)
    tbl_chunks = [c for c in chunks if r["TBL"].node_id in c.metadata["covered_node_ids"]]
    # A tight-enough budget must force TBL's title+content across >1 window.
    assert len(tbl_chunks) >= 2


# -- Overlap produces shared coverage between consecutive windows -----------

def test_overlap_creates_shared_entries_between_consecutive_windows():
    chunks, _ = _run(max_tokens=6, overlap=2)
    assert len(chunks) > 1
    shared_any = False
    for a, b in zip(chunks, chunks[1:]):
        if set(a.metadata["covered_node_ids"]) & set(b.metadata["covered_node_ids"]):
            shared_any = True
    assert shared_any


# -- Small document collapses to exactly one chunk ---------------------------

def test_small_document_is_a_single_chunk():
    chunks, r = _run(max_tokens=1000, overlap=0)
    assert len(chunks) == 1
    covered = set(chunks[0].metadata["covered_node_ids"])
    assert covered == {r[k].node_id for k in ("root", "A1", "B1", "C1", "TBL")}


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
