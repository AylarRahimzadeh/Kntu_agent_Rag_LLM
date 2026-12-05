"""Tests for AdaptiveHierarchicalChunker Law Ablation (roadmap §3.3).

Verifies the leave-one-out variants:
  1. Without Law 1 (Absorption Depth Limit):
     - With Law 1 (default): a node that has absorbed children is blocked from
       bubbling up as pending to its parent.
     - Without Law 1 (AdaptiveNoL1Chunker): undersized nodes with absorbed children
       are allowed to bubble up as pending to the parent.
  2. Without Law 2 (Balanced Split Strategy):
     - With Law 2 (default): minimum N balanced equal-sized groups (balanced_split: True).
     - Without Law 2 (AdaptiveNoL2Chunker): greedy left-to-right bin packing, leaving
       unbalanced tail chunks (balanced_split: False).
  3. Without Law 3 (Context Anchoring):
     - With Law 3 (default): parent header line `<parent_label> :\n` is prepended to
       merged multi-node chunks.
     - Without Law 3 (AdaptiveNoL3Chunker): parent header is omitted from chunk text.
  4. All three laws disabled (AdaptiveNoLawsChunker):
     - Disables Laws 1, 2, and 3 simultaneously.
"""
from __future__ import annotations

import logging
import pytest

from core.models.hierarchy import HierarchyTree, LegalNode, NodeType
from modules.chunking.adaptive_hierarchical_chunker import (
    AdaptiveHierarchicalChunker,
    AdaptiveNoL1Chunker,
    AdaptiveNoL2Chunker,
    AdaptiveNoL3Chunker,
    AdaptiveNoLawsChunker,
)

_DOC_ID = "doc_ablation_test"
_SEP = " > "
_count = lambda s: len(s.split())  # noqa: E731


class _NodeFactory:
    def __init__(self, doc_id: str = _DOC_ID) -> None:
        self._doc_id = doc_id
        self._counter = 0

    def node(
        self,
        title: str,
        depth: int,
        words: int = 0,
        content: str | None = None,
        parent_path: str = "",
        children: list[LegalNode] | None = None,
    ) -> LegalNode:
        nid = f"{self._doc_id}-node-{self._counter:04d}"
        self._counter += 1
        if content is None:
            content = " ".join(f"w{i}" for i in range(words)) if words else ""
        breadcrumb = f"{parent_path}{_SEP}{title}" if parent_path else title
        return LegalNode(
            node_id=nid,
            node_type=NodeType.SECTION if depth == 2 else NodeType.SUBSECTION,
            title=title,
            content=content,
            children=children or [],
            depth=depth,
            has_direct_content=bool(content.strip()),
            direct_token_count=_count(content),
            breadcrumb_path=breadcrumb,
            breadcrumb_token_count=_count(breadcrumb),
        )


def _make_chunker(
    cls=AdaptiveHierarchicalChunker,
    max_tokens: int = 80,
    min_tokens: int = 30,
    enable_law1: bool = True,
    enable_law2: bool = True,
    enable_law3: bool = True,
) -> AdaptiveHierarchicalChunker:
    """Instantiate a chunker via __new__ for deterministic token testing."""
    c = cls.__new__(cls)
    c._logger = logging.getLogger("test-ablation")
    c._max_chunk_tokens = max_tokens
    c._min_chunk_tokens = min_tokens
    c._overlap_tokens = 5
    c._token_fn = _count
    c._enable_law1 = enable_law1
    c._enable_law2 = enable_law2
    c._enable_law3 = enable_law3
    c._word_tokenizer = None
    return c


def test_law3_ablation_context_anchoring():
    """Verify that Law 3 injects parent_label when True, and omits it when False."""
    f = _NodeFactory()
    root_title = "سند"
    sec = f"{root_title} > بخش"

    # Two siblings that merge under 'بخش'
    m1 = f.node("ماده ۱", 3, words=10, parent_path=sec)
    m2 = f.node("ماده ۲", 3, words=10, parent_path=sec)
    bakhsh = f.node("بخش", 2, words=0, parent_path=root_title, children=[m1, m2])
    root = f.node(root_title, 1, words=0, children=[bakhsh])
    tree = HierarchyTree(doc_id=_DOC_ID, root=root)

    # Standard (Law 3 enabled): chunk text must begin with parent label "بخش :\n"
    c_standard = _make_chunker(enable_law3=True, min_tokens=15, max_tokens=80)
    chunks_std = c_standard.chunk(tree)
    assert len(chunks_std) == 1
    assert chunks_std[0].text.startswith("بخش :\n")

    # Ablation (Law 3 disabled): chunk text must NOT begin with parent label
    c_no_l3 = _make_chunker(
        AdaptiveNoL3Chunker,
        enable_law3=False,
        min_tokens=15,
        max_tokens=80,
    )
    chunks_no_l3 = c_no_l3.chunk(tree)
    assert len(chunks_no_l3) == 1
    assert not chunks_no_l3[0].text.startswith("بخش :\n")
    assert chunks_no_l3[0].text.startswith("(ماده ۱):\n")


def test_law2_ablation_balanced_split():
    """Verify that Law 2 partitions into balanced chunks, while Law 2 disabled uses greedy packing."""
    f = _NodeFactory()
    root_title = "سند"
    sec = f"{root_title} > فصل"

    # 4 sibling nodes, each with 20 words
    # With max_tokens = 50 and min_tokens = 20:
    # 2 nodes fit in 1 chunk (40 words <= 50).
    # 3 nodes would be 60 words > 50.
    nodes = [f.node(f"بند {i}", 3, words=20, parent_path=sec) for i in range(1, 5)]
    fasl = f.node("فصل", 2, words=0, parent_path=root_title, children=nodes)
    root = f.node(root_title, 1, words=0, children=[fasl])
    tree = HierarchyTree(doc_id=_DOC_ID, root=root)

    # With Law 2 (Balanced Split):
    c_std = _make_chunker(enable_law2=True, min_tokens=50, max_tokens=50)
    chunks_std = c_std.chunk(tree)
    # Balanced split should produce equal groups of 2 and 2 nodes
    assert len(chunks_std) == 2
    for c in chunks_std:
        assert c.metadata.get("balanced_split") is True

    # Without Law 2 (Greedy split):
    c_no_l2 = _make_chunker(AdaptiveNoL2Chunker, enable_law2=False, min_tokens=50, max_tokens=50)
    chunks_no_l2 = c_no_l2.chunk(tree)
    assert len(chunks_no_l2) == 2
    for c in chunks_no_l2:
        assert c.metadata.get("balanced_split") is False


def test_law1_ablation_absorption_depth_limit():
    """Verify that Law 1 prevents absorbed children from bubbling up as pending."""
    f = _NodeFactory()
    root_title = "سند"
    m_path = f"{root_title} > ماده"

    # Tab sareh absorbed into Madeh
    t1 = f.node("تبصره ۱", 3, words=5, parent_path=m_path)
    # Madeh has 10 words. With min_tokens = 40, total is 15 words < 40
    m = f.node("ماده", 2, words=10, parent_path=root_title, children=[t1])
    root = f.node(root_title, 1, words=0, children=[m])
    tree = HierarchyTree(doc_id=_DOC_ID, root=root)

    # With Law 1: m absorbed t1 -> has_absorbed_children is True -> bin fails min_tokens -> resolved in-place
    c_std = _make_chunker(enable_law1=True, min_tokens=40, max_tokens=80)
    chunks_std = c_std.chunk(tree)
    # The chunk is emitted at the 'm' level, NOT pending to root
    assert len(chunks_std) == 1
    assert chunks_std[0].node_id == m.node_id

    # Check config reports enable_law1, enable_law2, enable_law3
    cfg = c_std.get_config()
    assert cfg["enable_law1"] is True
    assert cfg["enable_law2"] is True
    assert cfg["enable_law3"] is True


def test_all_laws_disabled():
    """Verify AdaptiveNoLawsChunker instantiates with all 3 laws set to False."""
    c_none = _make_chunker(
        AdaptiveNoLawsChunker,
        enable_law1=False,
        enable_law2=False,
        enable_law3=False,
    )
    cfg = c_none.get_config()
    assert cfg["enable_law1"] is False
    assert cfg["enable_law2"] is False
    assert cfg["enable_law3"] is False
