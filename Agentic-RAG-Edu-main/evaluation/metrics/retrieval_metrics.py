"""Retrieval metrics for the Persian Agentic RAG evaluation harness.

This module is **pure**: it has no dependency on the retriever, the vector
store, or even numpy.  It consumes plain data — for each query, the ranked list
of retrieved chunks (represented only by their ``covered_node_ids``), the set of
gold ``node_id``s, and one scalar derived from the indexed collection — and
returns the metric numbers.  Keeping it dependency-free means the whole metric
suite is testable offline, with no GPU and no database.

The node ↔ chunk matching predicate is the one established upstream: a retrieved
chunk *covers* a gold node when that node-id is in the chunk's
``covered_node_ids`` manifest.

Metric matrix (agreed design)
-----------------------------
Relevance is defined at the **node** level in the gold set, but retrieval ranks
**chunks**, so each metric is computed at the level where it is most faithful:

============  ======  =====================================  =========
metric        level   denominator                            role
============  ======  =====================================  =========
Recall@k      node    ``|gold|``  (fixed, strategy-invariant) headline
Precision@k   chunk   ``k``                                   headline
Recall@k      chunk   ``|R|``  (relevant chunks in the DB)    log
Precision@k   node    ``|nodes covered in top-k|``            log
MRR           chunk   rank of first relevant chunk            headline
Hit@k         chunk   any relevant chunk in top-k             headline
nDCG@k        chunk   ``IDCG@k`` over ``min(k, |R|)``         headline
============  ======  =====================================  =========

* **Recall@node** is the scientific headline: its denominator is the number of
  gold nodes, which never changes when the chunking strategy changes, so it is
  fairly comparable across strategies (fixed-size vs. adaptive).
* **Precision@chunk** treats a chunk that also carries neighbouring nodes as
  *relevant* (binary), i.e. neighbouring context is useful grounding for the
  LLM, not noise — it does not penalise context anchoring.
* **Recall@chunk** needs ``|R|`` = the number of chunks in the *whole indexed
  collection* that cover at least one gold node.  Because that count is derived
  from the chunks of whichever strategy is loaded, it tracks the strategy
  automatically.  Computing it (a one-pass reverse index over the collection)
  is the **runner's** job; this module only receives the scalar.  Note that
  ``Recall@chunk`` is confounded across strategies (a strategy that fragments a
  node into many chunks inflates ``|R|``), which is exactly why ``Recall@node``
  is the headline and this one is kept only as a diagnostic log.

Aggregation is **macro** (every query weighed equally).  ``negative`` queries
(empty gold) are excluded from retrieval scoring — they exist to test the
generator saying "I don't know", not retrieval recall.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Iterable, Sequence

#: The cut-off depths every metric is reported at.
DEFAULT_KS: tuple[int, ...] = (1, 3, 5, 10)


# ---------------------------------------------------------------------------
# Per-query input contract
# ---------------------------------------------------------------------------

@dataclass
class QuerySample:
    """Everything needed to score one query's retrieval — pure data.

    Attributes:
        retrieved: The ranked retrieved chunks, best first.  Each element is
            that chunk's ``covered_node_ids`` (an iterable of node-id strings).
            Only the manifest is needed — the chunk text is irrelevant to
            ranking metrics.
        gold: The gold ``node_id``s for this query.  Empty for ``negative``
            questions, which the aggregators skip.
        total_relevant_chunks: ``|R|`` — how many chunks in the *full indexed
            collection* cover at least one gold node.  Supplied by the runner
            (reverse index).  Used only by ``Recall@chunk`` and ``nDCG``'s
            ideal DCG; ignored by the other metrics.
        category: Optional gold category (``factual`` / ``numeric`` /
            ``multi_hop`` / ``conditional`` …) for the per-category breakdown.
        query_id: Optional id, kept only for traceable logging.
    """

    retrieved: list[set[str]]
    gold: set[str]
    total_relevant_chunks: int = 0
    category: str = ""
    query_id: str = ""

    def __post_init__(self) -> None:
        # Normalise to sets once so every metric does fast membership tests and
        # is insensitive to the concrete container the caller passed in.
        self.retrieved = [set(chunk) for chunk in self.retrieved]
        self.gold = set(self.gold)


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------

def _covered_nodes(chunks: Sequence[set[str]]) -> set[str]:
    """Union of node-ids across the given chunks."""
    covered: set[str] = set()
    for chunk in chunks:
        covered |= chunk
    return covered


def _relevant_flags(chunks: Sequence[set[str]], gold: set[str]) -> list[bool]:
    """Per-chunk relevance: True when the chunk covers ≥1 gold node."""
    return [bool(gold & chunk) for chunk in chunks]


def _mean(values: Sequence[float]) -> float:
    """Arithmetic mean; 0.0 for an empty sequence (no queries to average)."""
    return sum(values) / len(values) if values else 0.0


# ---------------------------------------------------------------------------
# Per-query metrics
# ---------------------------------------------------------------------------

def recall_node(sample: QuerySample, k: int) -> float:
    """Node-level recall@k — fraction of gold nodes covered by the top-k chunks."""
    if not sample.gold:
        return 0.0
    covered = _covered_nodes(sample.retrieved[:k])
    return len(sample.gold & covered) / len(sample.gold)


def precision_node(sample: QuerySample, k: int) -> float:
    """Node-level precision@k — gold share of all nodes the top-k chunks carry.

    Logged only: neighbouring nodes count against it, so it under-credits
    context anchoring — see module docstring.
    """
    covered = _covered_nodes(sample.retrieved[:k])
    if not covered:
        return 0.0
    return len(sample.gold & covered) / len(covered)


def precision_chunk(sample: QuerySample, k: int) -> float:
    """Chunk-level precision@k — share of top-k chunks that are relevant.

    Denominator is ``k`` (standard precision@k); a chunk is relevant when it
    covers ≥1 gold node, regardless of how much neighbouring context it adds.
    """
    if k <= 0:
        return 0.0
    relevant = sum(_relevant_flags(sample.retrieved[:k], sample.gold))
    return relevant / k


def recall_chunk(sample: QuerySample, k: int) -> float:
    """Chunk-level recall@k — relevant chunks in top-k over all relevant chunks.

    Denominator is ``|R|`` (``total_relevant_chunks``), the strategy-dependent
    count of relevant chunks in the whole collection.  Diagnostic only.
    """
    if sample.total_relevant_chunks <= 0:
        return 0.0
    relevant = sum(_relevant_flags(sample.retrieved[:k], sample.gold))
    return relevant / sample.total_relevant_chunks


def hit_at_k(sample: QuerySample, k: int) -> float:
    """1.0 if at least one relevant chunk appears in the top-k, else 0.0."""
    return 1.0 if any(_relevant_flags(sample.retrieved[:k], sample.gold)) else 0.0


def mrr(sample: QuerySample) -> float:
    """Reciprocal rank of the first relevant chunk (0.0 if none retrieved)."""
    for rank, chunk in enumerate(sample.retrieved, start=1):
        if sample.gold & chunk:
            return 1.0 / rank
    return 0.0


def ndcg_at_k(sample: QuerySample, k: int) -> float:
    """nDCG@k with binary chunk relevance; ideal DCG over ``min(k, |R|)``."""
    flags = _relevant_flags(sample.retrieved[:k], sample.gold)
    dcg = sum(1.0 / math.log2(rank + 1)
              for rank, rel in enumerate(flags, start=1) if rel)
    ideal_n = min(k, sample.total_relevant_chunks)
    idcg = sum(1.0 / math.log2(rank + 1) for rank in range(1, ideal_n + 1))
    return dcg / idcg if idcg > 0 else 0.0


# ---------------------------------------------------------------------------
# Aggregation (macro-average over queries)
# ---------------------------------------------------------------------------

def _aggregate(samples: Sequence[QuerySample], ks: Iterable[int]) -> dict:
    """Macro-average every metric over the given (already-filtered) samples."""
    ks = tuple(ks)
    return {
        "n_queries":       len(samples),
        "recall_node":     {k: _mean([recall_node(s, k) for s in samples]) for k in ks},
        "precision_chunk": {k: _mean([precision_chunk(s, k) for s in samples]) for k in ks},
        "recall_chunk":    {k: _mean([recall_chunk(s, k) for s in samples]) for k in ks},
        "precision_node":  {k: _mean([precision_node(s, k) for s in samples]) for k in ks},
        "hit":             {k: _mean([hit_at_k(s, k) for s in samples]) for k in ks},
        "ndcg":            {k: _mean([ndcg_at_k(s, k) for s in samples]) for k in ks},
        "mrr":             _mean([mrr(s) for s in samples]),
    }


def _scorable(samples: Iterable[QuerySample]) -> list[QuerySample]:
    """Keep only queries with gold nodes — negatives are not retrieval-scored."""
    return [s for s in samples if s.gold]


def evaluate(samples: Iterable[QuerySample],
             ks: Iterable[int] = DEFAULT_KS) -> dict:
    """Overall macro-averaged metrics over all scorable queries."""
    return _aggregate(_scorable(samples), ks)


def evaluate_by_category(samples: Iterable[QuerySample],
                         ks: Iterable[int] = DEFAULT_KS) -> dict[str, dict]:
    """Per-category macro-averaged metrics (categories sorted, negatives skipped)."""
    scorable = _scorable(samples)
    categories = sorted({s.category for s in scorable if s.category})
    return {
        category: _aggregate([s for s in scorable if s.category == category], ks)
        for category in categories
    }


def evaluate_full(samples: Iterable[QuerySample],
                  ks: Iterable[int] = DEFAULT_KS) -> dict:
    """Both views in one call: ``{"overall": {...}, "by_category": {...}}``.

    This is the entry point the benchmark runner calls; the result is plain
    nested dicts, ready to serialise to JSON.
    """
    samples = list(samples)
    return {
        "ks": list(ks),
        "overall": evaluate(samples, ks),
        "by_category": evaluate_by_category(samples, ks),
    }
