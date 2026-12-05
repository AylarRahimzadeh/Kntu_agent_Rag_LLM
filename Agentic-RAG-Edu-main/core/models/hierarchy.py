from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


class NodeType(Enum):
    """Structural taxonomy for Markdown-based document hierarchy.

    Maps each Markdown heading level (H1–H8) to a neutral structural label.
    Labels are intentionally language-agnostic — they carry no Persian legal
    semantics — so the extractor works on any Markdown document regardless
    of its domain or writing style.

    The string values are English identifiers used in serialisation, logging,
    and the graph store layer.  They do NOT contain Persian keywords, because
    header classification is now driven purely by heading level (number of #
    characters), not by content-based keyword matching.

    Members:
        DOCUMENT    : H1 — root node, always the document title.
        SECTION     : H2 — top-level structural division.
        SUBSECTION  : H3 — subdivision of a section.
        DIVISION    : H4 — subdivision of a subsection.
        SUBDIVISION : H5 — subdivision of a division.
        PART        : H6 — subdivision of a subdivision.
        SEGMENT     : H7 — subdivision of a part.
        ITEM        : H8 — finest structural granularity.
        TABLE       : Markdown table block — not a heading, but a structural
                      leaf so tables are addressable and chunked row-wise.
    """

    DOCUMENT    = "Document"     # H1
    SECTION     = "Section"      # H2
    SUBSECTION  = "SubSection"   # H3
    DIVISION    = "Division"     # H4
    SUBDIVISION = "SubDivision"  # H5
    PART        = "Part"         # H6
    SEGMENT     = "Segment"      # H7
    ITEM        = "Item"         # H8
    TABLE       = "Table"        # Markdown table block


# Immutable mapping from Markdown heading level to NodeType.
# Defined at module level so it is constructed exactly once.
LEVEL_TO_NODE_TYPE: dict[int, NodeType] = {
    1: NodeType.DOCUMENT,
    2: NodeType.SECTION,
    3: NodeType.SUBSECTION,
    4: NodeType.DIVISION,
    5: NodeType.SUBDIVISION,
    6: NodeType.PART,
    7: NodeType.SEGMENT,
    8: NodeType.ITEM,
}

# Maximum supported heading depth (mirrors the {1,8} cap in _HEADING_RE).
MAX_HEADING_DEPTH: int = 8


@dataclass
class LegalNode:
    """A single node in the structural hierarchy tree of a document.

    Each node corresponds to exactly one Markdown heading and the body
    text that immediately follows it (before the next heading of equal
    or higher rank).  Child nodes are headings nested inside this one.

    Design note — why breadcrumb fields live here
    ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
    The embedding model (ParsBERT) has a hard 512-token limit that applies
    to the *full* vector_text, not just the content.  Because
    ``vector_text = breadcrumb_path + ": " + content``, the chunker must
    know how many tokens the breadcrumb consumes *before* deciding how
    much content it can fit.  Pre-computing both counts in the extractor
    means the chunker never has to re-traverse the tree or re-run token
    estimation.

    ``available_tokens = TOKEN_LIMIT - breadcrumb_token_count``

    Attributes:
        node_id: Unique identifier for this node, generated as
            ``"{doc_id}-node-{counter:04d}"``.
        node_type: Structural type derived from the heading level
            (e.g. H2 → NodeType.SECTION).
        title: Display title extracted from the heading line with the
            ``#`` markers and leading/trailing whitespace removed.
        content: Raw body text of this node — the lines between this
            heading and the next heading of equal-or-higher rank.
            Does NOT include child-node content.
            Empty string when the heading is immediately followed by a
            sub-heading (empty-parent case).
        children: Ordered list of direct child LegalNodes.
        parent_id: ``node_id`` of the parent node; ``None`` for the root.
        depth: Heading level (1-based).  H1 root = 1, H2 = 2, …, H8 = 8.
            Matches the number of ``#`` characters on the source line.
        has_direct_content: ``True`` when ``content`` is non-empty after
            stripping whitespace.
            Pre-computed by the extractor so the chunker avoids redundant
            string evaluation.
        direct_token_count: Estimated token count of ``content`` alone.
            Computed by the injected token estimator (default: ``len // 4``).
            Used for overflow/underflow decisions in the chunker.
        breadcrumb_path: Human-readable ancestry path from the document
            root to this node, inclusive.
            Format: ``"root_title > … > node_title"``
            Example: ``"شیوه‌نامه > ماده ۲ > بند ۳"``
            Combined with content by the chunker to form the final
            ``vector_text`` passed to the embedding model.
        breadcrumb_token_count: Estimated token count of ``breadcrumb_path``
            alone.  Lets the chunker compute the available content budget:
            ``available = TOKEN_LIMIT - breadcrumb_token_count``
            without re-running token estimation.
    """

    # ------------------------------------------------------------------
    # Required (no default) — must be supplied at construction time
    # ------------------------------------------------------------------
    node_id:   str
    node_type: NodeType
    title:     str
    content:   str

    # ------------------------------------------------------------------
    # Optional with defaults — populated incrementally by the extractor
    # ------------------------------------------------------------------
    children:              list[LegalNode] = field(default_factory=list)
    parent_id:             Optional[str]   = None
    depth:                 int             = 1
    has_direct_content:    bool            = False
    direct_token_count:    int             = 0
    breadcrumb_path:       str             = ""
    breadcrumb_token_count: int            = 0


@dataclass
class HierarchyTree:
    """Complete structural hierarchy tree for a single document.

    Attributes:
        doc_id: Identifier of the source document (matches Document.doc_id).
        root:   Root LegalNode of the tree (always NodeType.DOCUMENT).
        metadata: Document-level metadata extracted from YAML front-matter
            (regulation title, approval year/date, issuer, …).  Propagated to
            every chunk so retrieval results can cite the exact edition.
    """

    doc_id: str
    root:   LegalNode
    metadata: dict = field(default_factory=dict)
