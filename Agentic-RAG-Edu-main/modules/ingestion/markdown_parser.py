from __future__ import annotations

import hashlib
import re
from typing import Any

import yaml

from core.interfaces.base_markdown_parser import BaseMarkdownParser
from core.models.document import Document
from utils.config_loader import load_config
from utils.logger import get_logger_from_config

# Regex that matches a YAML front-matter block at the very start of a file.
# The block must begin with --- on line 1 and close with --- or ... on its
# own line.  DOTALL is intentionally excluded so ^ and $ match line edges.
_FRONTMATTER_RE = re.compile(
    r"^---\s*\n(.*?)\n---\s*\n?",
    re.MULTILINE | re.DOTALL,
)


class PersianMarkdownParser(BaseMarkdownParser):
    """Concrete Markdown parser for Persian legal documents.

    Parent contract: core/interfaces/base_markdown_parser.py

    Responsibilities:
        - Convert a raw Markdown string into a Document object.
        - Extract YAML front-matter metadata (title, approval_date, …).

    Explicitly out of scope for this class:
        Markdown syntax cleanup (bold, italic, links, heading markers, etc.)
        is the sole responsibility of ``PersianNormalizer.clean_markdown_syntax()``.
        It must run *after* the hierarchy tree is built so that ``#`` heading
        markers survive long enough for ``MarkdownHierarchyExtractor`` to read
        them.  This class intentionally leaves raw_text untouched.

    Attributes:
        _config: Project configuration dict loaded from settings.yaml.
        _logger: Module-level logger instance.
    """

    def __init__(self) -> None:
        """Initialise the parser and set up config and logging."""
        self._config: dict[str, Any] = load_config()
        self._logger = get_logger_from_config(self._config, __name__)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def parse(self, raw_markdown: str) -> Document:
        """Parse a raw Markdown string into a Document object.

        Steps:
            1. Extract YAML front-matter → metadata dict.
            2. Strip the front-matter block from the text.
            3. Compute a stable doc_id from the body content hash.
            4. Return a Document with raw_text preserving all ``#`` markers.

        Note:
            ``source_path`` is left empty here because ``parse()`` receives
            a string, not a file path.  The caller (RAGOrchestrator) is
            responsible for setting ``doc.source_path`` after loading the
            file from disk.

        Args:
            raw_markdown: Full UTF-8 contents of a Markdown file.

        Returns:
            Document whose ``raw_text`` contains the intact body (including
            all heading markers) and whose ``metadata`` dict is populated
            from the front-matter block.
        """
        self._logger.debug("Parsing markdown document.")

        metadata = self.extract_frontmatter(raw_markdown)
        body = self._strip_frontmatter(raw_markdown)
        doc_id = self._compute_doc_id(body)

        self._logger.debug("Document parsed. doc_id=%s", doc_id)

        return Document(
            doc_id=doc_id,
            source_path="",
            raw_text=body,
            metadata=metadata,
        )

    def extract_frontmatter(self, raw_markdown: str) -> dict[str, Any]:
        """Extract the YAML front-matter block from a Markdown string.

        Looks for an optional ``---`` delimited block at the very start of
        the file.  If the block is absent or malformed, returns an empty
        dict rather than raising so the pipeline is never interrupted by a
        missing metadata field.

        Args:
            raw_markdown: Full contents of a Markdown file.

        Returns:
            Dict of key-value pairs parsed from the front-matter block,
            or an empty dict if no valid front-matter is present.
        """
        match = _FRONTMATTER_RE.match(raw_markdown)
        if not match:
            self._logger.debug("No front-matter block found.")
            return {}

        yaml_block = match.group(1)
        try:
            data = yaml.safe_load(yaml_block)
        except yaml.YAMLError as exc:
            self._logger.warning("Failed to parse front-matter YAML: %s", exc)
            return {}

        if not isinstance(data, dict):
            self._logger.warning(
                "Front-matter parsed to %s instead of dict; ignoring.",
                type(data).__name__,
            )
            return {}

        self._logger.debug("Front-matter extracted. keys=%s", list(data.keys()))
        return data

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _strip_frontmatter(self, raw_markdown: str) -> str:
        """Remove the front-matter block from the raw markdown string.

        If no front-matter is present the original string is returned
        unchanged.

        Args:
            raw_markdown: Full contents of a Markdown file.

        Returns:
            Markdown body with the ``---`` front-matter block removed.
        """
        return _FRONTMATTER_RE.sub("", raw_markdown, count=1).lstrip("\n")

    def _compute_doc_id(self, body: str) -> str:
        """Compute a short, stable identifier from the document body.

        Uses the first 8 hex characters of the MD5 digest of the UTF-8
        encoded body.  MD5 is chosen for speed only — this is not a
        security-sensitive context.  The doc_id is deterministic: the
        same body always yields the same id, supporting idempotent
        indexing runs.

        Args:
            body: Document body text after front-matter removal.

        Returns:
            8-character lowercase hex string (e.g. ``"a3f9c821"``).
        """
        return hashlib.md5(body.encode("utf-8")).hexdigest()[:8]
