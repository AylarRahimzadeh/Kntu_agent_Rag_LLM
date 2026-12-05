from __future__ import annotations

from typing import Any, Callable, Optional

# Import directly from hazm.word_tokenizer (bypass hazm.__init__) so that
# python-crfsuite-dependent classes are never loaded at import time.
# WordTokenizer is purely rule/pattern-based and has NO CRF dependency.
# Per design policy: no regex fallback for Persian word tokenization —
# if hazm is missing, fail loudly rather than silently degrade accuracy.
try:
    from hazm.word_tokenizer import WordTokenizer as HazmWordTokenizer
    _HAZM_WORD_TOKENIZER_AVAILABLE = True
except ImportError:
    _HAZM_WORD_TOKENIZER_AVAILABLE = False

from core.constants import BREADCRUMB_SEP as _BREADCRUMB_SEP
from core.interfaces.base_chunker import BaseChunker
from core.models.document import Chunk
from core.models.hierarchy import HierarchyTree, LegalNode
from modules.ingestion.hierarchy_extractor import default_estimate_tokens
from modules.chunking.table_layout import (
    looks_like_table,
    split_content_with_tables,
    table_vector_text,
)
from utils.config_loader import load_config
from utils.logger import get_logger_from_config


class HierarchicalChunker(BaseChunker):
    """Chunking strategy that respects the legal hierarchy of the document.

    Parent contract: ``core/interfaces/base_chunker.py``

    Instead of blindly splitting on character or token count, this strategy
    uses the natural structural boundaries produced by ``MarkdownHierarchyExtractor``
    — Section, SubSection, Division, etc. — as chunk boundaries.

    Chunking rules applied during DFS traversal (pre-order):

    1. **Empty Parent** — ``has_direct_content == False``:
       No chunk is created; the node's breadcrumb is already embedded in
       its children's ``breadcrumb_path``.  Only children are recursed.

    2. **Atomic Table** — content contains a ``|``-delimited table row:
       The entire content is one chunk, never split, even if it exceeds
       ``max_chunk_tokens``.

    3. **Overflow** — ``direct_token_count > max_chunk_tokens``:
       Content is split into overlapping windows of ``max_chunk_tokens``
       with ``overlap_tokens`` stride reduction.  Every window inherits
       the same ``breadcrumb_path`` and carries ``{"part": i, "total_parts": n}``
       in its metadata.

    4. **Underflow** — ``direct_token_count < min_chunk_tokens``:
       The node is merged with subsequent same-parent siblings until the
       cumulative token count reaches ``min_chunk_tokens``.  The merged
       chunk uses the first node's breadcrumb and ``node_id``.

    5. **Normal** — content within ``[min_chunk_tokens, max_chunk_tokens]``:
       One chunk per node.

    For every chunk:
        ``text        = node.content``  (pure content → sent to LLM)
        ``vector_text = breadcrumb_path + ":\\n" + content``  (→ embedding model)

    Every chunk also carries a ``covered_node_ids`` / ``covered_node_paths``
    provenance manifest — the source node(s) whose content it contains (one node
    for the normal/table/overflow rules, all merged content-bearing siblings for
    the underflow rule).  This lets the evaluation harness map a gold node onto
    the chunk(s) containing it; see :meth:`_coverage_metadata`.  Semantics match
    the manifest emitted by ``AdaptiveHierarchicalChunker``.

    Dependency injection
    ~~~~~~~~~~~~~~~~~~~~
    A custom token-estimator callable can be supplied at construction time.
    This allows production code to plug in a real tokeniser (e.g. ParsBERT)
    without subclassing, while keeping tests deterministic.

    Attributes:
        _max_chunk_tokens: Hard token ceiling per chunk.
        _overlap_tokens:   Token overlap between consecutive overflow sub-chunks.
        _min_chunk_tokens: Token floor; nodes below this are merged with siblings.
        _token_fn:         Token-estimation callable ``(text: str) -> int``.
    """

    def __init__(
        self,
        max_chunk_tokens: int = 512,
        overlap_tokens: int = 64,
        min_chunk_tokens: int = 32,
        token_estimator: Optional[Callable[[str], int]] = None,
    ) -> None:
        """Initialise the chunker, reading overrides from ``config/settings.yaml``.

        Config values under the ``chunking`` key take precedence over the
        constructor defaults.  This lets the pipeline be reconfigured via
        YAML without touching Python source.

        Args:
            max_chunk_tokens: Hard token ceiling per chunk.  Overridden by
                ``chunking.max_chunk_tokens`` in settings.yaml when present.
            overlap_tokens: Overlap between consecutive overflow windows.
                Overridden by ``chunking.overlap_tokens`` in settings.yaml.
            min_chunk_tokens: Underflow threshold for sibling merging.
                Overridden by ``chunking.min_chunk_tokens`` in settings.yaml.
            token_estimator: Optional callable ``(text: str) -> int``.  When
                ``None``, falls back to the same character-based heuristic used
                by ``MarkdownHierarchyExtractor`` (``max(1, len(text) // 4)``).
        """
        self._config: dict[str, Any] = load_config()
        self._logger = get_logger_from_config(self._config, __name__)

        cfg: dict[str, Any] = self._config.get("chunking", {})
        self._max_chunk_tokens: int = int(
            cfg.get("max_chunk_tokens", max_chunk_tokens)
        )
        self._overlap_tokens: int = int(cfg.get("overlap_tokens", overlap_tokens))
        self._min_chunk_tokens: int = int(
            cfg.get("min_chunk_tokens", min_chunk_tokens)
        )
        self._token_fn: Callable[[str], int] = (
            token_estimator if token_estimator is not None else default_estimate_tokens
        )
        if not _HAZM_WORD_TOKENIZER_AVAILABLE:
            raise ImportError(
                "HierarchicalChunker requires hazm for linguistically correct "
                "Persian word tokenization.  Install with: pip install hazm"
            )
        self._word_tokenizer = HazmWordTokenizer(join_verb_parts=False)

    # ------------------------------------------------------------------
    # BaseChunker contract
    # ------------------------------------------------------------------

    def chunk(self, tree: HierarchyTree) -> list[Chunk]:
        """Produce chunks from a fully normalised ``HierarchyTree``.

        The tree must have been produced by ``IngestionPipeline.run()`` so
        that every node's ``direct_token_count``, ``breadcrumb_token_count``,
        and ``breadcrumb_path`` fields carry accurate, post-normalisation
        values.  Starts a pre-order DFS from the root, treating the root as a
        singleton sibling group so all five chunking rules apply uniformly at
        every depth including the document root.

        Args:
            tree: Fully normalised ``HierarchyTree`` from ``IngestionPipeline``.

        Returns:
            Ordered list of ``Chunk`` objects in document reading order.
        """
        self._logger.debug("Chunking doc_id=%s", tree.doc_id)
        chunks = self._process_sibling_group([tree.root], tree.doc_id)
        self._logger.debug(
            "Produced %d chunks for doc_id=%s", len(chunks), tree.doc_id
        )
        return chunks

    def get_config(self) -> dict[str, Any]:
        """Return the active configuration parameters of this chunker.

        Returns:
            Dict with keys: ``strategy``, ``max_chunk_tokens``,
            ``overlap_tokens``, ``min_chunk_tokens``.
        """
        return {
            "strategy": "hierarchical",
            "max_chunk_tokens": self._max_chunk_tokens,
            "overlap_tokens": self._overlap_tokens,
            "min_chunk_tokens": self._min_chunk_tokens,
        }

    # ------------------------------------------------------------------
    # Core DFS — sibling-group processor
    # ------------------------------------------------------------------

    def _process_sibling_group(
        self,
        nodes: list[LegalNode],
        doc_id: str,
    ) -> list[Chunk]:
        """Apply all chunking rules to a list of same-depth sibling nodes.

        Pre-order DFS: each node's own content is chunked *before* recursing
        into its children, which preserves document reading order in the
        output list.

        Underflow merging advances the outer index past consumed siblings and
        recursively processes each consumed sibling's children immediately
        after the merged content chunk, maintaining reading order throughout.

        Args:
            nodes:  Ordered list of sibling ``LegalNode`` objects (children
                    of a common parent, or ``[root]`` at the top level).
            doc_id: Source document identifier propagated to every ``Chunk``.

        Returns:
            Ordered list of ``Chunk`` objects.
        """
        chunks: list[Chunk] = []
        i = 0

        while i < len(nodes):
            node = nodes[i]
            # Default: only this node is consumed.  Underflow merge may
            # advance consumed_up_to to include subsequent siblings.
            consumed_up_to: int = i + 1

            if not node.has_direct_content:
                # Rule 1 — Empty Parent: no chunk, children processed below.
                pass

            elif self._is_table_content(node.content):
                # Rule 2 — Atomic table: standalone chunk (never merged with
                # siblings).  When the table alone exceeds the budget it is
                # split BETWEEN rows with the header repeated in every part,
                # and the embedding string serialises rows as "column: value".
                available_tokens = max(
                    1, self._max_chunk_tokens - node.breadcrumb_token_count
                )
                table_parts = split_content_with_tables(
                    node.content, available_tokens, self._token_fn
                )
                n = len(table_parts)
                for part_idx, part_text in enumerate(table_parts, 1):
                    chunks.append(
                        self._make_chunk(
                            node,
                            doc_id,
                            part_text,
                            part_idx,
                            n,
                            {"part": part_idx, "total_parts": n, "table": looks_like_table(part_text)},
                            vector_text=table_vector_text(
                                part_text, node.breadcrumb_path
                            ),
                        )
                    )

            elif node.direct_token_count > (
                self._max_chunk_tokens - node.breadcrumb_token_count
            ):
                # Rule 3 — Overflow: split with overlapping windows.
                # Budget excludes the breadcrumb that _make_chunk will prepend
                # to vector_text, ensuring every vector_text ≤ max_chunk_tokens.
                available_tokens = max(
                    1, self._max_chunk_tokens - node.breadcrumb_token_count
                )
                parts = self._split_text_with_overlap(
                    node.content, max_budget=available_tokens
                )
                n = len(parts)
                for part_idx, part_text in enumerate(parts, 1):
                    chunks.append(
                        self._make_chunk(
                            node,
                            doc_id,
                            part_text,
                            part_idx,
                            n,
                            {"part": part_idx, "total_parts": n},
                        )
                    )

            elif node.direct_token_count < self._min_chunk_tokens:
                # Rule 4 — Underflow: merge with subsequent same-parent siblings.
                merged_parts: list[str] = [node.content]
                merged_tokens: int = node.direct_token_count
                merged_nodes: list[LegalNode] = [node]
                j = i + 1

                while j < len(nodes) and merged_tokens < self._min_chunk_tokens:
                    sib = nodes[j]
                    if sib.has_direct_content:
                        merged_parts.append(sib.content)
                        merged_tokens += sib.direct_token_count
                        merged_nodes.append(sib)
                    j += 1

                chunks.append(
                    self._make_chunk(
                        node,
                        doc_id,
                        "\n".join(merged_parts),
                        1,
                        1,
                        hierarchy_path=self._merged_breadcrumb(merged_nodes),
                        covered=merged_nodes,
                    )
                )
                consumed_up_to = j

            else:
                # Normal case: one chunk per node.
                chunks.append(self._make_chunk(node, doc_id, node.content, 1, 1))

            # Recurse into each consumed node's children, in document order.
            # Siblings consumed by an underflow merge have their subtrees
            # expanded here so the reading order is preserved:
            #   merged_chunk → node[i].children → node[i+1].children → …
            for k in range(i, consumed_up_to):
                if nodes[k].children:
                    chunks.extend(
                        self._process_sibling_group(nodes[k].children, doc_id)
                    )

            i = consumed_up_to

        return chunks

    # ------------------------------------------------------------------
    # Chunk factory
    # ------------------------------------------------------------------

    def _make_chunk(
        self,
        node: LegalNode,
        doc_id: str,
        text: str,
        part: int,
        total_parts: int,
        extra_metadata: Optional[dict[str, Any]] = None,
        hierarchy_path: Optional[str] = None,
        covered: Optional[list[LegalNode]] = None,
        vector_text: Optional[str] = None,
    ) -> Chunk:
        """Construct a single ``Chunk`` from a node and its (possibly partial) text.

        Args:
            node:            Source ``LegalNode`` supplying structural fields.
            doc_id:          Document identifier.
            text:            Pure content for this chunk (no breadcrumb prefix).
            part:            1-based part index (1 for non-split chunks).
            total_parts:     Total parts for this node (1 for non-split chunks).
            extra_metadata:  Additional key-value pairs merged into metadata.
            hierarchy_path:  Override for the breadcrumb path.  When ``None``,
                             ``node.breadcrumb_path`` is used.  Pass a combined
                             path (e.g. ``"… > بند الف + بند ب"``) for
                             underflow-merged chunks so retrieval results
                             accurately reflect every merged sibling.
            covered:         The source nodes whose content is materially present
                             in this chunk, for the provenance manifest.  When
                             ``None`` the chunk covers exactly ``node`` (the
                             normal / table / overflow-part cases); the underflow
                             rule passes the full list of merged siblings.

        Returns:
            A fully populated ``Chunk`` ready for downstream embedding.
        """
        metadata: dict[str, Any] = {
            "node_type": node.node_type.value,
            "part": part,
            "total_parts": total_parts,
        }
        if extra_metadata:
            metadata.update(extra_metadata)
        metadata.update(self._coverage_metadata(covered if covered else [node]))

        path: str = hierarchy_path if hierarchy_path is not None else node.breadcrumb_path

        return Chunk(
            chunk_id=f"{node.node_id}-chunk-{part}",
            doc_id=doc_id,
            text=text,
            hierarchy_path=path,
            level=node.depth,
            node_id=node.node_id,
            metadata=metadata,
            vector_text=vector_text or f"{path}:\n{text}",
        )

    # ------------------------------------------------------------------
    # Coverage manifest
    # ------------------------------------------------------------------

    @staticmethod
    def _coverage_metadata(covered: list[LegalNode]) -> dict[str, list[str]]:
        """Build the per-chunk covered-node manifest, deduped in document order.

        ``covered`` lists every node whose content is materially present in the
        chunk: a single node for the normal / table / overflow rules, or all the
        merged content-bearing siblings for the underflow rule.  This is the
        single source the evaluation harness uses to map a gold node onto the
        chunk(s) that contain it, making matching the exact, regex-free predicate
        ``gold_node_id in chunk.metadata["covered_node_ids"]`` — identical in
        meaning to the manifest emitted by ``AdaptiveHierarchicalChunker``.

        Two parallel lists are emitted: ``covered_node_ids`` (stable match keys)
        and ``covered_node_paths`` (the same nodes' breadcrumbs, for auditing).
        De-duplication preserves first-seen order.
        """
        ids: list[str] = []
        paths: list[str] = []
        seen: set[str] = set()
        for n in covered:
            if n.node_id in seen:
                continue
            seen.add(n.node_id)
            ids.append(n.node_id)
            paths.append(n.breadcrumb_path)
        return {"covered_node_ids": ids, "covered_node_paths": paths}

    # ------------------------------------------------------------------
    # Underflow breadcrumb builder
    # ------------------------------------------------------------------

    @staticmethod
    def _merged_breadcrumb(nodes: list[LegalNode]) -> str:
        """Build a combined breadcrumb path for underflow-merged sibling nodes.

        When a single node is passed, its own ``breadcrumb_path`` is returned
        unchanged.  When multiple siblings were merged, the last segment of the
        path (the sibling title) is replaced with all sibling titles joined by
        ``" + "``, preserving the shared parent prefix:

        Example::

            بند الف path : "آیین‌نامه > فصل اول > ماده ۲ > بند الف"
            بند ب  path : "آیین‌نامه > فصل اول > ماده ۲ > بند ب"
            result       : "آیین‌نامه > فصل اول > ماده ۲ > بند الف + بند ب"

        Args:
            nodes: Ordered list of sibling ``LegalNode`` objects that were
                   merged under Rule 4 (Underflow).  Must be non-empty.

        Returns:
            Combined breadcrumb string.
        """
        if len(nodes) == 1:
            return nodes[0].breadcrumb_path

        first_path = nodes[0].breadcrumb_path
        parent_path = _BREADCRUMB_SEP.join(
            first_path.split(_BREADCRUMB_SEP)[:-1]
        )
        combined_titles = " + ".join(n.title for n in nodes)

        return (
            f"{parent_path}{_BREADCRUMB_SEP}{combined_titles}"
            if parent_path
            else combined_titles
        )

    # ------------------------------------------------------------------
    # Overflow splitter
    # ------------------------------------------------------------------

    def _split_text_with_overlap(self, text: str, max_budget: int) -> list[str]:
        """Sliding-window split: each window ≤ max_budget tokens with overlap stride.

        ``max_budget`` must be the *content* budget already reduced by the
        breadcrumb cost of the owning node:

            max_budget = max_chunk_tokens - node.breadcrumb_token_count

        This guarantees that ``vector_text = breadcrumb + ":\\n" + window``
        never exceeds the embedding model's hard 512-token limit.

        Splitting operates at linguistically correct Persian word boundaries
        via ``hazm.WordTokenizer``, which preserves ZWNJ compound words (e.g.
        «کتاب‌های» stays one token) and handles punctuation cleanly.  Token
        cost is then measured per word using the injected token estimator, and
        windows are packed greedily.

        Stride (advance per window) = ``max_budget - overlap_tokens``.

        When the remaining tail fits within a single window it is appended
        directly and the loop terminates, avoiding a redundant tiny final chunk.

        Args:
            text:       Content string to split.  Returned as-is (single element)
                        when its total token count already fits in ``max_budget``.
            max_budget: Per-window token ceiling, *excluding* the breadcrumb.
                        Must be ≥ 1; enforced by the caller via ``max(1, ...)``.

        Returns:
            Ordered list of text segments.  Never empty — ``[text]`` at minimum.
        """
        words = self._word_tokenizer.tokenize(text)
        if not words:
            return [text]

        costs = [self._token_fn(w) for w in words]
        if sum(costs) <= max_budget:
            return [text]

        # step is the advance (non-overlapping) per window
        step: int = max(1, max_budget - self._overlap_tokens)
        chunks: list[str] = []
        i = 0  # start word index

        while i < len(words):
            # Fill a window from word[i] up to max_budget
            j = i
            budget = max_budget
            while j < len(words):
                c = costs[j]
                if c > budget:
                    if j == i:  # single word exceeds limit — include it anyway
                        j += 1
                    break
                budget -= c
                j += 1

            chunks.append(" ".join(words[i:j]))

            if j >= len(words):
                break

            # Advance start pointer by exactly step tokens
            skipped = 0
            k = i
            while k < j and skipped < step:
                skipped += costs[k]
                k += 1
            if k == i:
                k = i + 1  # guarantee forward progress
            i = k

            # If the remaining tail fits in one window, append and stop
            if i < len(words) and sum(costs[i:]) <= max_budget:
                chunks.append(" ".join(words[i:]))
                break

        return chunks if chunks else [text]

    # ------------------------------------------------------------------
    # Table detector
    # ------------------------------------------------------------------

    @staticmethod
    def _is_table_content(content: str) -> bool:
        """Return ``True`` if content contains at least one Markdown table row.

        A table row is any line that, after stripping leading whitespace,
        starts with the pipe character ``|``.  This matches both data rows
        and separator rows produced by ``MarkdownHierarchyExtractor``.

        Args:
            content: Raw node content string.

        Returns:
            ``True`` when a table row is detected; ``False`` otherwise.
        """
        return any(line.lstrip().startswith("|") for line in content.splitlines())
