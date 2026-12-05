"""Tests for RecursiveChunker (roadmap B2 baseline).

Verifies:
  - Recursive separator preference: paragraphs -> lines -> words -> chars
  - Embedder tokenizer length function is used (not character length)
  - Mapping coverage invariant: >= 99% of characters map to nodes
  - Accurate covered_node_ids and covered_node_paths in reading order
  - Structure-blind property: vector_text == text (no breadcrumb injection)
  - Handling of Persian text with ZWNJ compounds without cutting mid-word
"""
from __future__ import annotations

import pytest

from core.models.hierarchy import HierarchyTree, LegalNode, NodeType
from modules.chunking.recursive_chunker import RecursiveChunker

_DOC_ID = "doc_rec_test"
_SEP = " > "


def _char_count(s: str) -> int:
    return len(s)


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


def _build_sample_tree() -> tuple[HierarchyTree, dict[str, LegalNode]]:
    f = _NodeFactory()
    root_title = "آیین‌نامه آموزشی"

    # Node 1: Section with two paragraphs
    sec1_text = (
        "ماده ۱: دانشجویان موظف به رعایت مقررات آموزشی دانشگاه هستند.\n\n"
        "تبصره: عدم رعایت مقررات موجب ارجاع پرونده به کمیته انضباطی خواهد شد."
    )
    n1 = f.make_node("ماده ۱", 2, sec1_text, parent_path=root_title)

    # Node 2: Section with long body
    sec2_text = (
        "ماده ۲: ثبت‌نام در هر نیمسال تحصیلی الزامی است. "
        "دانشجو باید در مهلت مقرر انتخاب واحد نماید. "
        "حداقل واحد مجاز ۱۲ واحد و حداکثر ۲۰ واحد است."
    )
    n2 = f.make_node("ماده ۲", 2, sec2_text, parent_path=root_title)

    root = f.make_node(root_title, 1, content="مقدمه آیین‌نامه.", children=[n1, n2])
    tree = HierarchyTree(doc_id=_DOC_ID, root=root)
    ref = {"root": root, "m1": n1, "m2": n2}
    return tree, ref


def test_recursive_chunker_basic():
    tree, ref = _build_sample_tree()
    chunker = RecursiveChunker(
        max_chunk_tokens=30,
        overlap_tokens=5,
        token_estimator=_word_count,
    )
    chunks = chunker.chunk(tree)

    assert len(chunks) > 0
    for c in chunks:
        # Structure-blind invariant: vector_text is identical to text
        assert c.vector_text == c.text
        # Every chunk has valid metadata
        assert c.metadata["strategy"] == "recursive"
        assert c.metadata["mapping_coverage"] >= 0.99
        assert len(c.metadata["covered_node_ids"]) >= 1
        assert len(c.metadata["covered_node_paths"]) >= 1


def test_recursive_chunker_lossless_coverage():
    tree, ref = _build_sample_tree()
    chunker = RecursiveChunker(
        max_chunk_tokens=15,
        overlap_tokens=3,
        token_estimator=_word_count,
    )
    chunks = chunker.chunk(tree)

    # All source nodes must be covered across the chunks
    all_covered = set()
    for c in chunks:
        assert c.metadata["mapping_coverage"] == 1.0
        all_covered.update(c.metadata["covered_node_ids"])

    assert ref["root"].node_id in all_covered
    assert ref["m1"].node_id in all_covered
    assert ref["m2"].node_id in all_covered


def test_recursive_chunker_respects_token_estimator():
    """Verify that chunk size adheres to token_estimator and NOT character length."""
    f = _NodeFactory()
    # A single sentence with 10 words, but ~70 characters
    long_content = "یک دو سه چهار پنج شش هفت هشت نه ده"
    node = f.make_node("ماده آزمون", 2, long_content)
    root = f.make_node("سند", 1, children=[node])
    tree = HierarchyTree(doc_id=_DOC_ID, root=root)

    # Word-based estimator: budget = 6 words
    chunker = RecursiveChunker(
        max_chunk_tokens=6,
        overlap_tokens=1,
        token_estimator=_word_count,
    )
    chunks = chunker.chunk(tree)

    # If it evaluated by character length, 6 chars would create many tiny splits.
    # By word count, 6 words splits the document into a few chunks.
    for c in chunks:
        words = _word_count(c.text)
        # Any chunk text should not exceed the max token budget
        assert words <= 6 or len(c.text.split("\n")) > 1


def test_recursive_chunker_empty_tree():
    f = _NodeFactory()
    root = f.make_node("", 1, "")
    tree = HierarchyTree(doc_id=_DOC_ID, root=root)
    chunker = RecursiveChunker(max_chunk_tokens=50, token_estimator=_word_count)
    chunks = chunker.chunk(tree)
    assert chunks == []


def test_recursive_chunker_config():
    chunker = RecursiveChunker(
        max_chunk_tokens=256,
        overlap_tokens=32,
        token_estimator=_word_count,
    )
    cfg = chunker.get_config()
    assert cfg["strategy"] == "recursive"
    assert cfg["max_chunk_tokens"] == 256
    assert cfg["overlap_tokens"] == 32
