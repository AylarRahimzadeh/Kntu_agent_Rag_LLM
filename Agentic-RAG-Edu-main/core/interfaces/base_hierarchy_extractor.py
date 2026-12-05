from __future__ import annotations

from abc import ABC, abstractmethod

from core.models.document import Document
from core.models.hierarchy import HierarchyTree


class BaseHierarchyExtractor(ABC):
    """Contract for building a structural hierarchy tree from a Markdown document.

    Architecture decision — Level-based classification:
        Header-to-NodeType mapping is driven purely by the number of leading
        ``#`` characters (heading level).  There is no keyword-based content
        analysis.  This makes the extractor language-agnostic and removes the
        fragile ``_header_map`` state machine from the previous design.

        Mapping: H1→DOCUMENT, H2→SECTION, H3→SUBSECTION, … H8→ITEM.
        (Defined in ``core.models.hierarchy.LEVEL_TO_NODE_TYPE``.)

    Responsibilities scoped to this interface:
        - Parse Markdown heading lines to determine depth and title.
        - Build the parent-child tree from heading nesting.
        - Accumulate direct body text for each node.
        - Populate ``has_direct_content`` and ``direct_token_count`` on every
          LegalNode so the chunker can apply its rules without re-parsing.

    Explicitly out of scope:
        - Chunking, splitting, or merging of content.
        - Embedding or vectorisation.
        - Any LLM call.

    No business logic is permitted in this layer.
    Implementations live in modules/ingestion/.
    """

    @abstractmethod
    def extract(self, document: Document) -> HierarchyTree:
        """Build and return the complete hierarchy tree for a document.

        Processing contract:
            1. Split ``document.raw_text`` into lines.
            2. For each line, detect whether it is a Markdown heading.
            3. On a heading: open a new LegalNode at the correct depth,
               close any open nodes at equal-or-deeper depth, and link
               the new node to its parent.
            4. On a non-heading: append the line to the current node's
               content buffer.
            5. After all lines: finalise every open node (trim content,
               set ``has_direct_content``, compute ``direct_token_count``).
            6. Return the completed HierarchyTree.

        Args:
            document: Document produced by a BaseMarkdownParser.
                      ``document.raw_text`` must preserve all ``#`` markers.

        Returns:
            HierarchyTree rooted at a NodeType.DOCUMENT node whose
            ``doc_id`` matches ``document.doc_id``.
        """
        raise NotImplementedError

    @abstractmethod
    def _parse_heading(self, line: str) -> tuple[int, str] | None:
        """Detect and parse a Markdown heading line.

        Args:
            line: A single line from the raw document text.

        Returns:
            A ``(level, title)`` tuple where ``level`` is the number of
            leading ``#`` characters (1–8) and ``title`` is the heading
            text with ``#`` markers and surrounding whitespace removed.
            Returns ``None`` if the line is not a Markdown heading or if
            the heading level exceeds ``MAX_HEADING_DEPTH``.
        """
        raise NotImplementedError

    @abstractmethod
    def _estimate_tokens(self, text: str) -> int:
        """Estimate the token count of a text string without a tokeniser.

        Args:
            text: Any string.

        Returns:
            Integer approximation of the token count.
        """
        raise NotImplementedError
