"""Tests for HeaderChunker (roadmap B3 baseline: markdown-header splitter + recursive cap).

Verifies:
  - Header split over ATX levels
  - With-breadcrumb vs without-breadcrumb variants (Law 3 approximation check)
  - Recursive size cap splitting oversized sections
  - Undersized sections remain unmerged (honest baseline gap vs AHC)
  - Mapping coverage == 1.0 and covered_node_ids manifest accuracy
"""
from __future__ import annotations

import pytest

from core.models.hierarchy import HierarchyTree, LegalNode, NodeType
from modules.chunking.header_chunker import HeaderChunker

_DOC_ID = "doc_header_test"
_SEP = " > "


def _word_count(s: str) -> int:
    return len(s.split())


class _NodeFactory:
    def __init__(self, doc_id: str = _DOC_ID) -> None:
        self._doc_id = doc_id
        self._counter = 0

    def make_node(
        self,
        title: str,
        depth: int,
        content: str = "",
        parent_path: str = "",
        children: list[LegalNode] | None = None,
    ) -> LegalNode:
        nid = f"{self._doc_id}-node-{self._counter:04d}"
        self._counter += 1
        breadcrumb = f"{parent_path}{_SEP}{title}" if parent_path else title
        return LegalNode(
            node_id=nid,
            node_type=NodeType.SECTION if depth == 2 else NodeType.DOCUMENT,
            title=title,
            content=content,
            children=children or [],
            depth=depth,
            has_direct_content=bool(content.strip()),
            direct_token_count=len(content.split()),
            breadcrumb_path=breadcrumb,
            breadcrumb_token_count=len(breadcrumb.split()),
        )


def _build_test_tree() -> tuple[HierarchyTree, dict[str, LegalNode]]:
    f = _NodeFactory()
    root_title = "آیین‌نامه آموزشی"

    # Small section: 5 words
    n1 = f.make_node("ماده ۱", 2, "شرایط عمومی پذیرش دانشجو در دانشگاه.", parent_path=root_title)

    # Large section: 25 words
    long_content = (
        "ماده ۲: دانشجوی مشروط دانشجویی است که معدل کل نمرات او در یک نیمسال کمتر از دوازده باشد. "
        "در این صورت در نیمسال بعد نمی‌تواند بیش از چهارده واحد انتخاب کند. "
        "چنانچه این وضعیت سه نیمسال متوالی تکرار شود دانشجو از ادامه تحصیل محروم می‌گردد."
    )
    n2 = f.make_node("ماده ۲", 2, long_content, parent_path=root_title)

    root = f.make_node(root_title, 1, content="مقدمه کلی.", children=[n1, n2])
    tree = HierarchyTree(doc_id=_DOC_ID, root=root)
    refs = {"root": root, "m1": n1, "m2": n2}
    return tree, refs


def test_header_chunker_with_breadcrumb():
    tree, refs = _build_test_tree()
    chunker = HeaderChunker(
        max_chunk_tokens=50,
        with_breadcrumb=True,
        token_estimator=_word_count,
    )
    chunks = chunker.chunk(tree)

    assert len(chunks) >= 3
    for c in chunks:
        # With-breadcrumb variant prefixes node.breadcrumb_path
        assert c.vector_text.startswith(f"{c.hierarchy_path}:\n")
        assert c.metadata["strategy"] == "header_with_breadcrumb"
        assert c.metadata["mapping_coverage"] == 1.0
        assert len(c.metadata["covered_node_ids"]) == 1


def test_header_chunker_without_breadcrumb():
    tree, refs = _build_test_tree()
    chunker = HeaderChunker(
        max_chunk_tokens=50,
        with_breadcrumb=False,
        token_estimator=_word_count,
    )
    chunks = chunker.chunk(tree)

    assert len(chunks) >= 3
    for c in chunks:
        # Without-breadcrumb variant leaves vector_text == text
        assert c.vector_text == c.text
        assert c.metadata["strategy"] == "header_without_breadcrumb"
        assert c.metadata["mapping_coverage"] == 1.0


def test_header_chunker_recursive_size_cap():
    tree, refs = _build_test_tree()
    # Setting max_chunk_tokens to 10 tokens forces section 2 (which has 25 words) to split
    chunker = HeaderChunker(
        max_chunk_tokens=10,
        overlap_tokens=2,
        with_breadcrumb=True,
        token_estimator=_word_count,
    )
    chunks = chunker.chunk(tree)

    # Section 2 should have produced multiple parts
    m2_chunks = [c for c in chunks if refs["m2"].node_id in c.metadata["covered_node_ids"]]
    assert len(m2_chunks) > 1

    for c in m2_chunks:
        assert c.metadata["total_parts"] > 1
        assert "part" in c.metadata
        assert c.metadata["covered_node_ids"] == [refs["m2"].node_id]


def test_header_chunker_no_underflow_merging():
    """Unlike AHC, header chunker does not merge small sections under a shared parent."""
    tree, refs = _build_test_tree()
    chunker = HeaderChunker(
        max_chunk_tokens=100,
        token_estimator=_word_count,
    )
    chunks = chunker.chunk(tree)

    # Each non-empty node remains its own standalone chunk
    m1_chunks = [c for c in chunks if refs["m1"].node_id in c.metadata["covered_node_ids"]]
    assert len(m1_chunks) == 1
    assert m1_chunks[0].metadata["covered_node_ids"] == [refs["m1"].node_id]


def test_header_chunker_get_config():
    c_with = HeaderChunker(max_chunk_tokens=200, with_breadcrumb=True, token_estimator=_word_count)
    assert c_with.get_config()["strategy"] == "header_with_breadcrumb"
    assert c_with.get_config()["max_chunk_tokens"] == 200

    c_without = HeaderChunker(max_chunk_tokens=200, with_breadcrumb=False, token_estimator=_word_count)
    assert c_without.get_config()["strategy"] == "header_without_breadcrumb"
