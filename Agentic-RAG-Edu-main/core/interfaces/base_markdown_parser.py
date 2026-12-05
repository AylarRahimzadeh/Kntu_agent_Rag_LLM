from __future__ import annotations
from abc import ABC, abstractmethod
from core.models.document import Document


class BaseMarkdownParser(ABC):
    """Contract for parsing Persian legal documents written in Markdown format.

    Responsibilities scoped to this interface:
        - Converting raw Markdown text into a Document object.
        - Extracting YAML front-matter metadata blocks.

    Explicitly out of scope for this interface:
        - Stripping Markdown syntax tokens from content.  That responsibility
          belongs exclusively to ``PersianNormalizer.clean_markdown_syntax()``,
          which must be called *after* the hierarchy tree is built so that
          ``#`` heading markers are not destroyed before the extractor reads
          them.  Placing the cleanup contract here would imply it could
          legitimately be called on raw documents, which it must not.
        - Mapping header levels to NodeType values.
        - Building the legal hierarchy tree.

    No business logic is permitted in this layer.
    Implementations live in modules/ingestion/.
    """

    @abstractmethod
    def parse(self, raw_markdown: str) -> Document:
        """Parse a raw Markdown string into a Document object.

        The returned Document's ``raw_text`` must preserve all ``#`` heading
        markers intact so that ``BaseHierarchyExtractor`` can use them as
        structural signals.  Markdown syntax cleanup is intentionally deferred
        to ``PersianNormalizer`` which operates on the completed tree.

        Args:
            raw_markdown: Full contents of a Markdown file.

        Returns:
            Document whose raw_text contains the intact body (including all
            heading markers) and whose metadata dict is populated from the
            front-matter block.
        """
        raise NotImplementedError

    @abstractmethod
    def extract_frontmatter(self, raw_markdown: str) -> dict:
        """Extract the YAML front-matter block from a Markdown string.

        The front-matter is the optional ``---`` delimited YAML block
        at the very beginning of the file (title, date, regulation_id, etc.).

        Args:
            raw_markdown: Full contents of a Markdown file.

        Returns:
            Dict of key-value pairs parsed from the front-matter block,
            or an empty dict if no front-matter is present.
        """
        raise NotImplementedError
