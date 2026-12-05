from __future__ import annotations

import re
from typing import Any, Callable, Optional

# Import directly from hazm.normalizer (not from hazm.__init__) so that the
# pycrfsuite-dependent classes (Lemmatizer, POSTagger) are never loaded.
# This makes hazm work on Python 3.12 where pycrfsuite has no wheel.
try:
    from hazm.normalizer import Normalizer as HazmNormalizer
    _HAZM_AVAILABLE = True
except ImportError:
    HazmNormalizer = None  # type: ignore[assignment,misc]
    _HAZM_AVAILABLE = False

from core.interfaces.base_normalizer import BaseNormalizer
from core.models.hierarchy import HierarchyTree, LegalNode
from modules.ingestion.hierarchy_extractor import default_estimate_tokens
from utils.config_loader import load_config
from utils.logger import get_logger_from_config

# ---------------------------------------------------------------------------
# Breadcrumb separator — imported from the single authoritative source.
# ---------------------------------------------------------------------------
from core.constants import BREADCRUMB_SEP as _BREADCRUMB_SEP

# ---------------------------------------------------------------------------
# Hazm-free fallback normalisation
#
# Applied when hazm.normalize() raises an exception (e.g. version API break).
# Covers the substitutions that most affect retrieval quality for Persian text:
#   - Arabic letter variants → Persian equivalents (surface-form mismatches
#     are the leading cause of recall failures in Persian IR)
#   - Harakat (diacritics) removal (cause token mismatches in BM25/exact match)
#
# Unicode references:
#   U+064A ي (Arabic Ya)    → U+06CC ی (Persian Ya)
#   U+0643 ك (Arabic Kaf)  → U+06A9 ک (Persian Kaf)
#   U+0629 ة (Ta Marbuta)  → U+0647 ه (He)
#   U+0625 إ (Alef Below)  → U+0627 ا (Alef)
#   U+0623 أ (Alef Above)  → U+0627 ا (Alef)
#   U+0671 ٱ (Alef Wasla)  → U+0627 ا (Alef)
# ---------------------------------------------------------------------------
_ARABIC_TO_PERSIAN: list[tuple[str, str]] = [
    ("ي", "ی"),
    ("ك", "ک"),
    ("ة", "ه"),
    ("إ", "ا"),
    ("أ", "ا"),
    ("ٱ", "ا"),
]

# Harakat: U+0610–U+061A (extended Arabic), U+064B–U+065F (fathah … sukun),
# U+0670 (Arabic Letter Superscript Alef)
_DIACRITICS_RE = re.compile(r"[ؐ-ًؚ-ٰٟ]")


def _fallback_normalize(text: str) -> str:
    """Minimal hazm-free normalisation: Arabic→Persian chars + diacritic removal."""
    for arabic_char, persian_char in _ARABIC_TO_PERSIAN:
        text = text.replace(arabic_char, persian_char)
    return _DIACRITICS_RE.sub("", text)


# ---------------------------------------------------------------------------
# Markdown syntax patterns
#
# Applied to node.title and node.content AFTER the hierarchy tree is built,
# so heading markers (#) are never encountered here and are intentionally
# absent from the cleaner list.
#
# Design notes:
#   - Table rows (|…|): none of these patterns match lines that start with |,
#     so Markdown table structure is fully preserved.
#   - Heading markers (#): absent by design — they do not appear in
#     node.content (the extractor strips them into node.title), and their
#     presence in node.title is already cleaned by the extractor's regex.
#   - Order matters: longer/more-specific patterns come before shorter ones
#     to avoid partial matches (e.g., *** before ** before *).
# ---------------------------------------------------------------------------
_MARKDOWN_CLEANERS: list[tuple[re.Pattern[str], str]] = [
    # Fenced code blocks  ```…```  (may span multiple lines)
    (re.compile(r"```.*?```", re.DOTALL), ""),
    # Inline code  `…`
    (re.compile(r"`([^`]+)`"), r"\1"),
    # Bold + italic  ***…***  or  ___…___
    (re.compile(r"\*{3}(.+?)\*{3}", re.DOTALL), r"\1"),
    (re.compile(r"_{3}(.+?)_{3}", re.DOTALL), r"\1"),
    # Bold  **…**  or  __…__
    (re.compile(r"\*{2}(.+?)\*{2}", re.DOTALL), r"\1"),
    (re.compile(r"_{2}(.+?)_{2}", re.DOTALL), r"\1"),
    # Italic  *…*  or  _…_
    (re.compile(r"\*(.+?)\*"), r"\1"),
    (re.compile(r"_(.+?)_"), r"\1"),
    # Strikethrough  ~~…~~
    (re.compile(r"~~(.+?)~~"), r"\1"),
    # Markdown links  [text](url)  →  text
    (re.compile(r"\[([^\]]+)\]\([^\)]+\)"), r"\1"),
    # Markdown images  ![alt](url)  →  alt
    (re.compile(r"!\[([^\]]*)\]\([^\)]+\)"), r"\1"),
    # Blockquote markers  >  at line start
    (re.compile(r"^\s*>\s?", re.MULTILINE), ""),
    # Horizontal rules  --- / *** / ___  on their own line
    # Note: table separator rows (|---|---|) are NOT matched because they
    # contain | characters and the pattern requires the line to be ONLY
    # dashes/stars/underscores.
    (re.compile(r"^\s*[-*_]{3,}\s*$", re.MULTILINE), ""),
    # Collapse three or more consecutive blank lines into one
    (re.compile(r"\n{3,}"), "\n\n"),
]


class PersianNormalizer(BaseNormalizer):
    """Preprocessing middleware for Persian legal documents.

    Sits between ``MarkdownHierarchyExtractor`` and ``HierarchicalChunker``
    in the pipeline, transforming a raw ``HierarchyTree`` (whose node fields
    may still contain Markdown syntax) into a clean, normalised tree ready
    for chunking and embedding.

    Pipeline (applied per node, pre-order DFS):

    1. **Markdown cleanup** — ``clean_markdown_syntax()`` strips inline/block
       Markdown tokens from ``node.title`` and ``node.content`` while leaving
       Persian text, numerals, and table structure (``|…|``) untouched.

    2. **Persian normalisation** — Hazm ``Normalizer`` unifies Arabic/Persian
       character variants (ك→ک, ي→ی), removes diacritical marks, corrects
       ZWNJ/half-space placement, and applies Persian-style punctuation fixes,
       on both ``node.title`` and ``node.content``.

    3. **Breadcrumb rebuild** — because ``node.title`` may change in step 2,
       ``breadcrumb_path`` and ``breadcrumb_token_count`` are recomputed in
       the *same* DFS pass.  No second sweep is required.

    4. **Token count refresh** — ``direct_token_count`` and
       ``has_direct_content`` are updated from the cleaned content so the
       chunker's overflow/underflow thresholds stay accurate.

    All modifications are **in-place** on the ``HierarchyTree`` to avoid
    deep-copy overhead in memory-constrained Kaggle environments.

    Hazm configuration (optimised for formal legal register):

    +------------------------------+-------+------------------------------+
    | Flag                         | Value | Reason                       |
    +------------------------------+-------+------------------------------+
    | ``correct_spacing``          | True  | ZWNJ and punctuation spacing |
    | ``remove_diacritics``        | *     | configurable, default True   |
    | ``remove_specials_chars``    | False | preserve legal symbols (§, …)|
    | ``decrease_repeated_chars``  | True  | normalise elongated chars    |
    | ``persian_style``            | True  | guillemets, Persian quotes   |
    | ``persian_numbers``          | False | leave numeral form as-is     |
    | ``unicodes_replacement``     | *     | configurable, default True   |
    | ``seperate_mi``              | False | keep «می‌باشد» intact        |
    +------------------------------+-------+------------------------------+

    Attributes:
        _hazm:     Hazm ``Normalizer`` instance.
        _token_fn: Token-estimation callable for post-normalisation counts.
    """

    def __init__(
        self,
        remove_diacritics: bool = True,
        normalize_arabic_chars: bool = True,
        normalize_numbers: bool = False,
        token_estimator: Optional[Callable[[str], int]] = None,
    ) -> None:
        """Initialise the normalizer.

        Args:
            remove_diacritics: Strip diacritical marks (harakat/tashkil)
                from all text when ``True``.  Recommended for IR/RAG because
                diacritics cause surface-form mismatches at retrieval time.
            normalize_arabic_chars: Enable Hazm ``unicodes_replacement``
                to unify ی/ک and Arabic Unicode variants.  Should be
                ``True`` for any Persian legal corpus.
            normalize_numbers: When ``False`` (default), Hazm
                ``persian_numbers`` is disabled so English/ASCII numerals in
                article numbers (e.g. "ماده 12") are left unchanged.  Set
                to ``True`` only if the downstream model prefers Persian
                digits exclusively.
            token_estimator: Optional ``(text: str) -> int`` callable used
                to recompute ``direct_token_count`` and
                ``breadcrumb_token_count`` after normalisation.  When
                ``None``, falls back to the same character-based heuristic
                as ``MarkdownHierarchyExtractor`` (``max(1, len(text) // 4)``).

        Raises:
            RuntimeError: If the Hazm library is not installed or its
                ``Normalizer`` cannot be constructed.
        """
        self._config: dict[str, Any] = load_config()
        self._logger = get_logger_from_config(self._config, __name__)
        self._token_fn: Callable[[str], int] = (
            token_estimator if token_estimator is not None else default_estimate_tokens
        )

        if _HAZM_AVAILABLE:
            try:
                self._hazm = HazmNormalizer(
                    correct_spacing=True,
                    remove_diacritics=remove_diacritics,
                    remove_specials_chars=False,
                    decrease_repeated_chars=True,
                    persian_style=True,
                    persian_numbers=normalize_numbers,
                    unicodes_replacement=normalize_arabic_chars,
                    seperate_mi=False,
                )
                self._logger.debug(
                    "PersianNormalizer ready (hazm active). remove_diacritics=%s "
                    "normalize_arabic_chars=%s normalize_numbers=%s",
                    remove_diacritics,
                    normalize_arabic_chars,
                    normalize_numbers,
                )
            except Exception as exc:
                self._logger.warning(
                    "hazm Normalizer failed to initialise; using built-in fallback. "
                    "error=%s",
                    exc,
                )
                self._hazm = None
        else:
            self._hazm = None
            self._logger.warning(
                "hazm not installed (run: pip install hazm==0.12.1); "
                "using built-in Arabic→Persian fallback normalizer."
            )

        # Suppresses repeated fallback warnings in normalize() after the first.
        self._fallback_warned: bool = False
        # Same one-time guard for the hazm-raised-an-exception path (a version
        # API break would otherwise log a warning for EVERY node in the corpus).
        self._hazm_warned: bool = False

    # ------------------------------------------------------------------
    # Tree-level entry point
    # ------------------------------------------------------------------

    def normalize_tree(self, tree: HierarchyTree) -> None:
        """Normalise every node in the hierarchy tree in-place.

        Performs a single pre-order DFS traversal: the current node is
        fully processed (Markdown cleanup → Hazm → breadcrumb rebuild →
        token count refresh) before recursing into its children.

        The root node has no parent, so its breadcrumb is initialised to
        its own (normalised) title.

        Args:
            tree: ``HierarchyTree`` produced by
                ``MarkdownHierarchyExtractor``.  Modified in-place.
        """
        self._logger.debug("Normalising tree. doc_id=%s", tree.doc_id)
        self._normalise_node(tree.root, parent_breadcrumb="")
        self._logger.debug("Tree normalisation complete. doc_id=%s", tree.doc_id)

    # ------------------------------------------------------------------
    # BaseNormalizer contract
    # ------------------------------------------------------------------

    def normalize(self, text: str) -> str:
        """Normalise a single Persian string via Hazm.

        Args:
            text: Raw input text.  Empty strings are returned immediately
                without calling Hazm.

        Returns:
            Hazm-normalised text, or the original string if Hazm raises an
            unexpected exception (logged as a warning).
        """
        if not text:
            return text
        if self._hazm is not None:
            try:
                return self._hazm.normalize(text)
            except Exception as exc:
                if not self._hazm_warned:
                    self._logger.warning(
                        "Hazm normalisation failed; applying the minimal "
                        "Arabic->Persian fallback for ALL text this session. "
                        "This usually means a hazm version API break — pin "
                        "hazm==0.12.1 on Python 3.12. error=%s",
                        exc,
                    )
                    self._hazm_warned = True
                return _fallback_normalize(text)
        # hazm is None (not installed or failed to init) — warn once to avoid console spam
        if not self._fallback_warned:
            self._logger.warning(
                "PersianNormalizer: Hazm not available — "
                "switching to built-in Arabic→Persian fallback (_fallback_normalize). "
                "Install hazm==0.12.1 for full Persian normalisation."
            )
            self._fallback_warned = True
        return _fallback_normalize(text)

    def normalize_batch(self, texts: list[str]) -> list[str]:
        """Normalise a list of Persian strings.

        Args:
            texts: Sequence of raw input strings.

        Returns:
            List of normalised strings in the same order.
        """
        return [self.normalize(t) for t in texts]

    # ------------------------------------------------------------------
    # Markdown syntax cleanup (migrated from PersianMarkdownParser)
    # ------------------------------------------------------------------

    @staticmethod
    def clean_markdown_syntax(text: str) -> str:
        """Strip Markdown inline/block syntax tokens from a content string.

        This method is the canonical home for Markdown cleanup in the
        pipeline.  It was migrated from ``PersianMarkdownParser`` where it
        existed as dead code because it must only be called *after* the
        hierarchy tree is built (calling it on the full raw document would
        destroy the ``#`` heading markers used by the extractor).

        Tokens removed: fenced code blocks, inline code, bold-italic, bold,
        italic, strikethrough, links, images, blockquote markers, horizontal
        rules.  Multiple consecutive blank lines are collapsed to one.

        Table structure is fully preserved: ``|…|`` lines are not matched
        by any of the cleaner patterns.  Heading markers (``#``) are
        intentionally absent from the pattern list — they should not appear
        in ``node.content`` and we do not want to strip hash characters that
        appear as legal reference markers in body text.

        Args:
            text: ``LegalNode.content`` or ``LegalNode.title`` string,
                which may contain inline Markdown tokens.

        Returns:
            Plain text with all recognised Markdown tokens removed and
            leading/trailing whitespace stripped.
        """
        result = text
        for pattern, replacement in _MARKDOWN_CLEANERS:
            result = pattern.sub(replacement, result)
        return result.strip()

    # ------------------------------------------------------------------
    # Private DFS worker
    # ------------------------------------------------------------------

    def _normalise_node(self, node: LegalNode, parent_breadcrumb: str) -> None:
        """Apply the full normalisation pipeline to one node, then recurse.

        Processing order:

        1. Strip Markdown syntax from ``node.title``.
        2. Apply Hazm normalisation to the cleaned title.
        3. Rebuild ``breadcrumb_path`` = parent_breadcrumb + " > " + title
           (or just title for the root node where parent_breadcrumb is "").
        4. Recompute ``breadcrumb_token_count``.
        5. Strip Markdown syntax from ``node.content``.
        6. Apply Hazm normalisation to the cleaned content.
        7. Recompute ``direct_token_count``.
        8. Recompute ``has_direct_content``.
        9. Recurse into each child, passing the updated breadcrumb.

        Steps 3–4 are inlined here rather than in a separate sweep because
        the breadcrumb depends on the normalised title, and walking the tree
        a second time would double the traversal cost for no benefit.

        Args:
            node:              The ``LegalNode`` being processed.
            parent_breadcrumb: The fully-normalised breadcrumb of the parent
                               node.  Pass ``""`` for the root.
        """
        # Steps 1–2: clean and normalise title
        node.title = self.normalize(self.clean_markdown_syntax(node.title))

        # Steps 3–4: rebuild breadcrumb from the updated title
        node.breadcrumb_path = (
            f"{parent_breadcrumb}{_BREADCRUMB_SEP}{node.title}"
            if parent_breadcrumb
            else node.title
        )
        node.breadcrumb_token_count = self._token_fn(node.breadcrumb_path)

        # Steps 5–6: clean and normalise content
        node.content = self.normalize(self.clean_markdown_syntax(node.content))

        # Steps 7–8: refresh token count and content-presence flag
        node.direct_token_count = self._token_fn(node.content)
        node.has_direct_content = bool(node.content.strip())

        # Step 9: DFS into children with the current breadcrumb as parent
        for child in node.children:
            self._normalise_node(child, parent_breadcrumb=node.breadcrumb_path)
