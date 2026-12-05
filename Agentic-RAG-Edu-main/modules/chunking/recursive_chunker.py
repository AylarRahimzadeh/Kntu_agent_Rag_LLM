from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Optional

from core.interfaces.base_chunker import BaseChunker
from core.models.document import Chunk
from core.models.hierarchy import HierarchyTree, LegalNode
from modules.ingestion.hierarchy_extractor import default_estimate_tokens
from utils.config_loader import load_config
from utils.logger import get_logger_from_config


#: Default separator hierarchy.  Identical to LangChain's
#: ``RecursiveCharacterTextSplitter`` defaults: paragraphs first, then lines,
#: then words, then — as a last resort — individual characters.
DEFAULT_SEPARATORS: list[str] = ["\n\n", "\n", " ", ""]


@dataclass
class _Span:
    """A slice of source text carrying its absolute character offsets.

    ``start``/``end`` index into the chunker's ``full_text`` buffer, so any
    *consecutive* run of spans re-joins to the exact original substring and
    the set of source nodes overlapped by ``[start, end)`` is the chunk's
    provenance — no post-hoc text search is required to build
    ``covered_node_ids``.
    """

    text: str
    start: int
    end: int


def _split_with_spans(text: str, base: int, sep: str) -> list[_Span]:
    """Split ``text`` on ``sep``, attaching absolute offsets to each piece.

    ``str.split`` + ``sep.join`` round-trips exactly, so joining any
    consecutive run of the returned spans reproduces the corresponding source
    substring character-for-character.

    Args:
        text: The string to split.
        base: Absolute offset of ``text[0]`` in the source buffer.
        sep: Separator.  ``""`` splits into individual characters.

    Returns:
        Ordered list of spans covering ``text`` contiguously.
    """
    if sep == "":
        return [_Span(ch, base + i, base + i + 1) for i, ch in enumerate(text)]
    parts = text.split(sep)
    out: list[_Span] = []
    pos = base
    for k, part in enumerate(parts):
        out.append(_Span(part, pos, pos + len(part)))
        pos += len(part) + (len(sep) if k < len(parts) - 1 else 0)
    return out


def _merge_spans(
    spans: list[_Span],
    join_sep: str,
    token_fn: Callable[[str], int],
    chunk_size: int,
    chunk_overlap: int,
) -> list[_Span]:
    """Greedily merge spans into chunks of ``≤ chunk_size`` with overlap.

    Faithful port of LangChain ``RecursiveCharacterTextSplitter._merge_splits``
    with span bookkeeping added: pieces accumulate while the running total
    (piece costs plus separator costs, all measured with ``token_fn``) fits;
    on overflow the batch is emitted and leading pieces are dropped until the
    remainder fits the overlap budget.  Every emitted chunk joins a
    consecutive run of spans, so its ``(start, end)`` offsets stay exact.

    Args:
        spans: Non-empty list of small spans (each ``token_fn ≤ chunk_size``).
        join_sep: Separator used to re-join pieces (the separator that split
            them, so the join round-trips).
        token_fn: ``(text) -> int`` cost callable — the embedder's tokenizer
            in production, never a character count.
        chunk_size: Hard token ceiling per emitted chunk.
        chunk_overlap: Token overlap between consecutive emitted chunks.

    Returns:
        Ordered list of merged chunk-spans.  Never empty when ``spans`` is
        non-empty.
    """
    sep_cost = token_fn(join_sep) if join_sep else 0
    docs: list[_Span] = []
    current: list[_Span] = []
    total = 0

    def _joined(batch: list[_Span]) -> _Span:
        return _Span(
            join_sep.join(s.text for s in batch),
            batch[0].start,
            batch[-1].end,
        )

    for span in spans:
        cost = token_fn(span.text)
        if current and total + cost + sep_cost > chunk_size:
            docs.append(_joined(current))
            # Drop leading pieces until the remainder fits the overlap
            # budget (or would fit together with the new piece).
            while current and (
                total > chunk_overlap
                or (
                    total + cost + (sep_cost if current else 0) > chunk_size
                    and total > 0
                )
            ):
                dropped = current.pop(0)
                total -= token_fn(dropped.text) + (sep_cost if current else 0)
        current.append(span)
        total += cost + (sep_cost if len(current) > 1 else 0)

    if current:
        docs.append(_joined(current))
    return docs


def split_text_with_spans(
    text: str,
    base_offset: int,
    separators: list[str],
    token_fn: Callable[[str], int],
    chunk_size: int,
    chunk_overlap: int,
) -> list[_Span]:
    """Recursively split ``text`` into budget-fitting spans with offsets.

    Faithful port of LangChain ``RecursiveCharacterTextSplitter._split_text``
    operating on offset-carrying spans instead of plain strings, with
    ``token_fn`` as the length function (the roadmap mandates the embedder's
    tokenizer, never character length, for Persian):

    1. Pick the first separator occurring in ``text`` (``""`` matches
       everything and splits into characters).
    2. Split; pieces within budget accumulate for greedy overlap-merging;
       oversized pieces flush the accumulator and recurse with the *remaining*
       (finer) separators.
    3. A piece that is still oversized when no separators remain is emitted
       atomically — the splitter never drops content.

    Merging (with overlap) happens at every recursion level, exactly as in
    LangChain: overlap is shared *within* one merge batch, not across batches.
    Size comparisons use ``<= chunk_size`` (the repo convention; LangChain
    uses strict ``<`` — the one deliberate deviation, documented here).

    Args:
        text: Source string (a contiguous slice of the document buffer).
        base_offset: Absolute offset of ``text[0]`` in the document buffer.
        separators: Ordered separator list, coarse to fine.
        token_fn: ``(text) -> int`` cost callable.
        chunk_size: Hard token ceiling per emitted span.
        chunk_overlap: Token overlap between consecutive emitted spans.

    Returns:
        Ordered list of spans covering ``text`` (overlapping at the edges by
        up to ``chunk_overlap`` tokens where a split occurred).
    """
    sep = separators[-1]
    rest: list[str] = []
    for i, s in enumerate(separators):
        if s == "" or s in text:
            sep = s
            rest = separators[i + 1 :]
            break

    pieces = _split_with_spans(text, base_offset, sep)
    final: list[_Span] = []
    good: list[_Span] = []

    def _flush() -> None:
        if good:
            final.extend(_merge_spans(good, sep, token_fn, chunk_size, chunk_overlap))
            good.clear()

    for piece in pieces:
        if token_fn(piece.text) <= chunk_size:
            good.append(piece)
        else:
            _flush()
            if not rest:
                final.append(piece)  # atomic: cannot split further, never drop
            else:
                final.extend(
                    split_text_with_spans(
                        piece.text, piece.start, rest,
                        token_fn, chunk_size, chunk_overlap,
                    )
                )
    _flush()
    return final


class RecursiveChunker(BaseChunker):
    """Generic recursive-split baseline (roadmap B2) behind ``BaseChunker``.

    Parent contract: ``core/interfaces/base_chunker.py``

    This is the "standard generic baseline" the thesis compares the adaptive
    chunker against: LangChain ``RecursiveCharacterTextSplitter`` semantics —
    split on ``["\\n\\n", "\\n", " ", ""]`` preferring the coarsest boundary
    that fits, cap each chunk with the embedder's tokenizer as the length
    function — reimplemented on offset-carrying spans (see
    :func:`split_text_with_spans`) instead of importing LangChain, so the
    project's ``numpy==1.26.4`` / ``chromadb==0.5.0`` pins stay untouched and
    the splitter runs offline.  The algorithm is a faithful port (merge +
    overlap logic identical); the one deliberate deviation is ``<=`` instead
    of ``<`` in size comparisons, matching this repo's convention.

    What it sees
    ------------
    The same naive flattened view as ``FixedSizeChunker``: every node's title
    followed by its direct content, pre-order, titles ``#``-stripped.  The
    *only* difference from B1 is the splitting algorithm (recursive
    separator preference vs fixed sliding window), which makes B1-vs-B2 a
    clean one-variable comparison.  Like B1 it has no floor/min merging, no
    table atomicity (tables slice mid-row — accepted baseline damage,
    spec §7 row 5), and ``vector_text == text`` (no breadcrumb injection).

    Provenance (``covered_node_ids``)
    ----------------------------------
    Every character of the flattened buffer is owned by exactly one node
    (titles, contents, and their line breaks alike), and every chunk is an
    exact ``[start, end)`` slice of that buffer — so the covered set is read
    off span overlaps, never searched, and ``mapping_coverage`` is 1.0 by
    construction.  Semantics match the manifest the other chunkers emit, so
    the evaluation harness scores this chunker unmodified.

    Word safety
    -----------
    Splits happen only at separator boundaries (paragraph → line → space), so
    Persian ZWNJ compounds (e.g. «کتاب‌های») are never cut — the ``""``
    character fallback only fires for pathological spaceless strings.  No
    hazm dependency is needed for this reason.

    Attributes:
        _max_chunk_tokens: Hard token ceiling per chunk.
        _overlap_tokens: Token overlap between consecutive chunks.
        _separators: Ordered separator list, coarse to fine.
        _token_fn: Token-estimation callable ``(text: str) -> int``.
    """

    def __init__(
        self,
        max_chunk_tokens: Optional[int] = None,
        overlap_tokens: Optional[int] = None,
        separators: Optional[list[str]] = None,
        token_estimator: Optional[Callable[[str], int]] = None,
        config_override: Optional[dict[str, Any]] = None,
    ) -> None:
        """Initialise the chunker, reading overrides from ``config/settings.yaml``.

        Args:
            max_chunk_tokens: Hard token ceiling per chunk.  When None, falls back
                to ``chunking.max_chunk_tokens`` in settings.yaml (default 512).
            overlap_tokens: Overlap between consecutive chunks.  When None, falls
                back to ``chunking.overlap_tokens`` in settings.yaml (default 64).
            separators: Ordered separator list, coarse to fine.  Defaults to
                ``DEFAULT_SEPARATORS`` (LangChain's list).
            token_estimator: Optional callable ``(text: str) -> int``.  When
                ``None``, falls back to ``max(1, len(text) // 4)``.  Production
                code must inject the active embedding model's real tokenizer
                so chunk boundaries match the model's true subword budget.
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
        self._separators: list[str] = (
            list(separators) if separators else list(DEFAULT_SEPARATORS)
        )
        self._token_fn: Callable[[str], int] = (
            token_estimator if token_estimator is not None else default_estimate_tokens
        )

    # ------------------------------------------------------------------
    # BaseChunker contract
    # ------------------------------------------------------------------

    def chunk(self, tree: HierarchyTree) -> list[Chunk]:
        """Recursively split the flattened document into budgeted chunks.

        Args:
            tree: Fully normalised ``HierarchyTree`` from ``IngestionPipeline``.

        Returns:
            Ordered list of ``Chunk`` objects in document reading order.
            Empty when the document has no title and no content anywhere.
        """
        self._logger.debug("Recursive chunking doc_id=%s", tree.doc_id)
        full_text, segments = self._flatten(tree.root)
        if not full_text.strip():
            return []

        spans = split_text_with_spans(
            full_text, 0, self._separators,
            self._token_fn, self._max_chunk_tokens, self._overlap_tokens,
        )

        chunks: list[Chunk] = []
        for i, span in enumerate(spans):
            if not span.text.strip():
                continue
            covered = self._covering_nodes(segments, span.start, span.end)
            if not covered:  # unreachable by construction; guard anyway
                continue
            coverage = self._mapping_coverage(segments, span.start, span.end)
            if coverage < 0.99:
                self._logger.warning(
                    "doc_id=%s chunk %d mapping_coverage=%.3f below 0.99 gate",
                    tree.doc_id, i, coverage,
                )
            chunks.append(self._make_chunk(span, covered, tree.doc_id, i, coverage))

        self._logger.debug(
            "Produced %d recursive chunks for doc_id=%s", len(chunks), tree.doc_id
        )
        return chunks

    def get_config(self) -> dict[str, Any]:
        """Return the active configuration parameters of this chunker.

        Returns:
            Dict with keys: ``strategy``, ``max_chunk_tokens``,
            ``overlap_tokens``, ``separators``.
        """
        return {
            "strategy": "recursive",
            "max_chunk_tokens": self._max_chunk_tokens,
            "overlap_tokens": self._overlap_tokens,
            "separators": list(self._separators),
        }

    # ------------------------------------------------------------------
    # Step 1 — flatten the tree into one string with owned segments
    # ------------------------------------------------------------------

    def _flatten(self, root: LegalNode) -> tuple[str, list[tuple[int, int, LegalNode]]]:
        """Pre-order flattening into a single buffer with per-node segments.

        Rule (mirrors ``FixedSizeChunker``'s naive view): every node emits its
        title plus ``"\\n"``, then — only when it has direct content — its
        verbatim content plus ``"\\n"``.  Content stays verbatim (not
        whitespace-normalised) so paragraph breaks survive for the recursive
        splitter to prefer.  Every emitted character, including line breaks,
        is attributed to its node in ``segments``.

        Args:
            root: Root ``LegalNode`` of a normalised ``HierarchyTree``.

        Returns:
            ``(full_text, segments)`` where each segment is
            ``(start, end, node)`` and segments tile the buffer contiguously.
        """
        buf: list[str] = []
        segments: list[tuple[int, int, LegalNode]] = []
        pos = 0
        for node in self._iter_nodes(root):
            title = node.title.strip()
            if title:
                buf.append(title)
                segments.append((pos, pos + len(title), node))
                pos += len(title)
                buf.append("\n")
                segments.append((pos, pos + 1, node))
                pos += 1
            if node.has_direct_content:
                content = node.content
                buf.append(content)
                segments.append((pos, pos + len(content), node))
                pos += len(content)
                buf.append("\n")
                segments.append((pos, pos + 1, node))
                pos += 1
        return "".join(buf), segments

    @staticmethod
    def _iter_nodes(node: LegalNode):
        """Pre-order traversal yielding every node in the subtree, root first."""
        yield node
        for child in node.children:
            yield from RecursiveChunker._iter_nodes(child)

    # ------------------------------------------------------------------
    # Step 2 — span → provenance + Chunk factory
    # ------------------------------------------------------------------

    @staticmethod
    def _covering_nodes(
        segments: list[tuple[int, int, LegalNode]], start: int, end: int
    ) -> list[LegalNode]:
        """Nodes whose segments overlap ``[start, end)``, in document order."""
        out: list[LegalNode] = []
        seen: set[str] = set()
        for a, b, node in segments:
            if a < end and b > start and node.node_id not in seen:
                seen.add(node.node_id)
                out.append(node)
        return out

    @staticmethod
    def _mapping_coverage(
        segments: list[tuple[int, int, LegalNode]], start: int, end: int
    ) -> float:
        """Fraction of ``[start, end)`` characters owned by some node.

        The roadmap (§3.2) requires a ≥ 99% character-coverage gate for the
        external splitters' span→node remapping.  By construction every buffer
        character is owned (``_flatten`` emits only attributed text), so this
        is 1.0 unless a caller passes foreign offsets; it is logged per chunk
        and stored in metadata as ``mapping_coverage``.
        """
        if end <= start:
            return 0.0
        owned = sum(max(0, min(b, end) - max(a, start)) for a, b, _ in segments)
        return owned / (end - start)

    def _make_chunk(
        self, span: _Span, covered: list[LegalNode], doc_id: str,
        index: int, mapping_coverage: float,
    ) -> Chunk:
        """Construct a single ``Chunk`` from a span and its covering nodes.

        Args:
            span: The chunk's exact ``[start, end)`` slice of the document
                buffer (rendered verbatim as ``text`` and ``vector_text``).
            covered: Covering nodes in document order (first node anchors
                ``level`` / ``node_id``).
            doc_id: Document identifier.
            index: 0-based chunk position, used for ``chunk_id``.
            mapping_coverage: Fraction of span characters owned by some
                node (1.0 by construction; stored for the audit gate).

        Returns:
            A fully populated ``Chunk``; ``vector_text`` identical to
            ``text`` (no breadcrumb injection — see the class docstring).
        """
        first = covered[0]
        return Chunk(
            chunk_id=f"{doc_id}-recursive-{index:04d}",
            doc_id=doc_id,
            text=span.text,
            hierarchy_path=" | ".join(n.breadcrumb_path for n in covered),
            level=first.depth,
            node_id=first.node_id,
            metadata={
                "strategy": "recursive",
                "chunk_index": index,
                "mapping_coverage": mapping_coverage,
                **self._coverage_metadata(covered),
            },
            vector_text=span.text,
        )

    @staticmethod
    def _coverage_metadata(covered: list[LegalNode]) -> dict[str, list[str]]:
        """Per-chunk covered-node manifest, deduped in first-seen order."""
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
