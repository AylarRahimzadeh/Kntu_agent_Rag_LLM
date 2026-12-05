from __future__ import annotations

from typing import Any, Callable, Optional

from core.interfaces.base_hierarchy_extractor import BaseHierarchyExtractor
from core.interfaces.base_markdown_parser import BaseMarkdownParser
from core.interfaces.base_normalizer import BaseNormalizer
from core.models.hierarchy import HierarchyTree
from modules.ingestion.hierarchy_extractor import MarkdownHierarchyExtractor
from modules.ingestion.markdown_parser import PersianMarkdownParser
from modules.preprocessing.persian_normalizer import PersianNormalizer
from utils.config_loader import load_config
from utils.logger import get_logger_from_config


class IngestionPipeline:
    """Facade that chains Parser → Extractor → Normalizer into one call.

    Callers (e.g. ``RAGOrchestrator``) hand raw Markdown text in and receive
    a fully normalised ``HierarchyTree`` back.  No caller needs to know which
    concrete parser, extractor, or normalizer is in use; swapping any of the
    three requires only a constructor argument change.

    Pipeline stages:

    1. **Parse** — ``BaseMarkdownParser.parse()`` converts the raw Markdown
       string into a ``Document``, extracting front-matter metadata and
       preserving all ``#`` heading markers in ``raw_text``.

    2. **Extract** — ``BaseHierarchyExtractor.extract()`` walks the document
       line by line, builds the ``LegalNode`` tree, and writes placeholder
       token counts (``len // 4`` heuristic) onto every node.

    3. **Normalize** — ``BaseNormalizer.normalize_tree()`` strips Markdown
       syntax tokens, applies Hazm Persian normalisation, rebuilds every
       node's ``breadcrumb_path``, and overwrites placeholder token counts
       with accurate post-normalisation values from ``token_estimator``.

    Dependency injection
    ~~~~~~~~~~~~~~~~~~~~
    All three stages accept concrete implementations via the constructor.
    Defaults are the production implementations so that the pipeline can be
    used with zero configuration in simple scripts and notebooks:

    .. code-block:: python

        # Zero-config production use
        pipeline = IngestionPipeline()
        tree = pipeline.run(raw_markdown)

        # Inject a real BERT tokeniser for accurate token counts
        tokenizer = PersianTokenizer()
        pipeline = IngestionPipeline(token_estimator=tokenizer.count_tokens)
        tree = pipeline.run(raw_markdown)

        # Swap in a custom parser for a different Markdown dialect
        pipeline = IngestionPipeline(parser=MyCustomParser())

    Attributes:
        _parser:    Converts raw Markdown text into a ``Document`` object.
        _extractor: Builds the ``HierarchyTree`` from a ``Document``.
        _normalizer: Cleans and normalises every node in the tree in-place.
    """

    def __init__(
        self,
        parser: Optional[BaseMarkdownParser] = None,
        extractor: Optional[BaseHierarchyExtractor] = None,
        normalizer: Optional[BaseNormalizer] = None,
        token_estimator: Optional[Callable[[str], int]] = None,
    ) -> None:
        """Initialise the pipeline with optional dependency overrides.

        When a dependency is ``None``, the corresponding production
        implementation is constructed with default settings.  Passing
        ``token_estimator`` only affects the default ``PersianNormalizer``
        instance; if you supply a custom ``normalizer`` you must configure
        its token estimator yourself.

        Args:
            parser:          Converts raw Markdown to ``Document``.  Defaults
                             to ``PersianMarkdownParser()``.
            extractor:       Builds ``HierarchyTree`` from ``Document``.
                             Defaults to ``MarkdownHierarchyExtractor()``.
            normalizer:      Cleans and normalises the tree in-place.
                             Defaults to ``PersianNormalizer(token_estimator=…)``.
            token_estimator: ``(text: str) -> int`` callable injected into the
                             default ``PersianNormalizer``.  When ``None``, the
                             normalizer falls back to the ``len // 4`` heuristic.
                             Ignored when ``normalizer`` is supplied explicitly.
        """
        self._config: dict[str, Any] = load_config()
        self._logger = get_logger_from_config(self._config, __name__)

        self._parser: BaseMarkdownParser = (
            parser if parser is not None else PersianMarkdownParser()
        )
        self._extractor: BaseHierarchyExtractor = (
            extractor if extractor is not None else MarkdownHierarchyExtractor()
        )
        self._normalizer: BaseNormalizer = (
            normalizer
            if normalizer is not None
            else PersianNormalizer(token_estimator=token_estimator)
        )

        self._logger.debug(
            "IngestionPipeline ready. parser=%s extractor=%s normalizer=%s",
            type(self._parser).__name__,
            type(self._extractor).__name__,
            type(self._normalizer).__name__,
        )

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def normalize_text(self, text: str) -> str:
        """Normalize a single Persian string using the pipeline's normalizer.

        Convenience method that lets callers (e.g. ``RAGOrchestrator``) apply
        the same normalization to query strings as is applied to document text,
        without needing a separate reference to the normalizer.

        Args:
            text: Raw Persian text (e.g. a user query).

        Returns:
            Hazm-normalised text with unified Arabic/Persian characters.
        """
        return self._normalizer.normalize(text)

    def run(self, raw_markdown: str) -> HierarchyTree:
        """Execute the full ingestion pipeline on a raw Markdown string.

        Runs Parse → Extract → Normalize in sequence and returns the
        completed, normalised ``HierarchyTree``.  Normalisation is applied
        in-place on the tree produced by the extractor.

        Args:
            raw_markdown: Full UTF-8 contents of a Markdown file, including
                          any YAML front-matter block.

        Returns:
            A fully normalised ``HierarchyTree`` whose every ``LegalNode``
            has accurate ``direct_token_count``, ``breadcrumb_token_count``,
            and ``breadcrumb_path`` fields — ready to be handed to a
            ``BaseChunker`` implementation.
        """
        self._logger.debug("IngestionPipeline.run() — starting.")

        document = self._parser.parse(raw_markdown)
        self._logger.debug("Parse complete. doc_id=%s", document.doc_id)

        tree = self._extractor.extract(document)
        self._logger.debug(
            "Extraction complete. doc_id=%s root_children=%d",
            tree.doc_id,
            len(tree.root.children),
        )

        self._normalizer.normalize_tree(tree)
        self._logger.debug("Normalisation complete. doc_id=%s", tree.doc_id)

        return tree
