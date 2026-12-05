"""Modules for document chunking strategies.

Provides the interchangeable chunking strategies evaluated in the thesis:
  - FixedSizeChunker (B1, naive sliding window)
  - RecursiveChunker (B2, recursive text splitter with tokenizer cost)
  - HeaderChunker (B3, 8-level ATX header split + recursive size cap)
  - HierarchicalChunker (B4, legacy top-down DFS chunker)
  - AdaptiveHierarchicalChunker (P, bottom-up DFS chunker with 3 laws)
  - AdaptiveNoL1Chunker (ablation without Law 1: absorption depth limit)
  - AdaptiveNoL2Chunker (ablation without Law 2: balanced split strategy)
  - AdaptiveNoL3Chunker (ablation without Law 3: context anchoring)
  - AdaptiveNoLawsChunker (ablation with all 3 laws disabled)
"""
from __future__ import annotations

from core.interfaces.base_chunker import BaseChunker
from modules.chunking.adaptive_hierarchical_chunker import (
    AdaptiveHierarchicalChunker,
    AdaptiveNoL1Chunker,
    AdaptiveNoL2Chunker,
    AdaptiveNoL3Chunker,
    AdaptiveNoLawsChunker,
)
from modules.chunking.fixed_size_chunker import FixedSizeChunker
from modules.chunking.header_chunker import HeaderChunker
from modules.chunking.hierarchical_chunker import HierarchicalChunker
from modules.chunking.recursive_chunker import RecursiveChunker

__all__ = [
    "BaseChunker",
    "FixedSizeChunker",
    "RecursiveChunker",
    "HeaderChunker",
    "HierarchicalChunker",
    "AdaptiveHierarchicalChunker",
    "AdaptiveNoL1Chunker",
    "AdaptiveNoL2Chunker",
    "AdaptiveNoL3Chunker",
    "AdaptiveNoLawsChunker",
]
