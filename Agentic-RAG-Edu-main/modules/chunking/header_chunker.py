from __future__ import annotations

import re
from typing import Any, Callable, Optional

from core.interfaces.base_chunker import BaseChunker
from core.models.document import Chunk
from core.models.hierarchy import HierarchyTree, LegalNode
from modules.chunking.recursive_chunker import (
    split_text_with_spans,
)
from modules.ingestion.hierarchy_extractor import default_estimate_tokens
from utils.config_loader import load_config
from utils.logger import get_logger_from_config


class HeaderChunker(BaseChunker):
    """Markdown-header-splitter + recursive size-cap baseline (roadmap B3).

    Parent contract: ``core/interfaces/base_chunker.py``

    This is the baseline the chunker spec (§7) contrasts the adaptive chunker
    against: "split on the 8 header levels, cap each section with a recursive
    splitter" — i.e. LangChain ``MarkdownHeaderTextSplitter`` over all 8
    levels, followed by a recursive size cap, reimplemented directly on the
    normalised ``HierarchyTree`` instead of importing LangChain (same
    dependency-pin rationale as :class:`RecursiveChunker`: the project's
    ``numpy==1.26.4`` / ``chromadb==0.5.0`` pins stay untouched and the code
    runs offline).

    Operating directly on the tree makes the "external" remapping trivial *and
    exact*: each section *is* a ``LegalNode``, so no post-hoc character
    search is needed — the roadmap's ≥ 99% ``mapping_coverage`` gate holds by
    construction (stored per chunk as ``1.0`` for audit parity with B2).

    Algorithm
    ---------
    1. **Header split** — pre-order walk; every node's title starts a new
       section, its direct content belongs to that section (exactly
       ``MarkdownHeaderTextSplitter`` semantics: ``#`` level decides the
       header metadata key, every node is its own section).
    2. **Size cap** — each section is capped with the *same* recursive
       splitter (``split_text_with_spans``) and tokenizer length function as
       B2.  Sections that fit are one chunk; oversized sections split with
       overlap.  No floor/min merging: a one-line section is a one-line
       chunk (spec §7 row 1 — the honest gap this baseline exposes).
    3. **Breadcrumb prefix (variant)** — controlled by ``with_breadcrumb``:
       ``True`` prepends the section node's own ``breadcrumb_path`` to
       ``vector_text`` (the with-breadcrumb variant, approximating AHC's
       Law 3 per spec §7 row 6); ``False`` leaves ``vector_text == text``
       (the without-breadcrumb variant, i.e. spec §4's "Law-3-off" ablation
       reference).  ``text`` itself is identical in both variants.
       Note the deliberate difference from AHC: merged chunks never occur
       here (one chunk covers at most one node), so the Law 3 *parent-path*
       breadcrumb of multi-node merges has no analogue — that is Law 3
       proper, not this approximation.

    What it does NOT have (spec §7 rows 1–5, 8–9)
    ---------------------------------------------
    No ``min`` floor, no vertical absorption of children into parents
    (sections stay at their own level), no Law 1 cascade guard, no Law 2
    balanced tail handling (a trailing fragment below any floor strands as
    its own chunk), no table atomicity, no breadcrumb-deducted budgets for
    the content (the cap applies to raw text; the with-breadcrumb variant
    does *not* re-deduct the breadcrumb cost, so ``vector_text`` may exceed
    the cap by the breadcrumb — the honest damage Phase 3.4 logs).

    Attributes:
        _max_chunk_tokens: Hard token ceiling per chunk (content cap).
        _overlap_tokens: Token overlap between consecutive cap-splits.
        _separators: Ordered separators for the recursive size cap.
        _with_breadcrumb: Whether ``vector_text`` carries the breadcrumb.
        _token_fn: Token-estimation callable ``(text: str) -> int``.
    """

    # All 8 ATX levels — the header-split half of B3.
    HEADER_LEVELS: tuple[int, ...] = (1, 2, 3, 4, 5, 6, 7, 8)

    def __init__(
        self,
        max_chunk_tokens: Optional[int] = None,
        overlap_tokens: Optional[int] = None,
        separators: Optional[list[str]] = None,
        with_breadcrumb: bool = True,
        token_estimator: Optional[Callable[[str], int]] = None,
        config_override: Optional[dict[str, Any]] = None,
    ) -> None:
        """Initialise the chunker, reading overrides from ``config/settings.yaml``.

        Args:
            max_chunk_tokens: Hard token ceiling per chunk.  When None, falls back
                to ``chunking.max_chunk_tokens`` in settings.yaml (default 512).
            overlap_tokens: Overlap for the recursive size cap.  When None, falls
                back to ``chunking.overlap_tokens`` in settings.yaml (default 64).
            separators: Ordered separators for the size cap, coarse to fine.
                Defaults to LangChain's ``["\\n\\n", "\\n", " ", ""]``.
            with_breadcrumb: When ``True``, ``vector_text`` is prefixed with
                the section's own breadcrumb (with-breadcrumb variant).
                Overridden by ``chunking.header_with_breadcrumb`` when present.
            token_estimator: Optional callable ``(text: str) -> int``.  When
                ``None``, falls back to ``max(1, len(text) // 4)``.  Production
                code must inject the active embedding model's real tokenizer
                (roadmap §7 row 7: with the default character length the cap
                would split Persian mid-word and miscount the model budget).
            config_override: Optional dictionary of configuration overrides.
        """
        self._config: dict[str, Any] = load_config()
        self._logger = get_logger_from_config(self._config, __name__)

        cfg: dict[str, Any] = dict(self._config.get("chunking", {}))
        if config_override:
            cfg.update({k: v for k, v in config_override.items() if v is not None})

        if max_chunk_tokens is not None:
            self._max_chunk_tokens = int(max_chunk_tokens)
        else:
            self._max_chunk_tokens = int(cfg.get("max_chunk_tokens", 512))

        if overlap_tokens is not None:
            self._overlap_tokens = max(0, int(overlap_tokens))
        else:
            self._overlap_tokens = max(0, int(cfg.get("overlap_tokens", 64)))

        if separators is None:
            from modules.chunking.recursive_chunker import DEFAULT_SEPARATORS
            self._separators: list[str] = list(DEFAULT_SEPARATORS)
        else:
            self._separators = list(separators)
        self._with_breadcrumb: bool = bool(
            cfg.get("header_with_breadcrumb", with_breadcrumb)
        )
        self._token_fn: Callable[[str], int] = (
            token_estimator if token_estimator is not None else default_estimate_tokens
        )

    # ------------------------------------------------------------------
    # BaseChunker contract
    # ------------------------------------------------------------------

    def chunk(self, tree: HierarchyTree) -> list[Chunk]:
        """Split each header section, then cap with the recursive splitter.

        Args:
            tree: Fully normalised ``HierarchyTree`` from ``IngestionPipeline``.

        Returns:
            Ordered list of ``Chunk`` objects in document reading order.
            Empty when the document has no title and no content anywhere.
        """
        self._logger.debug(
            "Header chunking doc_id=%s with_breadcrumb=%s",
            tree.doc_id, self._with_breadcrumb,
        )
        chunks: list[Chunk] = []
        for node in self._iter_nodes(tree.root):
            if not node.title.strip() and not node.has_direct_content:
                continue
            section_text = self._section_text(node)
            if not section_text.strip():
                continue
            if self._token_fn(section_text) <= self._max_chunk_tokens:
                chunks.append(self._make_chunk(node, tree.doc_id, section_text, 1, 1))
                continue
            # Size cap — same recursive splitter and tokenizer as B2.
            spans = split_text_with_spans(
                section_text, 0, self._separators,
                self._token_fn, self._max_chunk_tokens, self._overlap_tokens,
            )
            n = sum(1 for s in spans if s.text.strip()) or 1
            part = 0
            for span in spans:
                if not span.text.strip():
                    continue
                part += 1
                chunks.append(
                    self._make_chunk(node, tree.doc_id, span.text, part, n)
                )
        self._logger.debug(
            "Produced %d header chunks for doc_id=%s", len(chunks), tree.doc_id
        )
        return chunks

    def get_config(self) -> dict[str, Any]:
        """Return the active configuration parameters of this chunker.

        Returns:
            Dict with keys: ``strategy``, ``max_chunk_tokens``,
            ``overlap_tokens``, ``with_breadcrumb``, ``separators``.
        """
        strategy = (
            "header_with_breadcrumb" if self._with_breadcrumb
            else "header_without_breadcrumb"
        )
        return {
            "strategy": strategy,
            "max_chunk_tokens": self._max_chunk_tokens,
            "overlap_tokens": self._overlap_tokens,
            "with_breadcrumb": self._with_breadcrumb,
            "separators": list(self._separators),
        }

    # ------------------------------------------------------------------
    # Section rendering
    # ------------------------------------------------------------------

    @staticmethod
    def _iter_nodes(node: LegalNode):
        """Pre-order traversal yielding every node in the subtree, root first."""
        yield node
        for child in node.children:
            yield from HeaderChunker._iter_nodes(child)

    @staticmethod
    def _section_text(node: LegalNode) -> str:
        """A section's text: title line plus verbatim direct content.

        Mirrors ``MarkdownHeaderTextSplitter`` output shape (heading text kept
        with its section body).  The reconstructed Markdown header markers are
        *not* reintroduced — ``LegalNode.title`` is already ``#``-stripped —
        and body text stays verbatim so the size cap sees the real breaks.
        """
        title = node.title.strip()
        if node.has_direct_content:
            return f"{title}\n{node.content}" if title else node.content
        return title

    # ------------------------------------------------------------------
    # Chunk factory
    # ------------------------------------------------------------------

    def _make_chunk(
        self, node: LegalNode, doc_id: str, text: str, part: int, total_parts: int
    ) -> Chunk:
        """Construct one ``Chunk`` for a (possibly capped part of a) section.

        ``text`` is identical in both breadcrumb variants; only
        ``vector_text`` differs.  ``covered_node_ids`` is exactly ``[node]`` —
        one chunk never spans nodes — so ``mapping_coverage`` is ``1.0`` by
        construction (stored for audit parity with B2's remapping gate).
        """
        vector_text = (
            f"{node.breadcrumb_path}:\n{text}" if self._with_breadcrumb else text
        )
        extra = {"part": part, "total_parts": total_parts} if total_parts > 1 else {}
        return Chunk(
            chunk_id=(
                f"{node.node_id}-header-{part}"
                if total_parts > 1 else f"{node.node_id}-chunk-1"
            ),
            doc_id=doc_id,
            text=text,
            hierarchy_path=node.breadcrumb_path,
            level=node.depth,
            node_id=node.node_id,
            metadata={
                "strategy": (
                    "header_with_breadcrumb" if self._with_breadcrumb
                    else "header_without_breadcrumb"
                ),
                "mapping_coverage": 1.0,
                "node_type": node.node_type.value,
                **extra,
                "covered_node_ids": [node.node_id],
                "covered_node_paths": [node.breadcrumb_path],
            },
            vector_text=vector_text,
        )


#: Re-exported so callers can distinguish the two mandated B3 runs without
#: importing the class twice.
HEADER_STRATEGIES: tuple[str, str] = (
    "header_with_breadcrumb",
    "header_without_breadcrumb",
)

#: Heading-detection regex used only by the parity helper below (the chunker
#: itself walks the tree; this exists to document the 8-level claim).
_HEADING_RE = re.compile(r"^(#{1,8})\s+(.+)$")
