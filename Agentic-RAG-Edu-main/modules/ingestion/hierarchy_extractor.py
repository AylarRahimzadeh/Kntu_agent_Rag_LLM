from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Optional

from core.interfaces.base_hierarchy_extractor import BaseHierarchyExtractor
from core.models.document import Document
from core.models.hierarchy import (
    HierarchyTree,
    LegalNode,
    LEVEL_TO_NODE_TYPE,
    NodeType,
)
from utils.config_loader import load_config
from utils.logger import get_logger_from_config

# ---------------------------------------------------------------------------
# Module-level compiled patterns  (constructed once, shared across all calls)
# ---------------------------------------------------------------------------

# Matches a Markdown ATX heading: 1–8 leading '#', a space, then the title.
# Group 1 = the '#' run  |  Group 2 = the title text.
# The '{1,8}' cap is the single authoritative source for MAX_HEADING_DEPTH;
# no secondary runtime check is needed in _parse_heading.
_HEADING_RE = re.compile(r"^(#{1,8})\s+(.+)$")

# A table row starts and ends with '|'.
_TABLE_ROW_RE = re.compile(r"^\s*\|.+\|\s*$")

# A table separator row contains only '|', '-', ':', and spaces.
_TABLE_SEP_RE = re.compile(r"^\s*\|[-:\s|]+\|\s*$")

# Breadcrumb separator — imported from the single authoritative source.
from core.constants import BREADCRUMB_SEP as _BREADCRUMB_SEP


# ---------------------------------------------------------------------------
# Module-level helpers
# ---------------------------------------------------------------------------

def _make_node_id(doc_id: str, counter: int) -> str:
    """Return a deterministic node id: ``"{doc_id}-node-{counter:04d}"``."""
    return f"{doc_id}-node-{counter:04d}"


def _table_title(table_lines: list[str]) -> str:
    """Human-readable title for a Table node, derived from its header row.

    Example: ``جدول: نیمسال ها / نام درس / تعداد واحد`` — enough for the admin
    to recognise the table in the tree without opening it.
    """
    if not table_lines:
        return "جدول"
    header = table_lines[0].strip().strip("|")
    labels = [cell.strip() for cell in header.split("|") if cell.strip()]
    if labels:
        return "جدول: " + " / ".join(labels[:3])
    return "جدول"


def default_estimate_tokens(text: str) -> int:
    """Character-based token-count heuristic: ``max(1, len(text) // 4)``.

    Public utility used by any module that needs a lightweight, dependency-free
    token estimate (e.g. ``PersianNormalizer``, ``HierarchicalChunker``).
    Importing this function is the single authoritative way to get the
    character-based fallback — no module should re-implement it locally.

    The factor of 4 chars/token is a well-established approximation for
    multilingual subword tokenisers (BPE / WordPiece).  For Persian text
    the true ratio is closer to 3.5, so using 4 gives a *conservative*
    (higher) estimate — the safe direction for overflow checks.

    Returns 0 for empty strings so callers can use the result directly as
    a boolean (falsy → no tokens) without a separate emptiness check.

    Args:
        text: Any plain-text string.

    Returns:
        Non-negative integer token estimate.
    """
    if not text:
        return 0
    return max(1, len(text) // 4)


# ---------------------------------------------------------------------------
# Per-document extraction context
# ---------------------------------------------------------------------------

@dataclass
class _ExtractionContext:
    """All mutable state needed for a single ``extract()`` call.

    By isolating per-document state here, ``MarkdownHierarchyExtractor``
    becomes fully stateless — nothing is written to ``self`` during
    extraction, so the same extractor instance can safely process
    multiple documents sequentially or concurrently.

    Attributes:
        doc_id:        Source document identifier (used for node_id generation).
        node_counter:  Monotonically increasing index for node_id generation.
        node_stack:    Ancestry stack: list of ``(depth, LegalNode)`` tuples.
                       Index 0 = root, index -1 = currently open node.
                       Invariant: the node at index -1 is always the one
                       whose content is currently being accumulated.
        content_lines: Lines collected for the currently open node.
    """

    doc_id:        str
    node_counter:  int                        = 0
    node_stack:    list[tuple[int, LegalNode]] = field(default_factory=list)
    content_lines: list[str]                  = field(default_factory=list)

    # ------------------------------------------------------------------
    # Convenience methods — keep the main parse loop readable
    # ------------------------------------------------------------------

    def next_node_id(self) -> str:
        """Allocate and return the next sequential node id."""
        nid = _make_node_id(self.doc_id, self.node_counter)
        self.node_counter += 1
        return nid

    def current_breadcrumb(self) -> str:
        """Build ``"root_title > … > current_node_title"`` from the stack.

        Must be called *before* the current node is popped from the stack
        (i.e. while it is still at index -1).
        """
        return _BREADCRUMB_SEP.join(n.title for _, n in self.node_stack)

    def flush_lines(self) -> list[str]:
        """Return the accumulated content lines and reset the buffer.

        Reassigns ``content_lines`` to a fresh empty list rather than
        calling ``.clear()`` so that the returned reference remains valid
        even if the caller holds it after the flush.
        """
        lines = self.content_lines
        self.content_lines = []
        return lines


# ---------------------------------------------------------------------------
# Module-level node finaliser
# ---------------------------------------------------------------------------

def _finalise_node(
    ctx:   _ExtractionContext,
    node:  LegalNode,
    lines: list[str],
) -> None:
    """Write all computed fields onto a node that is about to be closed.

    **Invariant**: ``node`` must be at ``ctx.node_stack[-1]`` when this
    function is called.  This ensures ``ctx.current_breadcrumb()`` returns
    the correct full path — root through ``node`` — without any extra
    tree traversal.

    Fields populated:
        ``content``, ``has_direct_content``, ``direct_token_count``,
        ``breadcrumb_path``, ``breadcrumb_token_count``.

    Why breadcrumb is computed here (not at creation time):
        A node's title might not yet be its final value when the node is
        first pushed onto the stack (the H1 root-title fix is one example).
        Computing breadcrumb at *close* time guarantees the title is stable.

    Args:
        ctx:   The active extraction context (provides breadcrumb + estimator).
        node:  The LegalNode whose fields are being finalised.
        lines: Raw content lines accumulated since this node was opened.
    """
    # ---- Content fields ------------------------------------------------
    raw = "\n".join(lines).strip()
    node.content            = raw
    node.has_direct_content = bool(raw)
    node.direct_token_count = default_estimate_tokens(raw)

    # ---- Breadcrumb fields ---------------------------------------------
    # breadcrumb_path  = "root_title > … > node_title"
    # breadcrumb_token_count lets the chunker compute:
    #     available_tokens = TOKEN_LIMIT - breadcrumb_token_count
    # NOTE: PersianNormalizer overwrites both counts with accurate values
    #       (from the real token estimator) after cleaning Markdown syntax.
    bp                          = ctx.current_breadcrumb()
    node.breadcrumb_path        = bp
    node.breadcrumb_token_count = default_estimate_tokens(bp)


# ---------------------------------------------------------------------------
# Extractor
# ---------------------------------------------------------------------------

class MarkdownHierarchyExtractor(BaseHierarchyExtractor):
    """Structural hierarchy extractor for Markdown documents.

    Parent contract: ``core/interfaces/base_hierarchy_extractor.py``

    Classification strategy
    ~~~~~~~~~~~~~~~~~~~~~~~
    Heading level (count of ``#`` chars) maps directly to ``NodeType`` via
    the module-level ``LEVEL_TO_NODE_TYPE`` dict.  No keyword analysis, no
    per-document instance state.  H1 → DOCUMENT, H2 → SECTION, …, H8 → ITEM.

    Tree construction algorithm
    ~~~~~~~~~~~~~~~~~~~~~~~~~~~
    ``_ExtractionContext.node_stack`` tracks the ancestry path (root →
    currently open node).  On each new heading:

    1. Pop all stack entries whose ``depth >= new_level``.
    2. The top of the stack after popping becomes the parent.
    3. Create a ``LegalNode``, link it, push it.

    Body lines (non-heading, non-table) are appended to
    ``_ExtractionContext.content_lines``.

    Table handling
    ~~~~~~~~~~~~~~
    A line that matches ``_TABLE_ROW_RE`` followed by ``_TABLE_SEP_RE`` starts
    an atomic table block.  All consecutive table lines are consumed into a
    single ``content_lines`` entry so the chunker never bisects a table.

    Statelessness guarantee
    ~~~~~~~~~~~~~~~~~~~~~~~
    All per-document mutable state lives in ``_ExtractionContext``.
    ``MarkdownHierarchyExtractor`` writes nothing to ``self`` during
    ``extract()``, making it safe to reuse across documents.

    Token counts
    ~~~~~~~~~~~~
    ``_finalise_node`` writes placeholder token counts using
    ``_default_estimate_tokens`` (char ÷ 4 heuristic).  These values are
    intentionally approximate: ``PersianNormalizer`` overwrites them with
    accurate counts (from the real token estimator) after stripping Markdown
    syntax.  Injecting a real tokeniser here would waste computation on
    unclean text and would be overwritten immediately anyway.

    Attributes:
        _config:  Project configuration dict (loaded once at init).
        _logger:  Module-level logger.
    """

    def __init__(self) -> None:
        """Initialise the extractor."""
        self._config: dict[str, Any] = load_config()
        self._logger = get_logger_from_config(self._config, __name__)

    # ------------------------------------------------------------------
    # Public API — BaseHierarchyExtractor contract
    # ------------------------------------------------------------------

    def extract(self, document: Document) -> HierarchyTree:
        """Build and return the complete hierarchy tree for a document.

        Algorithm (see class docstring for full detail):

        1. Create a DOCUMENT root node; push it onto the context stack.
        2. Iterate over every line:
           - Heading  → finalise the open node, adjust the stack,
             create a child node, push it.
           - Table    → consume atomically into content_lines.
           - Body     → append to content_lines.
        3. Finalise the last open node.
        4. Return the completed HierarchyTree.

        H1 special case: H1 updates the root's *title* (no new node is
        created) and its title is set *before* ``_finalise_node`` so that
        ``breadcrumb_path`` captures the real document title, not the
        metadata placeholder.

        Args:
            document: Produced by ``PersianMarkdownParser``.
                      ``raw_text`` must preserve all ``#`` heading markers.

        Returns:
            ``HierarchyTree`` whose root is a ``NodeType.DOCUMENT`` node
            with ``doc_id == document.doc_id``.
        """
        self._logger.debug(
            "Starting hierarchy extraction. doc_id=%s", document.doc_id
        )

        # ----------------------------------------------------------------
        # Initialise per-document context (no state written to self)
        # ----------------------------------------------------------------
        ctx = _ExtractionContext(doc_id=document.doc_id)

        # ----------------------------------------------------------------
        # Step 1 — create the root node
        # ----------------------------------------------------------------
        # Uses the front-matter 'title' key when available; falls back to
        # doc_id.  If the document has an H1 heading, its text will replace
        # this placeholder before _finalise_node is called (so the
        # breadcrumb_path always reflects the real title).
        root_node = LegalNode(
            node_id=ctx.next_node_id(),
            node_type=NodeType.DOCUMENT,
            title=document.metadata.get("title", document.doc_id),
            content="",
            depth=1,
        )
        ctx.node_stack.append((1, root_node))

        # ----------------------------------------------------------------
        # Step 2 — parse lines
        # ----------------------------------------------------------------
        lines = document.raw_text.splitlines()
        i = 0
        while i < len(lines):
            line = lines[i]

            # ---- Heading? -----------------------------------------------
            parsed = self._parse_heading(line)
            if parsed is not None:
                level, title = parsed

                # H1 — update root title, finalise root content, continue.
                # No new node is created; the document has exactly one root.
                # Title is updated FIRST so breadcrumb_path uses the real
                # document title rather than the metadata placeholder.
                if level == 1:
                    ctx.node_stack[0][1].title = title
                    _finalise_node(ctx, ctx.node_stack[0][1], ctx.flush_lines())
                    i += 1
                    continue

                # H2–H8 — close the currently open node, adjust ancestry,
                # open a new node.
                _finalise_node(ctx, ctx.node_stack[-1][1], ctx.flush_lines())

                # Pop all ancestors at depth >= new level.
                # Root (depth 1) is never popped because level >= 2 here.
                while len(ctx.node_stack) > 1 and ctx.node_stack[-1][0] >= level:
                    ctx.node_stack.pop()

                _, parent_node = ctx.node_stack[-1]
                node_type = LEVEL_TO_NODE_TYPE.get(level, NodeType.ITEM)

                new_node = LegalNode(
                    node_id=ctx.next_node_id(),
                    node_type=node_type,
                    title=title,
                    content="",
                    parent_id=parent_node.node_id,
                    depth=level,
                )
                parent_node.children.append(new_node)
                ctx.node_stack.append((level, new_node))
                i += 1
                continue

            # ---- Atomic table block -> first-class Table node ------------
            # Detection: table row line followed immediately by a separator.
            # The whole block becomes its own child node (NodeType.TABLE) so:
            #   * the admin can select it in the structure tree;
            #   * the table does not inflate the enclosing article's chunk;
            #   * the chunker can split it row-wise with a repeated header.
            # The node is finalised immediately and is NOT pushed onto the
            # stack: body lines after the table still belong to the parent.
            if _TABLE_ROW_RE.match(line) and i + 1 < len(lines):
                if _TABLE_SEP_RE.match(lines[i + 1]):
                    table_lines: list[str] = []
                    while i < len(lines) and (
                        _TABLE_ROW_RE.match(lines[i])
                        or _TABLE_SEP_RE.match(lines[i])
                    ):
                        table_lines.append(lines[i])
                        i += 1

                    parent = ctx.node_stack[-1][1]
                    table_node = LegalNode(
                        node_id=ctx.next_node_id(),
                        node_type=NodeType.TABLE,
                        title=_table_title(table_lines),
                        content="",
                        parent_id=parent.node_id,
                        depth=parent.depth + 1,
                    )
                    parent.children.append(table_node)
                    ctx.node_stack.append((table_node.depth, table_node))
                    _finalise_node(ctx, table_node, table_lines)
                    ctx.node_stack.pop()
                    continue

            # ---- Regular body line --------------------------------------
            ctx.content_lines.append(line)
            i += 1

        # ----------------------------------------------------------------
        # Step 3 — finalise the last open node
        # ----------------------------------------------------------------
        _finalise_node(ctx, ctx.node_stack[-1][1], ctx.flush_lines())

        self._logger.debug(
            "Extraction complete. doc_id=%s  nodes=%d",
            document.doc_id,
            ctx.node_counter,
        )

        return HierarchyTree(
            doc_id=document.doc_id,
            root=root_node,
            metadata=dict(document.metadata or {}),
        )

    # ------------------------------------------------------------------
    # Private helpers — BaseHierarchyExtractor contract
    # ------------------------------------------------------------------

    def _parse_heading(self, line: str) -> Optional[tuple[int, str]]:
        """Detect and parse a Markdown ATX heading line.

        The upper-bound on heading level is enforced by the ``{1,8}``
        quantifier in ``_HEADING_RE`` — no secondary runtime check is
        required.

        Args:
            line: A single raw line from ``document.raw_text``.

        Returns:
            ``(level, title)`` where ``level ∈ [1, 8]`` and ``title`` is
            the heading text stripped of ``#`` markers and whitespace,
            or ``None`` if the line is not a valid ATX heading.
        """
        match = _HEADING_RE.match(line)
        if match is None:
            return None
        return len(match.group(1)), match.group(2).strip()

    def _estimate_tokens(self, text: str) -> int:
        """Return a character-based token estimate (satisfies BaseHierarchyExtractor).

        Delegates to the public ``default_estimate_tokens`` utility (``len // 4``).
        Accurate counts are computed by ``PersianNormalizer`` after text cleaning.

        Args:
            text: Any plain-text string.

        Returns:
            Non-negative integer token estimate.
        """
        return default_estimate_tokens(text)
