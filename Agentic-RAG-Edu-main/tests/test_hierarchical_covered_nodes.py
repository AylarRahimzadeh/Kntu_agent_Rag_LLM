"""Provenance tests for HierarchicalChunker.covered_node_ids.

Verifies that every chunk the v1 (pre-order DFS) chunker emits carries an
accurate ``covered_node_ids`` manifest — the exact source node(s) whose content
is materially present in the chunk — across all chunk-creating rules:

    Rule 1  empty parent      → no chunk (node never covered)
    Rule 2  atomic table      → covers [node]
    Rule 3  overflow split    → each part covers [node]  (one node, N parts)
    Rule 4  underflow merge   → covers the merged content-bearing siblings
    Rule 5  normal            → covers [node]

The load-bearing subtlety: under Rule 4 the merge advances past content-LESS
siblings (their subtrees are recursed) but they must NOT appear in the merged
chunk's coverage — only the merged content-bearing nodes do.

``__init__`` hard-requires hazm + settings.yaml, so we bypass it via ``__new__``
and inject a deterministic whitespace token model (and a whitespace tokenizer so
the overflow split path is exercised too).
"""
from __future__ import annotations

import logging
from types import SimpleNamespace

from core.models.hierarchy import HierarchyTree, LegalNode, NodeType
from modules.chunking.hierarchical_chunker import HierarchicalChunker

_count = lambda s: len(s.split())  # noqa: E731  one token per whitespace word
_SEP = " > "
_DOC_ID = "docH"


def _make_chunker(max_tokens: int = 20, min_tokens: int = 5) -> HierarchicalChunker:
    """Build a chunker without __init__ (avoids hazm + config requirements)."""
    c = HierarchicalChunker.__new__(HierarchicalChunker)
    c._logger = logging.getLogger("test-hier")
    c._max_chunk_tokens = max_tokens
    c._min_chunk_tokens = min_tokens
    c._overlap_tokens = 2
    c._token_fn = _count
    # Only the overflow rule touches the tokenizer; a whitespace split suffices.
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
            direct_token_count=_count(content),
            breadcrumb_path=crumb,
            breadcrumb_token_count=_count(crumb),
        )


def _build_tree():
    """Tree exercising rules 1–5, incl. a content-less sibling inside a merge."""
    f = _Factory()
    root_t = "DOC"

    # Rule 4 — U1 + U2 merge to reach min (=5); EMP sits between them but is
    # content-less, so it is skipped from coverage while its child is recursed.
    u1  = f.node("U1", words=3, parent_path=root_t)
    ec1 = f.node("EC1", words=8, parent_path=f"{root_t}{_SEP}EMP")
    emp = f.node("EMP", words=0, parent_path=root_t, children=[ec1])
    u2  = f.node("U2", words=3, parent_path=root_t)

    # Rule 5 — normal node, with a child (recursion under a content node).
    c1  = f.node("C1", words=8, parent_path=f"{root_t}{_SEP}U3")
    u3  = f.node("U3", words=10, parent_path=root_t, children=[c1])

    # Rule 2 — atomic table.
    tbl = f.node("TBL", content="| a | b |\n| - | - |", parent_path=root_t)

    # Rule 3 — overflow: 30 words > budget (max 20 − breadcrumb) → 2 parts.
    big = f.node("BIG", words=30, parent_path=root_t)

    root = f.node(root_t, words=0, children=[u1, emp, u2, u3, tbl, big])
    refs = {"root": root, "U1": u1, "EMP": emp, "EC1": ec1, "U2": u2,
            "U3": u3, "C1": c1, "TBL": tbl, "BIG": big}
    return HierarchyTree(doc_id=_DOC_ID, root=root), refs


def _run():
    tree, refs = _build_tree()
    chunks = _make_chunker().chunk(tree)
    covers = [c.metadata["covered_node_ids"] for c in chunks]
    return chunks, covers, refs


# -- Rule 4: underflow merge covers only the content-bearing siblings -------

def test_underflow_merge_covers_merged_siblings_only():
    chunks, covers, r = _run()
    merged = next(c for c in chunks
                  if c.metadata["covered_node_ids"] == [r["U1"].node_id, r["U2"].node_id])
    assert merged.metadata["covered_node_paths"] == [
        r["U1"].breadcrumb_path, r["U2"].breadcrumb_path]


def test_contentless_sibling_excluded_from_coverage():
    _, covers, r = _run()
    flat = [nid for cov in covers for nid in cov]
    assert r["EMP"].node_id not in flat       # content-less, skipped by the merge
    assert r["root"].node_id not in flat      # empty parent, never chunked


def test_recursion_under_contentless_sibling():
    _, covers, r = _run()
    assert [r["EC1"].node_id] in covers        # EMP's child still chunked


# -- Rules 2 / 5: single-node coverage -------------------------------------

def test_normal_and_table_and_child_cover_single_node():
    _, covers, r = _run()
    assert [r["U3"].node_id] in covers          # Rule 5 normal
    assert [r["C1"].node_id] in covers          # recursion under a content node
    assert [r["TBL"].node_id] in covers         # Rule 2 atomic table


# -- Rule 3: overflow parts each cover the single node ----------------------

def test_overflow_parts_each_cover_the_node():
    chunks, covers, r = _run()
    big_chunks = [c for c in chunks
                  if c.metadata["covered_node_ids"] == [r["BIG"].node_id]]
    assert len(big_chunks) == 2                 # split into 2 parts
    assert all(c.metadata["total_parts"] == 2 for c in big_chunks)


# -- Whole-tree partition --------------------------------------------------

def test_coverage_is_complete_partition_of_content_nodes():
    _, covers, r = _run()
    flat = [nid for cov in covers for nid in cov]
    content_ids = {r[k].node_id for k in ("U1", "U2", "EC1", "U3", "C1", "TBL", "BIG")}
    assert set(flat) == content_ids
    # every content node covered exactly once, except BIG (split into 2 parts)
    for k in ("U1", "U2", "EC1", "U3", "C1", "TBL"):
        assert flat.count(r[k].node_id) == 1
    assert flat.count(r["BIG"].node_id) == 2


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
