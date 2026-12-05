"""Provenance tests for AdaptiveHierarchicalChunker.covered_node_ids.

These tests verify that every chunk carries an accurate ``covered_node_ids``
manifest — the exact set of source nodes whose content is materially present in
the chunk — across all four storage forms the chunker can produce:

    Form 1  single node              (no children, big enough to stand alone)
    Form 2  horizontal merge         (siblings bin-packed under a parent)
    Form 3  vertical absorption      (a node absorbs small children, emitted solo)
    Form 4  combined + residue       (merged siblings that each absorbed children)

The manifest is what the evaluation harness uses to map a gold node onto the
chunk(s) that contain it, so its correctness is load-bearing for every
retrieval metric.

The chunker's ``__init__`` hard-requires hazm (for overflow word-splitting),
which is not present in the local/dev environment.  Since none of these cases
trigger an overflow split, we bypass ``__init__`` via ``__new__`` and inject a
deterministic word-count token estimator instead.
"""
from __future__ import annotations

import logging

try:
    import pytest
except ImportError:  # allow standalone execution without pytest installed
    class _PytestShim:  # minimal shim: @pytest.fixture() becomes a no-op decorator
        @staticmethod
        def fixture(*_a, **_k):
            def deco(fn):
                return fn
            return deco
    pytest = _PytestShim()  # type: ignore

from core.models.hierarchy import HierarchyTree, LegalNode, NodeType
from modules.chunking.adaptive_hierarchical_chunker import AdaptiveHierarchicalChunker

# Deterministic, hazm-free token model: one token per whitespace-delimited word.
_count = lambda s: len(s.split())  # noqa: E731


def _make_chunker(max_tokens: int = 80, min_tokens: int = 30) -> AdaptiveHierarchicalChunker:
    """Build a chunker without running __init__ (avoids the hazm requirement)."""
    c = AdaptiveHierarchicalChunker.__new__(AdaptiveHierarchicalChunker)
    c._logger = logging.getLogger("test-adaptive")
    c._max_chunk_tokens = max_tokens
    c._min_chunk_tokens = min_tokens
    c._overlap_tokens = 5
    c._token_fn = _count
    c._word_tokenizer = None  # only used by overflow splits, not exercised here
    return c


# ---------------------------------------------------------------------------
# Tree builder
# ---------------------------------------------------------------------------

_DOC_ID = "docX"
_SEP = " > "


class _NodeFactory:
    """Builds LegalNodes with auto-assigned ids and computed breadcrumb fields."""

    def __init__(self) -> None:
        self._counter = 0

    def node(
        self,
        title: str,
        depth: int,
        node_type: NodeType,
        words: int = 0,
        parent_path: str = "",
        children: list[LegalNode] | None = None,
    ) -> LegalNode:
        nid = f"{_DOC_ID}-node-{self._counter:04d}"
        self._counter += 1
        content = " ".join(f"w{i}" for i in range(words)) if words else ""
        breadcrumb = f"{parent_path}{_SEP}{title}" if parent_path else title
        return LegalNode(
            node_id=nid,
            node_type=node_type,
            title=title,
            content=content,
            children=children or [],
            depth=depth,
            has_direct_content=bool(content.strip()),
            direct_token_count=_count(content),
            breadcrumb_path=breadcrumb,
            breadcrumb_token_count=_count(breadcrumb),
        )


def _build_tree() -> tuple[HierarchyTree, dict[str, LegalNode]]:
    """A tree exercising all four covered-node forms. Returns (tree, by_title)."""
    f = _NodeFactory()
    root_title = "سند"

    # Form 1 — single standalone node.
    m1 = f.node("ماده ۱", 2, NodeType.SECTION, words=35, parent_path=root_title)

    # Form 2 — horizontal merge of two small siblings under an empty section.
    secA = "سند > بخش الف"
    m2 = f.node("ماده ۲", 3, NodeType.SUBSECTION, words=15, parent_path=secA)
    m3 = f.node("ماده ۳", 3, NodeType.SUBSECTION, words=20, parent_path=secA)
    bakhsh_alef = f.node("بخش الف", 2, NodeType.SECTION, words=0,
                         parent_path=root_title, children=[m2, m3])

    # Form 3 — vertical absorption: ماده ۴ absorbs two تبصره, emitted solo.
    m4_path = "سند > ماده ۴"
    t41 = f.node("تبصره ۱", 3, NodeType.SUBSECTION, words=8, parent_path=m4_path)
    t42 = f.node("تبصره ۲", 3, NodeType.SUBSECTION, words=8, parent_path=m4_path)
    m4 = f.node("ماده ۴", 2, NodeType.SECTION, words=25,
                parent_path=root_title, children=[t41, t42])

    # Form 4 — combined: two siblings that each absorbed a child, then merged.
    secB = "سند > بخش ب"
    m5_path = f"{secB}{_SEP}ماده ۵"
    t51 = f.node("تبصره ۱", 4, NodeType.DIVISION, words=8, parent_path=m5_path)
    m5 = f.node("ماده ۵", 3, NodeType.SUBSECTION, words=12,
                parent_path=secB, children=[t51])
    m6_path = f"{secB}{_SEP}ماده ۶"
    t61 = f.node("تبصره ۱", 4, NodeType.DIVISION, words=8, parent_path=m6_path)
    m6 = f.node("ماده ۶", 3, NodeType.SUBSECTION, words=12,
                parent_path=secB, children=[t61])
    bakhsh_be = f.node("بخش ب", 2, NodeType.SECTION, words=0,
                       parent_path=root_title, children=[m5, m6])

    root = f.node(root_title, 1, NodeType.DOCUMENT, words=0,
                  children=[m1, bakhsh_alef, m4, bakhsh_be])

    by_title = {
        "ماده ۱": m1, "ماده ۲": m2, "ماده ۳": m3, "ماده ۴": m4,
        "تبصره ۱/۴": t41, "تبصره ۲/۴": t42,
        "ماده ۵": m5, "تبصره ۱/۵": t51, "ماده ۶": m6, "تبصره ۱/۶": t61,
    }
    return HierarchyTree(doc_id=_DOC_ID, root=root), by_title


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

@pytest.fixture()
def chunked():
    tree, by_title = _build_tree()
    chunks = _make_chunker().chunk(tree)
    return chunks, by_title


def _find_chunk(chunks, anchor_node_id):
    """Return the chunk whose node_id (anchor) matches, or None."""
    return next((c for c in chunks if c.node_id == anchor_node_id), None)


def _covered(chunk) -> set[str]:
    return set(chunk.metadata.get("covered_node_ids", []))


def test_every_chunk_has_nonempty_manifest(chunked):
    chunks, _ = chunked
    assert chunks, "expected at least one chunk"
    for c in chunks:
        ids = c.metadata.get("covered_node_ids")
        paths = c.metadata.get("covered_node_paths")
        assert ids, f"chunk {c.chunk_id} has empty covered_node_ids"
        assert paths and len(paths) == len(ids), (
            f"chunk {c.chunk_id} ids/paths length mismatch"
        )
        # The anchor node must always appear in its own manifest.
        assert c.node_id in ids, f"anchor {c.node_id} missing from its manifest"


def test_partition_completeness(chunked):
    """Every content-bearing node is covered by exactly one chunk (a partition)."""
    chunks, by_title = chunked
    content_nodes = {n.node_id for n in by_title.values()}  # all have content

    all_covered: list[str] = []
    for c in chunks:
        all_covered.extend(c.metadata["covered_node_ids"])

    covered_set = set(all_covered)
    # Completeness: nothing lost.
    assert content_nodes <= covered_set, (
        f"missing nodes: {content_nodes - covered_set}"
    )
    # Disjointness: no content node counted twice across chunks.
    assert len(all_covered) == len(covered_set), (
        f"a node was covered by >1 chunk: {all_covered}"
    )
    # The empty root/sections must NOT be covered (no materialized content).
    # (content_nodes already excludes them; assert they are absent.)
    assert covered_set == content_nodes


def test_form1_single_node(chunked):
    chunks, t = chunked
    c = _find_chunk(chunks, t["ماده ۱"].node_id)
    assert c is not None
    assert _covered(c) == {t["ماده ۱"].node_id}
    assert "merged_titles" not in c.metadata  # standalone, not a merge


def test_form2_horizontal_merge(chunked):
    chunks, t = chunked
    c = _find_chunk(chunks, t["ماده ۲"].node_id)  # anchor = first sibling
    assert c is not None
    assert _covered(c) == {t["ماده ۲"].node_id, t["ماده ۳"].node_id}
    assert c.metadata.get("merged_titles") == ["ماده ۲", "ماده ۳"]


def test_form3_vertical_absorption(chunked):
    chunks, t = chunked
    c = _find_chunk(chunks, t["ماده ۴"].node_id)
    assert c is not None
    # The two تبصره were absorbed into ماده ۴ and live only in the text;
    # the manifest must still list them.
    assert _covered(c) == {
        t["ماده ۴"].node_id, t["تبصره ۱/۴"].node_id, t["تبصره ۲/۴"].node_id,
    }
    # It is a single-node chunk (path is ماده ۴'s own), so no merged_titles.
    assert "merged_titles" not in c.metadata


def test_form4_combined_merge_with_absorbed_residue(chunked):
    chunks, t = chunked
    c = _find_chunk(chunks, t["ماده ۵"].node_id)  # anchor = first merged sibling
    assert c is not None
    # merged_titles only names the directly-merged siblings...
    assert c.metadata.get("merged_titles") == ["ماده ۵", "ماده ۶"]
    # ...but covered_node_ids must additionally include each sibling's
    # vertically-absorbed child — the case merged_titles cannot express.
    assert _covered(c) == {
        t["ماده ۵"].node_id, t["تبصره ۱/۵"].node_id,
        t["ماده ۶"].node_id, t["تبصره ۱/۶"].node_id,
    }


def test_covered_paths_align_with_ids(chunked):
    """covered_node_paths must be the breadcrumb of the same nodes, same order."""
    chunks, t = chunked
    id_to_path = {n.node_id: n.breadcrumb_path for n in t.values()}
    for c in chunks:
        ids = c.metadata["covered_node_ids"]
        paths = c.metadata["covered_node_paths"]
        for nid, path in zip(ids, paths):
            assert id_to_path[nid] == path
