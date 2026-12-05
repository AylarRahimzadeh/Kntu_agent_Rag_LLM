"""NodeResolver — map gold ``{doc, node}`` references onto tree ``node_id``s.

The gold dataset (``evaluation/dataset/gold_qa.jsonl``) records relevance at the
**node** level: a document filename plus a heading path such as
``"ماده ۱۷ > تبصره ۱"``.  The retrieval harness, however, scores chunks whose
provenance is captured by ``covered_node_ids`` (a list of ``node_id``s).  This
module is the bridge between the two: it resolves a gold node-path to the exact
``node_id`` of the originating :class:`LegalNode`, so the matching predicate
becomes the trivial ``gold_node_id in chunk.metadata["covered_node_ids"]``.

Why string matching alone is not enough
---------------------------------------
A gold node-path and a tree ``breadcrumb_path`` disagree along three axes, only
the last of which normalisation fixes:

* **Axis A — H1 root.**  The tree breadcrumb starts with the document title
  (``"شیوه‌نامه… > بخش… > ماده ۱۷"``); the gold path never includes it (the
  ``doc`` field plays that isolating role).  → We drop the root segment.
* **Axis B — skipped sections.**  The gold path may omit an intermediate
  section (``بخش``), so it is an *ordered subsequence* of the breadcrumb, not a
  contiguous suffix.  → Ancestors are matched as a subsequence, not by equality.
* **Axis C — punctuation / spacing / digits.**  Trailing dots (``"ماده ۲."``),
  hyphen spacing (``"۱ - ۲۵"`` vs ``"۱-۲۵"``), ZWNJ/half-space, and Arabic vs
  Persian forms.  → :func:`_canonical` plus the shared Persian normalizer.

Matching strategy (strict + observable)
---------------------------------------
For a gold path ``a > b > c``:

1. ``c`` (the last segment) is the **target title**; ``[a, b]`` are ancestor
   disambiguators.
2. Candidates = all nodes whose canonical title equals the canonical target.
3. If exactly one candidate → ``resolved`` (a unique title wins regardless of
   ancestors).
4. If several candidates → keep those whose ancestor chain contains
   ``[a, b]`` as an ordered subsequence.  One survivor → ``resolved``; none →
   ``unresolved``; more than one → ``ambiguous``.

Every gold pair therefore ends in exactly one of ``resolved`` / ``ambiguous`` /
``unresolved``.  The non-resolved ones are reported for manual review rather
than silently guessed — this is what keeps the gold→node mapping academically
defensible.

Definition-heading fallback
---------------------------
Some headings are written as ``"label: explanatory body"`` (e.g.
``"الف) دانشجوی شاهد: به دانشجویانی گفته می‌شود که …"``).  The extractor stores
the *whole* line as the node title, but gold cites only the **label**
(``"الف) دانشجوی شاهد"``).  So the exact-title match in step 2 finds nothing.
When — and only when — step 2 yields **zero** candidates, the resolver retries
against a secondary index of each node's *label* (the canonical text before the
first colon).  The match is keyed on the colon boundary, never on an arbitrary
prefix, so ``"ماده ۱"`` can never bleed into ``"ماده ۱۷"``.  A resolution
records how it matched in :attr:`Resolution.via` (``"title"`` / ``"label"`` /
``"none"``) so a reviewer can spot the (rarer) label-matched ones.

Exporting a resolved gold dataset
---------------------------------
:meth:`NodeResolver.export_resolved` writes the gold dataset back out as JSONL
with every ``relevant`` pair enriched with its resolved ``node_id`` (plus
``resolve_status`` / ``resolve_via``), and optionally a short human-readable
problems file.  This is the artifact the retrieval harness loads, so resolution
runs once and the mapping becomes a reviewable, committable file.

Normalisation note
------------------
The tree handed in is assumed to be already Persian-normalised (the
``IngestionPipeline`` does this in-place).  To bring raw gold strings onto the
same plane, the resolver applies the *same* normalizer to both sides before
canonicalising.  On Kaggle, pass ``pipeline.normalize_text`` so gold and tree
share one normalisation; if no normalizer is given, a default
:class:`PersianNormalizer` (hazm with built-in fallback) is constructed.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterable, Optional, Union

from core.constants import BREADCRUMB_SEP
from core.models.hierarchy import HierarchyTree, LegalNode

# Resolution status values.
RESOLVED = "resolved"
AMBIGUOUS = "ambiguous"
UNRESOLVED = "unresolved"

# ---------------------------------------------------------------------------
# Canonicalisation — applied on top of Persian normalisation, purely to make
# two strings that *refer to the same heading* compare equal.  This is a
# match-key transform, never stored or shown to the user.
# ---------------------------------------------------------------------------

# Persian (۰-۹) and Arabic-Indic (٠-٩) digits → ASCII, so digit form never
# blocks a match (normalizer is configured to leave digits untouched).
_DIGIT_MAP = str.maketrans(
    "۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩",
    "01234567890123456789",
)

# Dash variants (hyphen-minus, non-breaking hyphen, figure/en/em dash, minus).
_DASHES = "-‐‑‒–—−"
_DASH_RE = re.compile(r"\s*[" + re.escape(_DASHES) + r"]\s*")

# Sentence/clause punctuation that may differ between gold and headings
# (e.g. trailing "." on "ماده ۲.").  ARABIC FULL STOP (U+06D4) included.
_PUNCT_RE = re.compile(r"[.۔:؛;،,]+")

_WS_RE = re.compile(r"\s+")

# Colon variants that introduce an explanatory body in a "label: body" heading
# (ASCII colon + fullwidth colon).  Used to split a definition heading into its
# label, *before* _canonical strips colons away — see _label_key / the fallback.
_COLON_RE = re.compile(r"[:：]")


def _canonical(text: str) -> str:
    """Reduce a (already normalised) string to a comparison key.

    Unifies digit forms, dash spacing/variants, collapses ZWNJ/half-space and
    direction marks to plain spaces, drops clause punctuation, and squeezes
    whitespace.  Two strings naming the same heading map to the same key.
    """
    text = text.translate(_DIGIT_MAP)
    text = text.replace("‌", " ").replace("‍", "")   # ZWNJ→space, ZWJ→drop
    text = text.replace("‎", "").replace("‏", "")     # LRM / RLM marks
    text = _DASH_RE.sub("-", text)        # unify dashes + strip surrounding space
    text = _PUNCT_RE.sub(" ", text)       # clause punctuation → space
    text = _WS_RE.sub(" ", text).strip()  # collapse whitespace
    return text


# ---------------------------------------------------------------------------
# Data structures
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class _NodeEntry:
    """An indexed tree node: its id, canonical title, and canonical ancestors."""
    node_id: str
    title_key: str
    ancestor_keys: tuple[str, ...]   # canonical ancestors, root (H1) excluded
    breadcrumb_path: str             # original, kept for human-readable reports


@dataclass
class Resolution:
    """The outcome of resolving a single gold ``{doc, node}`` pair."""
    doc: str
    gold_node: str
    status: str                                   # RESOLVED / AMBIGUOUS / UNRESOLVED
    node_id: Optional[str]                         # set iff status == RESOLVED
    candidates: list[str] = field(default_factory=list)  # node_ids considered
    via: str = "none"                              # how it matched: title/label/none

    @property
    def ok(self) -> bool:
        return self.status == RESOLVED


@dataclass
class ResolveReport:
    """Aggregate outcome over many gold pairs, for harness + manual review."""
    total_pairs: int
    resolved: int
    ambiguous: int
    unresolved: int
    resolutions: list[Resolution]

    @property
    def problems(self) -> list[Resolution]:
        """Pairs that did not cleanly resolve — to be inspected by a human."""
        return [r for r in self.resolutions if r.status != RESOLVED]

    def summary(self) -> str:
        return (
            f"{self.resolved}/{self.total_pairs} resolved  "
            f"({self.ambiguous} ambiguous, {self.unresolved} unresolved)"
        )


# ---------------------------------------------------------------------------
# Resolver
# ---------------------------------------------------------------------------

class NodeResolver:
    """Resolve gold node-paths to tree ``node_id``s across one or more docs.

    Build it by feeding each document's (filename, tree); then resolve gold
    pairs.  Indexing is per-document (keyed by the gold ``doc`` filename), so
    cross-document gold questions resolve each pair against its own document.
    """

    def __init__(self, normalizer: Optional[Callable[[str], str]] = None) -> None:
        """Args:
            normalizer: ``(str) -> str`` applied to both gold and tree strings
                before canonicalisation, to match the normalisation the tree
                already underwent.  Defaults to ``PersianNormalizer().normalize``
                (hazm with built-in fallback).  Pass ``pipeline.normalize_text``
                on Kaggle to guarantee gold and tree share one normaliser.
        """
        if normalizer is None:
            from modules.preprocessing.persian_normalizer import PersianNormalizer
            normalizer = PersianNormalizer().normalize
        self._normalize = normalizer
        # doc filename → title_key → [entries with that title]
        self._by_title: dict[str, dict[str, list[_NodeEntry]]] = {}
        # doc filename → label_key → [entries] (only "label: body" headings)
        self._by_label: dict[str, dict[str, list[_NodeEntry]]] = {}
        # doc filename → all entries (kept for diagnostics / counts)
        self._entries: dict[str, list[_NodeEntry]] = {}

    # -- indexing -------------------------------------------------------

    def add_tree(self, doc: str, tree: HierarchyTree) -> int:
        """Index every node of ``tree`` under the gold filename ``doc``.

        Args:
            doc:  Gold ``doc`` value, i.e. the source filename (``"x.md"``).
            tree: A (normalised) ``HierarchyTree`` from ``IngestionPipeline``.

        Returns:
            The number of nodes indexed.
        """
        entries: list[_NodeEntry] = []
        by_title: dict[str, list[_NodeEntry]] = {}
        by_label: dict[str, list[_NodeEntry]] = {}
        for node in self._iter_nodes(tree.root):
            segments = node.breadcrumb_path.split(BREADCRUMB_SEP)
            # Drop the root (H1, axis A) and the node's own title → ancestors.
            ancestors = segments[1:-1] if len(segments) >= 2 else []
            entry = _NodeEntry(
                node_id=node.node_id,
                title_key=self._key(node.title),
                ancestor_keys=tuple(self._key(a) for a in ancestors),
                breadcrumb_path=node.breadcrumb_path,
            )
            entries.append(entry)
            by_title.setdefault(entry.title_key, []).append(entry)
            # Definition-style heading "label: body" → also index by its label,
            # so gold that cites only the label still resolves (fallback).  Skip
            # when the label adds nothing (no colon, or label == full title).
            label_key = self._label_key(node.title)
            if label_key and label_key != entry.title_key:
                by_label.setdefault(label_key, []).append(entry)
        self._entries[doc] = entries
        self._by_title[doc] = by_title
        self._by_label[doc] = by_label
        return len(entries)

    # -- resolution -----------------------------------------------------

    def resolve(self, doc: str, node_path: str) -> Resolution:
        """Resolve one gold ``{doc, node}`` pair to a ``node_id``."""
        index = self._by_title.get(doc)
        if index is None:
            return Resolution(doc, node_path, UNRESOLVED, None, [], via="none")

        segments = [self._key(s) for s in node_path.split(BREADCRUMB_SEP) if s.strip()]
        if not segments:
            return Resolution(doc, node_path, UNRESOLVED, None, [], via="none")

        target, prefix = segments[-1], segments[:-1]

        # Primary: exact (canonical) title match.
        candidates = index.get(target, [])
        if candidates:
            status, node_id, ids = self._disambiguate(candidates, prefix)
            return Resolution(doc, node_path, status, node_id, ids, via="title")

        # Fallback: definition-style heading "label: body" where gold cites only
        # the label.  Match the gold target against tree nodes' pre-colon labels.
        label_candidates = self._by_label.get(doc, {}).get(target, [])
        if label_candidates:
            status, node_id, ids = self._disambiguate(label_candidates, prefix)
            return Resolution(doc, node_path, status, node_id, ids, via="label")

        return Resolution(doc, node_path, UNRESOLVED, None, [], via="none")

    @staticmethod
    def _disambiguate(
        candidates: list["_NodeEntry"], prefix: list[str]
    ) -> tuple[str, Optional[str], list[str]]:
        """Pick a single node from title/label-matched candidates.

        A unique candidate wins regardless of ancestors.  When several share the
        matched key, keep those whose ancestor chain contains ``prefix`` as an
        ordered subsequence: one survivor → resolved, none → unresolved, more
        than one → ambiguous.  Returns ``(status, node_id, candidate_ids)``.
        """
        if len(candidates) == 1:
            node_id = candidates[0].node_id
            return RESOLVED, node_id, [node_id]
        survivors = [c for c in candidates
                     if NodeResolver._is_subsequence(prefix, c.ancestor_keys)]
        all_ids = [c.node_id for c in candidates]
        if len(survivors) == 1:
            return RESOLVED, survivors[0].node_id, all_ids
        if not survivors:
            return UNRESOLVED, None, all_ids
        return AMBIGUOUS, None, [c.node_id for c in survivors]

    def resolve_relevant(self, relevant: Iterable[dict]) -> list[Resolution]:
        """Resolve every ``{doc, node}`` pair in a gold record's ``relevant``."""
        return [self.resolve(r["doc"], r["node"]) for r in relevant]

    def resolve_dataset(self, records: Iterable[dict]) -> ResolveReport:
        """Resolve all pairs across a gold dataset; ``negative`` records skip.

        Args:
            records: Iterable of gold records (each a dict with a ``relevant``
                list of ``{doc, node}`` pairs).  Records whose ``relevant`` is
                empty (``negative`` questions) contribute nothing.

        Returns:
            A :class:`ResolveReport` with counts and every :class:`Resolution`.
        """
        resolutions: list[Resolution] = []
        for record in records:
            for pair in record.get("relevant", []):
                resolutions.append(self.resolve(pair["doc"], pair["node"]))
        return self._report_from(resolutions)

    # -- export ---------------------------------------------------------

    def export_resolved(
        self,
        records: Iterable[dict],
        out_path: Union[str, Path],
        *,
        problems_path: Optional[Union[str, Path]] = None,
    ) -> ResolveReport:
        """Write the gold dataset enriched with resolved ``node_id``s as JSONL.

        Each ``relevant`` pair gains ``node_id`` (``None`` when not resolved),
        ``resolve_status`` and ``resolve_via``; all other gold fields pass
        through untouched, and ``negative`` records (empty ``relevant``) are
        written verbatim.  The input dicts are not mutated.

        Args:
            records: Gold records (each with a ``relevant`` list of
                ``{doc, node}`` pairs).
            out_path: Destination ``.jsonl`` file (parents created as needed).
            problems_path: Optional path for a short human-readable report of the
                pairs that did not cleanly resolve (for one-time manual review).

        Returns:
            A :class:`ResolveReport` over every resolved pair.
        """
        resolutions: list[Resolution] = []
        enriched: list[dict] = []
        for record in records:
            out = dict(record)
            if "relevant" in record:
                new_relevant: list[dict] = []
                for pair in record["relevant"]:
                    res = self.resolve(pair["doc"], pair["node"])
                    resolutions.append(res)
                    enriched_pair = dict(pair)
                    enriched_pair["node_id"] = res.node_id
                    enriched_pair["resolve_status"] = res.status
                    enriched_pair["resolve_via"] = res.via
                    new_relevant.append(enriched_pair)
                out["relevant"] = new_relevant
            enriched.append(out)

        out_path = Path(out_path)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        with out_path.open("w", encoding="utf-8") as fh:
            for rec in enriched:
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")

        report = self._report_from(resolutions)
        if problems_path is not None:
            self._write_problems(report, problems_path)
        return report

    # -- helpers --------------------------------------------------------

    @staticmethod
    def _report_from(resolutions: list[Resolution]) -> ResolveReport:
        """Tally a list of :class:`Resolution`s into a :class:`ResolveReport`."""
        return ResolveReport(
            total_pairs=len(resolutions),
            resolved=sum(r.status == RESOLVED for r in resolutions),
            ambiguous=sum(r.status == AMBIGUOUS for r in resolutions),
            unresolved=sum(r.status == UNRESOLVED for r in resolutions),
            resolutions=resolutions,
        )

    @staticmethod
    def _write_problems(report: ResolveReport, path: Union[str, Path]) -> None:
        """Write a short, human-readable list of the non-resolved pairs."""
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        lines = [report.summary(), ""]
        for r in report.problems:
            lines.append(f"[{r.status}] {r.doc}  ::  {r.gold_node}")
            if r.candidates:
                lines.append(f"    candidates: {', '.join(r.candidates)}")
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    def _label_key(self, text: str) -> str:
        """Match key for a definition heading's *label* (text before the first
        colon).  Returns ``""`` when the title has no colon — i.e. there is no
        label distinct from the title.  Splitting happens on the (normalised)
        colon *before* :func:`_canonical` strips colons away.
        """
        parts = _COLON_RE.split(self._normalize(text), maxsplit=1)
        if len(parts) < 2:
            return ""
        return _canonical(parts[0])

    def _key(self, text: str) -> str:
        """Normalise then canonicalise a string into a match key."""
        return _canonical(self._normalize(text))

    @staticmethod
    def _iter_nodes(node: LegalNode) -> Iterable[LegalNode]:
        """Pre-order traversal yielding every node in the subtree."""
        yield node
        for child in node.children:
            yield from NodeResolver._iter_nodes(child)

    @staticmethod
    def _is_subsequence(needle: list[str], haystack: tuple[str, ...]) -> bool:
        """True if ``needle`` appears in ``haystack`` as an ordered subsequence."""
        it = iter(haystack)
        return all(token in it for token in needle)
