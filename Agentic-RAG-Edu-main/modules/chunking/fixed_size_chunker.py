from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Optional

# Import directly from hazm.word_tokenizer (bypass hazm.__init__) so that
# python-crfsuite-dependent classes are never loaded at import time.
# WordTokenizer is purely rule/pattern-based and has NO CRF dependency.
try:
    from hazm.word_tokenizer import WordTokenizer as HazmWordTokenizer
    _HAZM_WORD_TOKENIZER_AVAILABLE = True
except ImportError:
    _HAZM_WORD_TOKENIZER_AVAILABLE = False

from core.interfaces.base_chunker import BaseChunker
from core.models.document import Chunk
from core.models.hierarchy import HierarchyTree, LegalNode
from modules.ingestion.hierarchy_extractor import default_estimate_tokens
from utils.config_loader import load_config
from utils.logger import get_logger_from_config

#: Separator inserted after every title, and after every node's content when
#: present.  A single literal newline satisfies the "one visible line break"
#: requirement; its token cost is measured like any other entry (see
#: ``_Entry``), never treated as free padding.
_NEWLINE = "\n"


@dataclass(frozen=True)
class _Entry:
    """One atomic piece of the flattened document stream.

    Either a real (hazm-tokenized) word or a literal ``"\\n"`` separator —
    both carry a real token cost from the injected ``token_estimator`` and a
    back-reference to the ``LegalNode`` they came from, so a window's
    ``covered_node_ids`` manifest can be recovered after slicing.
    """

    text: str
    cost: int
    node: LegalNode


class FixedSizeChunker(BaseChunker):
    """Naive, structure-blind fixed-size chunking strategy — the RQ1 baseline.

    Parent contract: ``core/interfaces/base_chunker.py``

    Unlike ``HierarchicalChunker`` and ``AdaptiveHierarchicalChunker``, this
    strategy does **not** treat heading boundaries as chunk boundaries and
    does **not** inject any breadcrumb/structural context into ``vector_text``.
    It exists specifically to answer RQ1 ("does structure-aware chunking beat
    naive chunking?") with a real, benchmarked number — Sprints 24/25 only ever
    compared two *structure-aware* chunkers against each other, so no naive
    baseline previously existed in this codebase.

    Algorithm
    ---------
    1. **Flatten** the tree into one linear stream, pre-order DFS (document
       reading order), including *every* node — content-bearing or not:

           ``<title>\\n``                          (always)
           ``<content>\\n``                        (only when the node has
                                                     direct content)

       Titles are already ``#``-marker-free (``LegalNode.title`` is populated
       by the extractor with markers and whitespace stripped), so they are
       written verbatim.  This mirrors what a genuinely naive chunker sees:
       the raw document text, headings included, with no special treatment.

    2. **Word-tokenize** each title/content span with ``hazm.WordTokenizer``
       — *only* to find linguistically valid Persian word boundaries (ZWNJ
       compounds like «کتاب‌های» stay intact).  hazm silently drops embedded
       newlines when tokenizing (verified directly: ``tokenize("a\\nb")``
       returns ``["a", "b"]`` with no trace of the ``\\n``), so each ``\\n``
       required by the flattening rule above is inserted as its own
       ``_Entry`` *after* tokenization, never fed through hazm itself.

    3. **Cost every entry** — word or newline — with the injected
       ``token_estimator`` (in production, the *real* embedding model's
       tokenizer, e.g. ``PersianTokenizer.count_tokens``).  This is the exact
       same division of labour ``HierarchicalChunker`` already uses for its
       overflow-splitter: hazm decides *where* a cut is linguistically valid,
       the real tokenizer decides *how expensive* each candidate word is.
       Counting with hazm's own word count instead would silently drift from
       the embedding model's true subword count and risk truncating
       ``vector_text`` at embedding time — exactly the failure mode this
       shared convention avoids.

    4. **Slide a fixed window** of ``max_chunk_tokens`` with ``overlap_tokens``
       overlap across the flat entry stream — greedy packing, identical
       stride/tail-handling logic to
       ``HierarchicalChunker._split_text_with_overlap``, just operating over
       ``_Entry`` objects spanning arbitrarily many nodes instead of one
       node's words.  No table/underflow/overflow special-casing: a table can
       be sliced mid-row, a one-word node can end up alone — that lack of
       care is the point of a naive baseline.

    Provenance (``covered_node_ids``)
    ----------------------------------
    A window's ``covered_node_ids`` is every node that contributed at least
    one entry (word or newline) to it, deduplicated in first-seen order —
    identical semantics to the manifest ``HierarchicalChunker`` and
    ``AdaptiveHierarchicalChunker`` already emit, and consistent with the
    existing convention that *partial* node coverage still counts as full
    coverage (an overflow part in ``HierarchicalChunker`` covers its whole
    source node even when it only holds a tail fragment of it).  This is what
    lets the existing evaluation harness (``NodeResolver`` /
    ``BenchmarkRunner``) score this chunker with zero changes: the same
    ``resolved_gold.jsonl`` and the predicate
    ``gold_node_id in chunk.metadata["covered_node_ids"]`` apply unmodified.

    ``text`` / ``vector_text`` — deliberately identical
    -----------------------------------------------------
    ``vector_text = text`` exactly, with **no** breadcrumb prefix.  This is
    the one field-level difference from the other two chunkers that actually
    matters for the ablation: whether the embedding model sees structural
    context at all.  ``hierarchy_path`` is still populated (from the covered
    nodes' breadcrumbs) but purely for human-readable tracing — it is never
    embedded or shown to the generator.

    Dependency injection
    ~~~~~~~~~~~~~~~~~~~~
    Same convention as ``HierarchicalChunker``: an optional token-estimator
    callable can be supplied at construction time so production code can
    plug in a real tokenizer without subclassing, while tests stay
    deterministic.

    Attributes:
        _max_chunk_tokens: Hard token ceiling per window.
        _overlap_tokens:   Token overlap between consecutive windows.
        _token_fn:         Token-estimation callable ``(text: str) -> int``.
    """

    def __init__(
        self,
        max_chunk_tokens: int = 512,
        overlap_tokens: int = 64,
        token_estimator: Optional[Callable[[str], int]] = None,
    ) -> None:
        """Initialise the chunker, reading overrides from ``config/settings.yaml``.

        Args:
            max_chunk_tokens: Hard token ceiling per window.  Overridden by
                ``chunking.max_chunk_tokens`` in settings.yaml when present.
            overlap_tokens: Overlap between consecutive windows.  Overridden
                by ``chunking.overlap_tokens`` in settings.yaml when present.
            token_estimator: Optional callable ``(text: str) -> int``.  When
                ``None``, falls back to the same character-based heuristic
                used by ``MarkdownHierarchyExtractor``
                (``max(1, len(text) // 4)``).  Production code should inject
                the active embedding model's real tokenizer (e.g.
                ``PersianTokenizer.count_tokens``) so window boundaries match
                the model's true subword budget — same convention as
                ``HierarchicalChunker`` and ``AdaptiveHierarchicalChunker``.
        """
        self._config: dict[str, Any] = load_config()
        self._logger = get_logger_from_config(self._config, __name__)

        cfg: dict[str, Any] = self._config.get("chunking", {})
        self._max_chunk_tokens: int = int(
            cfg.get("max_chunk_tokens", max_chunk_tokens)
        )
        self._overlap_tokens: int = int(cfg.get("overlap_tokens", overlap_tokens))
        self._token_fn: Callable[[str], int] = (
            token_estimator if token_estimator is not None else default_estimate_tokens
        )
        if not _HAZM_WORD_TOKENIZER_AVAILABLE:
            raise ImportError(
                "FixedSizeChunker requires hazm for linguistically correct "
                "Persian word-boundary splitting. Install with: pip install hazm"
            )
        self._word_tokenizer = HazmWordTokenizer(join_verb_parts=False)

    # ------------------------------------------------------------------
    # BaseChunker contract
    # ------------------------------------------------------------------

    def chunk(self, tree: HierarchyTree) -> list[Chunk]:
        """Produce fixed-size windows from a fully normalised ``HierarchyTree``.

        Args:
            tree: Fully normalised ``HierarchyTree`` from ``IngestionPipeline``.

        Returns:
            Ordered list of ``Chunk`` objects in document reading order.
            Empty when the document has no title and no content anywhere.
        """
        self._logger.debug("Fixed-size chunking doc_id=%s", tree.doc_id)
        entries = self._flatten(tree.root)
        if not entries:
            self._logger.debug("doc_id=%s produced no entries — 0 chunks", tree.doc_id)
            return []

        chunks = self._window(entries, tree.doc_id)
        self._logger.debug(
            "Produced %d fixed-size chunks for doc_id=%s", len(chunks), tree.doc_id
        )
        return chunks

    def get_config(self) -> dict[str, Any]:
        """Return the active configuration parameters of this chunker.

        Returns:
            Dict with keys: ``strategy``, ``max_chunk_tokens``, ``overlap_tokens``.
        """
        return {
            "strategy": "fixed_size",
            "max_chunk_tokens": self._max_chunk_tokens,
            "overlap_tokens": self._overlap_tokens,
        }

    # ------------------------------------------------------------------
    # Step 1 — flatten the tree into one linear entry stream
    # ------------------------------------------------------------------

    def _flatten(self, root: LegalNode) -> list[_Entry]:
        """Pre-order DFS walk producing one flat ``_Entry`` stream for the tree.

        Every node contributes its title (always) and its content (only when
        ``has_direct_content``), each followed by a newline entry — see the
        class docstring's Algorithm §1 for the exact rule.  Titles are never
        skipped, unlike the other two chunkers' "empty parent" rule: a naive
        chunker has no concept of "empty parent," it just sees the heading
        line like any other line of text.

        Args:
            root: Root ``LegalNode`` of a normalised ``HierarchyTree``.

        Returns:
            Flat, document-ordered list of ``_Entry`` objects.
        """
        entries: list[_Entry] = []
        for node in self._iter_nodes(root):
            title = node.title.strip()
            if title:
                for word in self._word_tokenizer.tokenize(title):
                    entries.append(_Entry(word, self._token_fn(word), node))
                entries.append(_Entry(_NEWLINE, self._token_fn(_NEWLINE), node))

            if node.has_direct_content:
                for word in self._word_tokenizer.tokenize(node.content):
                    entries.append(_Entry(word, self._token_fn(word), node))
                entries.append(_Entry(_NEWLINE, self._token_fn(_NEWLINE), node))

        return entries

    @staticmethod
    def _iter_nodes(node: LegalNode):
        """Pre-order traversal yielding every node in the subtree, root first."""
        yield node
        for child in node.children:
            yield from FixedSizeChunker._iter_nodes(child)

    # ------------------------------------------------------------------
    # Step 2 — slide a fixed window across the flat entry stream
    # ------------------------------------------------------------------

    def _window(self, entries: list[_Entry], doc_id: str) -> list[Chunk]:
        """Greedy sliding-window split over ``entries`` — words *and* newlines.

        Identical packing/stride/tail-handling logic to
        ``HierarchicalChunker._split_text_with_overlap``, generalised from a
        single node's word list to the whole-document entry stream produced
        by :meth:`_flatten`.

        Args:
            entries: Flat, document-ordered ``_Entry`` stream (non-empty).
            doc_id:  Source document identifier propagated to every ``Chunk``.

        Returns:
            Ordered list of ``Chunk`` objects.  Never empty when ``entries``
            is non-empty.
        """
        costs = [e.cost for e in entries]
        n = len(entries)

        if sum(costs) <= self._max_chunk_tokens:
            return [self._make_chunk(entries, doc_id, 0)]

        step: int = max(1, self._max_chunk_tokens - self._overlap_tokens)
        chunks: list[Chunk] = []
        window_index = 0
        i = 0  # start entry index

        while i < n:
            # Fill a window from entry[i] up to max_chunk_tokens.
            j = i
            budget = self._max_chunk_tokens
            while j < n:
                c = costs[j]
                if c > budget:
                    if j == i:  # single entry exceeds the limit — include it anyway
                        j += 1
                    break
                budget -= c
                j += 1

            chunks.append(self._make_chunk(entries[i:j], doc_id, window_index))
            window_index += 1

            if j >= n:
                break

            # Advance the start pointer by exactly `step` tokens.
            skipped = 0
            k = i
            while k < j and skipped < step:
                skipped += costs[k]
                k += 1
            if k == i:
                k = i + 1  # guarantee forward progress
            i = k

            # If the remaining tail fits in one window, emit it and stop —
            # avoids a redundant, near-duplicate final window.
            if i < n and sum(costs[i:]) <= self._max_chunk_tokens:
                chunks.append(self._make_chunk(entries[i:], doc_id, window_index))
                break

        return chunks

    # ------------------------------------------------------------------
    # Chunk factory
    # ------------------------------------------------------------------

    def _make_chunk(
        self, window: list[_Entry], doc_id: str, window_index: int
    ) -> Chunk:
        """Construct a single ``Chunk`` from one window slice of entries.

        Args:
            window:       Contiguous slice of ``_Entry`` objects for this window.
            doc_id:       Document identifier.
            window_index: 0-based position of this window within the document,
                          used for both ``chunk_id`` and ``metadata``.

        Returns:
            A fully populated ``Chunk``, ``vector_text`` identical to ``text``
            (no breadcrumb injection — see the class docstring).
        """
        text = self._render(window)
        coverage = self._coverage_metadata([e.node for e in window])
        first_node: Optional[LegalNode] = window[0].node if window else None

        return Chunk(
            chunk_id=f"{doc_id}-fixed-{window_index:04d}",
            doc_id=doc_id,
            text=text,
            hierarchy_path=" | ".join(coverage["covered_node_paths"]),
            level=first_node.depth if first_node is not None else 0,
            node_id=first_node.node_id if first_node is not None else None,
            metadata={
                "strategy": "fixed_size",
                "window_index": window_index,
                **coverage,
            },
            vector_text=text,
        )

    # ------------------------------------------------------------------
    # Text reconstruction — words joined by spaces, "\n" entries as real breaks
    # ------------------------------------------------------------------

    @staticmethod
    def _render(window: list[_Entry]) -> str:
        """Reconstruct a window's text, honouring embedded newline entries.

        Plain words are joined with a single space, matching
        ``HierarchicalChunker``'s ``" ".join(words)`` convention.  A ``"\\n"``
        entry replaces the pending inter-word space outright (no
        ``"word \\n word"`` artifact) so the rendered text shows a real line
        break exactly where :meth:`_flatten` put one — title separated from
        its content, and one node's block separated from the next node's
        title, per the flattening rule.

        Args:
            window: Contiguous slice of ``_Entry`` objects (non-empty).

        Returns:
            The window's rendered text, leading/trailing whitespace and
            newlines stripped.
        """
        pieces: list[str] = []
        for entry in window:
            if entry.text == _NEWLINE:
                while pieces and pieces[-1] == " ":
                    pieces.pop()
                pieces.append(_NEWLINE)
            else:
                if pieces and pieces[-1] not in ("", _NEWLINE):
                    pieces.append(" ")
                pieces.append(entry.text)
        return "".join(pieces).strip(" \n")

    # ------------------------------------------------------------------
    # Coverage manifest
    # ------------------------------------------------------------------

    @staticmethod
    def _coverage_metadata(covered_nodes: list[LegalNode]) -> dict[str, list[str]]:
        """Build the per-chunk covered-node manifest, deduped in first-seen order.

        ``covered_nodes`` lists the (possibly repeated) source node of every
        entry in a window; a node counts as covered the moment *any* of its
        entries falls inside the window — the same "partial coverage counts
        as full coverage" convention already used by
        ``HierarchicalChunker``'s overflow rule (see the class docstring).
        Two parallel lists are emitted: ``covered_node_ids`` (stable match
        keys, identical semantics to ``HierarchicalChunker`` /
        ``AdaptiveHierarchicalChunker``) and ``covered_node_paths`` (the same
        nodes' breadcrumbs, for auditing only).

        Args:
            covered_nodes: One entry per ``_Entry`` in the window (duplicates
                expected — most windows span many entries per node).

        Returns:
            ``{"covered_node_ids": [...], "covered_node_paths": [...]}``.
        """
        ids: list[str] = []
        paths: list[str] = []
        seen: set[str] = set()
        for n in covered_nodes:
            if n.node_id in seen:
                continue
            seen.add(n.node_id)
            ids.append(n.node_id)
            paths.append(n.breadcrumb_path)
        return {"covered_node_ids": ids, "covered_node_paths": paths}
