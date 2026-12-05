from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Callable, Optional

# Direct import — bypasses hazm.__init__ so pycrfsuite-dependent classes
# are never loaded at import time.  WordTokenizer is purely rule-based.
try:
    from hazm.word_tokenizer import WordTokenizer as HazmWordTokenizer
    _HAZM_AVAILABLE = True
except ImportError:
    _HAZM_AVAILABLE = False

from core.constants import BREADCRUMB_SEP as _SEP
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


# ---------------------------------------------------------------------------
# Internal value types
# ---------------------------------------------------------------------------

@dataclass
class _EffNode:
    """Sibling node after bottom-up child resolution.

    ``text`` is the *effective* content: the node's own body plus any
    children that could not meet the ``min`` floor and were absorbed.
    ``has_absorbed_children`` is True when pending children were merged into
    this node's effective text (Law 1 depth-absorption marker).
    ``covered`` lists every node whose content is materially present in
    ``text``: the node itself plus any vertically-absorbed descendants
    (recursively).  It is the provenance trail used to build each chunk's
    ``covered_node_ids`` manifest so node→chunk matching at evaluation time
    is exact regardless of how the content was merged (see ``_coverage_metadata``).
    """
    node:                  LegalNode
    text:                  str
    tokens:                int
    has_absorbed_children: bool = False
    covered:               list[LegalNode] = field(default_factory=list)


@dataclass
class _PendingNode:
    """Content too small to stand alone; offered to the parent for absorption.

    ``covered`` carries the same provenance trail as ``_EffNode.covered`` so the
    set of nodes a pending fragment represents is never lost as it bubbles up.
    """
    node:                  LegalNode
    text:                  str
    tokens:                int
    has_absorbed_children: bool = False
    covered:               list[LegalNode] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Chunker
# ---------------------------------------------------------------------------

class AdaptiveHierarchicalChunker(BaseChunker):
    # Class-level defaults for law ablation so instances created via __new__
    # (bypassing __init__ in unit tests) have all 3 laws active by default.
    _enable_law1: bool = True
    _enable_law2: bool = True
    _enable_law3: bool = True

    """Post-Order (bottom-up / «کشویی») hierarchical chunker.

    Algorithm overview
    ------------------
    Unlike ``HierarchicalChunker`` which processes nodes **top-down** (pre-order
    DFS — parent before children), this chunker works **bottom-up** (post-order
    DFS — children before parent).

    Phase 1 — Recursive resolution (post-order):
        Each node's children are fully resolved first.  Children whose combined
        content cannot meet ``min_chunk_tokens`` are returned as *pending*
        content and absorbed into the parent's effective text.

    Phase 2 — Horizontal bin-packing (left → right):
        Siblings with their effective texts are packed left-to-right.  Once a
        bin's token count reaches ``min_chunk_tokens`` it is emitted as a chunk.
        Nodes remaining after all siblings are exhausted — still below ``min`` —
        bubble up as *pending* to the parent.

    This guarantees that small leaf nodes are never emitted in isolation; they
    are either merged horizontally with siblings or absorbed vertically by the
    nearest ancestor that can make them worthwhile.

    Hard edge-case rules
    --------------------
    Force Emit on Overflow (EC-2):
        If absorbing pending children into the parent would exceed
        ``max_chunk_tokens``, the children are force-emitted immediately
        (bypassing the ``min`` floor) and the parent proceeds with its own
        content only.

    Unlimited vertical absorption (EC-5):
        No artificial depth cap.  Overflow is the only stop condition.

    Skip empty parents (EC-7):
        A node whose effective text is empty after all children have already
        been finalized is skipped in bin-packing.

    Atomic tables (EC-8):
        Markdown tables are always standalone chunks; they are never merged.

    Root force-emit (EC-1):
        Pending content reaching the root has no parent; it is force-emitted as
        a final chunk regardless of size.

    Law 1 — Absorption depth limit:
        A node that has already absorbed pending children (``has_absorbed_children``
        is True) is blocked from bubbling up further as a pending node.  When a
        bin fails to reach ``min_chunk_tokens`` and any member has absorbed
        children, the bin is resolved in-place via the balanced-split strategy
        (Law 2) instead of being passed to the parent.

    Law 2 — Balanced split strategy:
        When a bin cannot bubble up (Law 1) or is the final undersized bin,
        siblings are divided into the minimum number N of contiguous equal-sized
        groups such that no group exceeds ``max_chunk_tokens``.  All resulting
        groups are emitted even if they are below ``min_chunk_tokens``.

    Law 3 — Context anchoring (parent-label injection):
        Merged multi-node chunks begin with the parent's last path segment as
        a header line so the LLM always knows which section owns the content:

            ``<parent_label> :\\n(node_title):\\n<content>``

        The parent-label tokens are included in every budget calculation
        (``_merged_tokens`` and ``shared_budget``) to prevent token overflow.

    Output format (merged chunks)
    ------------------------------
    Breadcrumb path — **parent path only**, no sibling-title enumeration:
        ``"آیین‌نامه > ماده ۱"``   (not ``"ماده ۱ > بند ۱ + بند ۲"``)

    Text — **flat labelled blocks** with parent-label context header (Law 3):
        ``ماده ۱ :\\n(بند ۱):\\n<content>\\n\\n(بند ۲):\\n<content>``

    Adaptive mode (``chunking.mode: auto``)
    ----------------------------------------
    ``min_chunk_tokens`` is derived as a ratio of ``max_chunk_tokens``
    (default 75 %) with a hard cap (default 400 t) so large models such as
    BGE-M3 do not produce bloated chunks.  Manual mode uses the explicit YAML
    values directly.
    """

    def __init__(
        self,
        max_chunk_tokens: int = 510,
        token_estimator: Optional[Callable[[str], int]] = None,
        config_override: Optional[dict[str, Any]] = None,
        enable_law1: bool = True,
        enable_law2: bool = True,
        enable_law3: bool = True,
    ) -> None:
        """Initialise the chunker, reading overrides from ``config/settings.yaml``.

        Args:
            max_chunk_tokens: Hard token ceiling per chunk.  Overridden by
                ``chunking.max_chunk_tokens`` in settings.yaml when present.
                In the full pipeline, RAGOrchestrator passes
                ``tokenizer.model_max_length - 2`` here so the ceiling is
                always derived from the active embedding model.
            token_estimator: Optional callable ``(text: str) -> int``.  When
                ``None``, falls back to the character-heuristic used by
                ``MarkdownHierarchyExtractor`` (``max(1, len(text) // 4)``).
            config_override: Optional ``chunking.*`` values that take precedence
                over ``config/settings.yaml`` (only non-None keys apply).  This
                is how the serving layer feeds the web-app settings panel's
                live choices (mode / max / min / overlap) into the chunker.
                ``None`` (eval / notebook use) keeps the pure settings.yaml
                behaviour unchanged.
            enable_law1: Law 1 ablation flag (absorption depth limit).
            enable_law2: Law 2 ablation flag (balanced split strategy).
            enable_law3: Law 3 ablation flag (context anchoring / parent header).
        """
        self._config = load_config()
        self._logger = get_logger_from_config(self._config, __name__)

        cfg: dict[str, Any] = dict(self._config.get("chunking", {}))
        if config_override:
            cfg.update({k: v for k, v in config_override.items() if v is not None})
        self._max_chunk_tokens: int = int(cfg.get("max_chunk_tokens", max_chunk_tokens))

        # Law ablation controls (roadmap §3.3)
        self._enable_law1: bool = bool(cfg.get("enable_law1", enable_law1))
        self._enable_law2: bool = bool(cfg.get("enable_law2", enable_law2))
        self._enable_law3: bool = bool(cfg.get("enable_law3", enable_law3))

        mode: str = cfg.get("mode", "auto")
        if mode == "auto":
            min_fill_ratio:   float = float(cfg.get("min_fill_ratio", 0.75))
            overlap_ratio:    float = float(cfg.get("overlap_ratio", 0.12))
            hard_cap_min:     int   = int(cfg.get("min_cap", 400))
            hard_cap_overlap: int   = int(cfg.get("overlap_cap", 64))
            self._min_chunk_tokens: int = min(
                int(self._max_chunk_tokens * min_fill_ratio),
                hard_cap_min,
            )
            self._overlap_tokens: int = min(
                int(self._max_chunk_tokens * overlap_ratio),
                hard_cap_overlap,
            )
        else:  # manual
            self._min_chunk_tokens = int(cfg.get("min_chunk_tokens", 128))
            self._overlap_tokens   = int(cfg.get("overlap_tokens", 64))

        self._token_fn: Callable[[str], int] = (
            token_estimator if token_estimator is not None else default_estimate_tokens
        )

        if not _HAZM_AVAILABLE:
            raise ImportError(
                "AdaptiveHierarchicalChunker requires hazm for Persian word "
                "tokenization.  Install with: pip install hazm"
            )
        self._word_tokenizer = HazmWordTokenizer(join_verb_parts=False)

        self._logger.info(
            "AdaptiveHierarchicalChunker ready: mode=%s  max=%d  min=%d  overlap=%d",
            mode,
            self._max_chunk_tokens,
            self._min_chunk_tokens,
            self._overlap_tokens,
        )

    # ------------------------------------------------------------------
    # BaseChunker contract
    # ------------------------------------------------------------------

    def chunk(self, tree: HierarchyTree) -> list[Chunk]:
        """Produce chunks from a fully normalised ``HierarchyTree``.

        The tree must have been produced by ``IngestionPipeline.run()`` so
        that every node's ``direct_token_count``, ``breadcrumb_token_count``,
        and ``breadcrumb_path`` carry accurate post-normalisation values.

        Args:
            tree: Fully normalised ``HierarchyTree`` from ``IngestionPipeline``.

        Returns:
            Ordered list of ``Chunk`` objects in document reading order.
        """
        self._logger.debug("Chunking (adaptive) doc_id=%s", tree.doc_id)
        finalized, pending = self._bottom_up_group([tree.root], tree.doc_id)

        # EC-1: Root has no parent — force-emit any still-pending content.
        if pending:
            finalized.extend(self._force_emit_pending(pending, tree.doc_id))

        self._logger.debug(
            "Produced %d chunks for doc_id=%s", len(finalized), tree.doc_id
        )
        return finalized

    def get_config(self) -> dict[str, Any]:
        return {
            "strategy":         "adaptive",
            "max_chunk_tokens": self._max_chunk_tokens,
            "min_chunk_tokens": self._min_chunk_tokens,
            "overlap_tokens":   self._overlap_tokens,
            "enable_law1":      self._enable_law1,
            "enable_law2":      self._enable_law2,
            "enable_law3":      self._enable_law3,
        }

    # ------------------------------------------------------------------
    # Phase 1: Post-Order DFS  (bottom-up resolution)
    # ------------------------------------------------------------------

    def _bottom_up_group(
        self,
        nodes: list[LegalNode],
        doc_id: str,
    ) -> tuple[list[Chunk], list[_PendingNode]]:
        """Resolve a sibling group bottom-up.

        For every node:
          1. Recurse into its children first (post-order guarantee).
          2. Attempt to absorb pending children into the node's own content.
             If absorption would overflow, force-emit the children instead
             and keep only the node's own content (EC-2).
             On successful absorption, mark ``has_absorbed_children = True``
             so Law 1 can prevent a second bubble-up (Law 1).
          3. Collect the node as an *effective node* for sibling bin-packing.

        After all nodes are resolved, run horizontal bin-packing (Phase 2).

        Returns:
            finalized: ready-to-index chunks from this group and all descendants.
            pending:   nodes whose combined tokens < min; offered to the parent.
        """
        finalized: list[Chunk]    = []
        eff_nodes: list[_EffNode] = []

        for node in nodes:
            # ── Recurse children first (post-order) ──────────────────────
            child_finalized, child_pending = self._bottom_up_group(
                node.children, doc_id
            )
            finalized.extend(child_finalized)

            # ── Atomic Table: standalone, never merged (EC-8) ─────────────
            # Row-aware: an oversized table is split BETWEEN rows with the
            # header row repeated in every part (never mid-row, never
            # newline-stripped).  The embedding string serialises each row as
            # "column: value | ..." so the vector keeps column semantics.
            if node.has_direct_content and self._is_table_content(node.content):
                if child_pending:
                    finalized.extend(self._force_emit_pending(child_pending, doc_id))

                individual_budget = max(1, self._max_chunk_tokens - node.breadcrumb_token_count)
                parts = split_content_with_tables(
                    node.content, individual_budget, self._token_fn
                )
                n = len(parts)
                for i, part in enumerate(parts, 1):
                    extra = {
                        "part": i,
                        "total_parts": n,
                        "table": looks_like_table(part),
                    }
                    finalized.append(
                        self._make_single_chunk(
                            node,
                            doc_id,
                            part,
                            i,
                            n,
                            extra,
                            vector_text=table_vector_text(part, node.breadcrumb_path),
                        )
                    )
                continue

            # ── Build effective content: own text + absorbed children ──────
            # node_budget: how many *content* tokens fit given the breadcrumb cost.
            node_budget = self._max_chunk_tokens - node.breadcrumb_token_count
            absorbed    = False
            # Provenance: this node always covers itself; vertically-absorbed
            # children (and their own absorbed descendants, carried in
            # ``p.covered``) are appended only when absorption actually happens.
            covered: list[LegalNode] = [node]

            if child_pending:
                tentative = self._build_effective_text(node.content, child_pending)
                if self._token_fn(tentative) > node_budget:
                    # EC-2: absorption overflows → force-emit children, keep own content.
                    finalized.extend(self._force_emit_pending(child_pending, doc_id))
                    effective_text = node.content
                else:
                    effective_text = tentative
                    absorbed = True  # Law 1: mark that this node has absorbed children
                    for p in child_pending:
                        covered.extend(p.covered)
            else:
                effective_text = node.content

            # EC-7: Skip nodes with no effective content (all children already chunked,
            # node itself has no body text).
            if not effective_text.strip():
                continue

            eff_nodes.append(
                _EffNode(
                    node=node,
                    text=effective_text,
                    tokens=self._token_fn(effective_text),
                    has_absorbed_children=absorbed,
                    covered=covered,
                )
            )

        # ── Phase 2: Horizontal bin-packing on resolved siblings ──────────
        binned_chunks, pending = self._bin_pack(eff_nodes, doc_id)
        finalized.extend(binned_chunks)

        return finalized, pending

    # ------------------------------------------------------------------
    # Phase 2: Horizontal bin-packing
    # ------------------------------------------------------------------

    def _bin_pack(
        self,
        eff_nodes: list[_EffNode],
        doc_id: str,
    ) -> tuple[list[Chunk], list[_PendingNode]]:
        """Goal-driven left-to-right bin-packing of sibling effective nodes.

        Strategy:
          - Add siblings to the current bin while the total stays ≤ ``max``.
          - As soon as the bin reaches ``min``, emit it as a chunk.
          - When adding a node would overflow and the current bin is already
            at or above ``min``, flush the bin first.
          - When a bin ends below ``min``:
              * If any member has ``has_absorbed_children`` (Law 1), resolve
                via balanced split (Law 2) — do NOT bubble up.
              * Otherwise, make the bin pending and offer it to the parent.

        Budget accounting:
            ``current_tokens`` tracks the *actual* merged-content token count
            including the Law 3 parent-label header and the ``(title):\\n``
            wrappers and ``\\n\\n`` separators that ``_make_merged_chunk`` adds,
            so the emitted ``vector_text`` never exceeds ``max_chunk_tokens``.

        Args:
            eff_nodes: Siblings in document order (all under the same parent).
            doc_id:    Source document identifier.

        Returns:
            (finalized_chunks, pending_nodes)
        """
        if not eff_nodes:
            return [], []

        finalized: list[Chunk]        = []
        pending:   list[_PendingNode] = []

        # Shared parent path and its token cost (same for all siblings).
        first_path    = eff_nodes[0].node.breadcrumb_path
        parent_path   = _SEP.join(first_path.split(_SEP)[:-1])
        parent_header = (
            (parent_path + ":\n") if (self._enable_law3 and parent_path) else ""
        )
        shared_budget = max(1, self._max_chunk_tokens - self._token_fn(parent_header))

        current_bin:    list[_EffNode] = []
        current_tokens: int            = 0

        def flush() -> None:
            nonlocal current_bin, current_tokens
            if not current_bin:
                return
            if current_tokens >= self._min_chunk_tokens:
                finalized.append(
                    self._make_merged_chunk(current_bin, doc_id, parent_path)
                )
            elif self._enable_law1 and any(e.has_absorbed_children for e in current_bin):
                # Law 1: a node that absorbed children must not bubble up.
                # Law 2: resolve in-place with the minimum balanced split (or greedy split if L2 disabled).
                if self._enable_law2:
                    finalized.extend(
                        self._balanced_split(current_bin, doc_id, parent_path)
                    )
                else:
                    finalized.extend(
                        self._greedy_split(current_bin, doc_id, parent_path)
                    )
            else:
                pending.extend(self._to_pending(current_bin))
            current_bin    = []
            current_tokens = 0

        for eff in eff_nodes:
            # ── Individual overflow: split before adding to any bin ────────
            # Use each node's own breadcrumb cost for the individual budget
            # (more conservative than the shared parent budget, hence safe).
            individual_budget = self._max_chunk_tokens - eff.node.breadcrumb_token_count
            if eff.tokens > max(1, individual_budget):
                flush()
                parts = self._split_text_with_overlap(eff.text, individual_budget)
                n = len(parts)
                for i, part in enumerate(parts, 1):
                    finalized.append(
                        self._make_single_chunk(
                            eff.node, doc_id, part, i, n,
                            {"part": i, "total_parts": n},
                            covered=eff.covered,
                        )
                    )
                continue

            # ── Try adding to current bin ─────────────────────────────────
            # _merged_tokens now includes the Law 3 parent-label header so
            # the budget check accurately reflects the emitted vector_text.
            tentative_tokens = self._merged_tokens(current_bin + [eff], parent_path)
            if tentative_tokens <= shared_budget:
                current_bin.append(eff)
                current_tokens = tentative_tokens
            else:
                # Adding this node would overflow the shared budget.
                flush()
                current_bin    = [eff]
                current_tokens = eff.tokens  # single node: no wrapper yet

            # Emit immediately once the min floor is reached.
            if current_tokens >= self._min_chunk_tokens:
                finalized.append(
                    self._make_merged_chunk(current_bin, doc_id, parent_path)
                )
                current_bin    = []
                current_tokens = 0

        # Last bin (may be < min → pending, balanced-split, or emit).
        flush()

        return finalized, pending

    # ------------------------------------------------------------------
    # Force Emit
    # ------------------------------------------------------------------

    def _force_emit_pending(
        self,
        pending: list[_PendingNode],
        doc_id: str,
    ) -> list[Chunk]:
        """Emit pending nodes safely without exceeding max_chunk_tokens.

        BUGFIX: Replaced greedy bin-packing with Law 2 (Balanced Split) 
        so that forced emissions do not result in unbalanced tail chunks.
        """
        if not pending:
            return []

        if len(pending) == 1:
            p = pending[0]
            chunk = self._make_single_chunk(p.node, doc_id, p.text, covered=p.covered)
            chunk.metadata["forced"] = True
            return [chunk]

        # Convert back to _EffNode to preserve the Law 1 marker and the
        # covered-node provenance trail.
        eff_nodes = [
            _EffNode(node=p.node, text=p.text, tokens=p.tokens,
                     has_absorbed_children=p.has_absorbed_children,
                     covered=p.covered)
            for p in pending
        ]
        
        anchor      = eff_nodes[0].node
        first_path  = anchor.breadcrumb_path
        parent_path = _SEP.join(first_path.split(_SEP)[:-1])

        # ─── Delegate to Balanced Split (Law 2) or Greedy Split ───
        if self._enable_law2:
            finalized = self._balanced_split(eff_nodes, doc_id, parent_path)
        else:
            finalized = self._greedy_split(eff_nodes, doc_id, parent_path)

        for c in finalized:
            c.metadata["forced"] = True

        return finalized

    # ------------------------------------------------------------------
    # Balanced Split  (Law 2)
    # ------------------------------------------------------------------

    def _balanced_split(
        self,
        eff_nodes: list[_EffNode],
        doc_id: str,
        parent_path: str,
    ) -> list[Chunk]:
        """Law 2: divide siblings into the minimum N balanced groups.

        Finds the smallest N such that splitting the sibling list into N
        contiguous slices of ``ceil(n / N)`` nodes keeps every slice within
        ``max_chunk_tokens`` (budget measured by ``_merged_tokens``, which
        already includes the Law 3 parent-label header).

        All resulting chunks are emitted even if they are below
        ``min_chunk_tokens``.

        Args:
            eff_nodes:   Siblings that could not bubble up (Law 1) or are the
                         last undersized bin.
            doc_id:      Source document identifier.
            parent_path: Shared breadcrumb parent of all siblings.

        Returns:
            List of emitted ``Chunk`` objects (metadata includes
            ``balanced_split: True``).
        """
        n = len(eff_nodes)
        if n == 0:
            return []

        parent_header = (
            (parent_path + ":\n") if (self._enable_law3 and parent_path) else ""
        )
        shared_budget = max(1, self._max_chunk_tokens - self._token_fn(parent_header))

        # Find minimum N such that every equal-sized group fits within budget.
        for n_chunks in range(1, n + 1):
            group_size = math.ceil(n / n_chunks)
            if all(
                self._merged_tokens(eff_nodes[i:i + group_size], parent_path) <= shared_budget
                for i in range(0, n, group_size)
            ):
                break

        group_size = math.ceil(n / n_chunks)
        finalized: list[Chunk] = []
        for i in range(0, n, group_size):
            group = eff_nodes[i:i + group_size]
            chunk = self._make_merged_chunk(group, doc_id, parent_path)
            chunk.metadata["balanced_split"] = True
            finalized.append(chunk)

        return finalized

    def _greedy_split(
        self,
        eff_nodes: list[_EffNode],
        doc_id: str,
        parent_path: str,
    ) -> list[Chunk]:
        """Ablation baseline for Law 2: greedy left-to-right bin packing.

        Instead of Law 2's balanced split (which finds the minimum N contiguous
        equal-sized groups), this greedily packs nodes up to shared_budget,
        leaving an unbalanced tail chunk.
        """
        n = len(eff_nodes)
        if n == 0:
            return []

        parent_header = (
            (parent_path + ":\n") if (self._enable_law3 and parent_path) else ""
        )
        shared_budget = max(1, self._max_chunk_tokens - self._token_fn(parent_header))

        finalized: list[Chunk] = []
        curr_group: list[_EffNode] = []
        for eff in eff_nodes:
            if not curr_group:
                curr_group.append(eff)
            else:
                tentative = self._merged_tokens(curr_group + [eff], parent_path)
                if tentative <= shared_budget:
                    curr_group.append(eff)
                else:
                    chunk = self._make_merged_chunk(curr_group, doc_id, parent_path)
                    chunk.metadata["balanced_split"] = False
                    finalized.append(chunk)
                    curr_group = [eff]
        if curr_group:
            chunk = self._make_merged_chunk(curr_group, doc_id, parent_path)
            chunk.metadata["balanced_split"] = False
            finalized.append(chunk)

        return finalized

    # ------------------------------------------------------------------
    # Chunk factories
    # ------------------------------------------------------------------

    def _make_single_chunk(
        self,
        node: LegalNode,
        doc_id: str,
        text: str,
        part: int = 1,
        total_parts: int = 1,
        extra_metadata: Optional[dict[str, Any]] = None,
        covered: Optional[list[LegalNode]] = None,
        vector_text: Optional[str] = None,
    ) -> Chunk:
        """Create a single-node chunk using the node's own breadcrumb path.

        Law 3 (context anchoring) is applied in two **independent** stages so a
        body that organically begins with its own label cannot suppress the
        parent-label injection:

          1. If ``text`` does not already begin with ``node_label``, wrap it as
             ``(node_label):\\n<text>``.
          2. Unconditionally, if a ``parent_label`` exists, prepend
             ``<parent_label> :\\n`` to the result of stage 1.

        Final shape matches ``_make_merged_chunk``::

            <parent_label> :\\n(<node_label>):\\n<content>

        ``covered`` is the provenance trail (node + any vertically-absorbed
        descendants).  When ``None`` the chunk covers exactly ``node`` — the
        case for atomic tables and any node with no absorbed children.

        ``vector_text`` overrides the default ``breadcrumb + ":\\n" + text``
        embedding string.  Table chunks pass a row-serialised form so the
        embedding keeps column names even though ``text`` stays Markdown.
        """
        meta: dict[str, Any] = {
            "node_type":   node.node_type.value,
            "part":        part,
            "total_parts": total_parts,
        }
        if extra_metadata:
            meta.update(extra_metadata)
        meta.update(self._coverage_metadata(covered if covered else [node]))

        path         = node.breadcrumb_path
        path_parts   = [p.strip() for p in path.split(_SEP)] if path else []
        node_label   = path_parts[-1] if path_parts else ""
        parent_label = path_parts[-2] if len(path_parts) >= 2 else ""

        # Stage 1 — node-label wrapping (independent).
        if node_label and not text.lstrip().startswith(node_label):
            content = f"({node_label}):\n{text}"
        else:
            content = text

        # Stage 2 — parent-label injection (independent, Law 3).
        if self._enable_law3 and parent_label:
            combined_text = f"{parent_label} :\n{content}"
        else:
            combined_text = content

        return Chunk(
            chunk_id=f"{node.node_id}-chunk-{part}",
            doc_id=doc_id,
            text=combined_text,
            hierarchy_path=path,
            level=node.depth,
            node_id=node.node_id,
            metadata=meta,
            vector_text=vector_text or f"{path}:\n{combined_text}",
        )

    def _make_merged_chunk(
        self,
        eff_nodes: list[_EffNode],
        doc_id: str,
        parent_path: str,
    ) -> Chunk:
        """Create a merged chunk from multiple sibling effective nodes.

        Single-node bins delegate to ``_make_single_chunk`` (preserves the
        node's own breadcrumb path; no Law 3 label injection).

        Multi-node bins use ``parent_path`` as the breadcrumb and prepend the
        parent's last path segment as a context header (Law 3), then label
        each node's content with its title:

            ``<parent_label> :\\n(node_title_1):\\n<text_1>\\n\\n(node_title_2):\\n<text_2>``
        """
        if len(eff_nodes) == 1:
            eff = eff_nodes[0]
            return self._make_single_chunk(
                eff.node, doc_id, eff.text, covered=eff.covered
            )

        anchor     = eff_nodes[0].node
        breadcrumb = parent_path if parent_path else anchor.breadcrumb_path

        parts: list[str] = []
        for eff in eff_nodes:
            title = eff.node.title.strip()
            parts.append(f"({title}):\n{eff.text}" if title else eff.text)
        content_parts = "\n\n".join(parts)

        # Law 3: inject the parent's last segment as a context-anchor header.
        parent_label = parent_path.split(_SEP)[-1].strip() if parent_path else ""
        if self._enable_law3 and parent_label:
            combined = f"{parent_label} :\n{content_parts}"
        else:
            combined = content_parts

        # Coverage = every horizontally-merged sibling PLUS each sibling's own
        # vertically-absorbed descendants (carried in ``eff.covered``).  This is
        # the combined-form case that ``merged_titles`` alone cannot express.
        covered_nodes = [n for eff in eff_nodes for n in eff.covered]

        metadata: dict[str, Any] = {
            "node_type":     anchor.node_type.value,
            "part":          1,
            "total_parts":   1,
            "merged_count":  len(eff_nodes),
            "merged_titles": [e.node.title for e in eff_nodes],
        }
        metadata.update(self._coverage_metadata(covered_nodes))

        return Chunk(
            chunk_id=f"{anchor.node_id}-chunk-1",
            doc_id=doc_id,
            text=combined,
            hierarchy_path=breadcrumb,
            level=anchor.depth,
            node_id=anchor.node_id,
            metadata=metadata,
            vector_text=f"{breadcrumb}:\n{combined}",
        )

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _build_effective_text(
        self,
        own_content: str,
        child_pending: list[_PendingNode],
    ) -> str:
        """Merge the node's own content with absorbed children (flat format).

        Each absorbed child is prefixed with its title in parentheses so the
        LLM and the embedding model retain the structural hierarchy even when
        the breadcrumb path shows only the parent.

        Example output::

            ماده ۴-۲ خودش محتوا دارد.

            (تبصره ۱):
            متن تبصره اول.

            (تبصره ۲):
            متن تبصره دوم.
        """
        parts: list[str] = []
        if own_content.strip():
            parts.append(own_content.strip())
        for p in child_pending:
            title = p.node.title.strip()
            parts.append(f"({title}):\n{p.text}" if title else p.text)
        return "\n\n".join(parts)

    def _merged_tokens(self, nodes: list[_EffNode], parent_path: str = "") -> int:
        """Token count of the content ``_make_merged_chunk`` would produce.

        Single-node lists return ``nodes[0].tokens`` (no wrapper — the node's
        own breadcrumb is used, not the parent path, and no Law 3 label is
        injected for single-node chunks).

        Multi-node lists simulate the full labelled-blocks format including the
        Law 3 parent-label header so budget checks are exact:

            ``<parent_label> :\\n(title_1):\\n<text_1>\\n\\n(title_2):\\n<text_2>``

        Args:
            nodes:       Candidate bin (one or more ``_EffNode`` objects).
            parent_path: Shared breadcrumb parent; used to derive the label
                         injected by Law 3.  Defaults to ``""`` (no label).
        """
        if not nodes:
            return 0
        if len(nodes) == 1:
            return nodes[0].tokens
        parts: list[str] = []
        for eff in nodes:
            t = eff.node.title.strip()
            parts.append(f"({t}):\n{eff.text}" if t else eff.text)
        content_parts = "\n\n".join(parts)
        parent_label = parent_path.split(_SEP)[-1].strip() if parent_path else ""
        if self._enable_law3 and parent_label:
            content_parts = f"{parent_label} :\n{content_parts}"
        return self._token_fn(content_parts)

    @staticmethod
    def _to_pending(eff_nodes: list[_EffNode]) -> list[_PendingNode]:
        return [
            _PendingNode(node=e.node, text=e.text, tokens=e.tokens,
                         has_absorbed_children=e.has_absorbed_children,
                         covered=e.covered)
            for e in eff_nodes
        ]

    @staticmethod
    def _coverage_metadata(covered: list[LegalNode]) -> dict[str, list[str]]:
        """Build the per-chunk covered-node manifest, deduped in document order.

        ``covered`` lists every node whose content is materially present in the
        chunk.  This is the single source the evaluation harness uses to map a
        gold node onto the chunk(s) that contain it — independent of *how* the
        content was assembled (single, horizontal merge, vertical absorption, or
        the combined form).  Matching becomes the exact, regex-free predicate
        ``gold_node_id in chunk.metadata["covered_node_ids"]``.

        Two parallel lists are emitted:
          * ``covered_node_ids``   — stable, unambiguous keys for matching.
          * ``covered_node_paths`` — the same nodes' breadcrumb paths, kept for
            human inspection and defense-time auditing (not used for matching).

        De-duplication preserves first-seen (document) order; under the
        partition invariant a node appears at most once per chunk anyway, but
        the guard keeps the manifest robust against any future overlap.
        """
        ids:   list[str] = []
        paths: list[str] = []
        seen:  set[str]  = set()
        for n in covered:
            if n.node_id in seen:
                continue
            seen.add(n.node_id)
            ids.append(n.node_id)
            paths.append(n.breadcrumb_path)
        return {"covered_node_ids": ids, "covered_node_paths": paths}

    @staticmethod
    def _is_table_content(content: str) -> bool:
        """Return True if content contains at least one Markdown table row."""
        return any(line.lstrip().startswith("|") for line in content.splitlines())

    def _split_text_with_overlap(self, text: str, max_budget: int) -> list[str]:
        """Sliding-window split at Persian word boundaries.

        Identical logic to ``HierarchicalChunker._split_text_with_overlap``.
        Uses ``hazm.WordTokenizer`` to respect ZWNJ compound words.
        ``max_budget`` is the *content* budget (breadcrumb cost already deducted
        by the caller).
        """
        words = self._word_tokenizer.tokenize(text)
        if not words:
            return [text]

        costs = [self._token_fn(w) for w in words]
        if sum(costs) <= max_budget:
            return [text]

        step:   int       = max(1, max_budget - self._overlap_tokens)
        chunks: list[str] = []
        i = 0

        while i < len(words):
            j, budget = i, max_budget
            while j < len(words):
                c = costs[j]
                if c > budget:
                    if j == i:
                        j += 1
                    break
                budget -= c
                j += 1

            chunks.append(" ".join(words[i:j]))
            if j >= len(words):
                break

            skipped, k = 0, i
            while k < j and skipped < step:
                skipped += costs[k]
                k += 1
            if k == i:
                k = i + 1
            i = k

            if i < len(words) and sum(costs[i:]) <= max_budget:
                chunks.append(" ".join(words[i:]))
                break

        return chunks if chunks else [text]


# ---------------------------------------------------------------------------
# Law Ablation Subclasses (roadmap §3.3)
# ---------------------------------------------------------------------------

class AdaptiveNoL1Chunker(AdaptiveHierarchicalChunker):
    """Adaptive chunker ablation without Law 1 (Absorption Depth Limit)."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        kwargs["enable_law1"] = False
        super().__init__(*args, **kwargs)


class AdaptiveNoL2Chunker(AdaptiveHierarchicalChunker):
    """Adaptive chunker ablation without Law 2 (Balanced Split Strategy)."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        kwargs["enable_law2"] = False
        super().__init__(*args, **kwargs)


class AdaptiveNoL3Chunker(AdaptiveHierarchicalChunker):
    """Adaptive chunker ablation without Law 3 (Context Anchoring)."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        kwargs["enable_law3"] = False
        super().__init__(*args, **kwargs)


class AdaptiveNoLawsChunker(AdaptiveHierarchicalChunker):
    """Adaptive chunker ablation with all three laws disabled."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        kwargs["enable_law1"] = False
        kwargs["enable_law2"] = False
        kwargs["enable_law3"] = False
        super().__init__(*args, **kwargs)

