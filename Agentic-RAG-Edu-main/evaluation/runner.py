"""Benchmark runner — score one retrieval *variant* against the gold set.

This is the piece that wires the live engine to the pure metrics.  For a single
experiment variant (a specific chunker × embedder × retriever × reranker) it:

1. (optionally) indexes the whole corpus into the variant's ChromaDB collection;
2. builds the **reverse index** ``node_id -> {chunk_ids}`` by reading every
   chunk's ``covered_node_ids`` straight from the store — this yields ``|R|``
   (the relevant-chunk count) per query and tracks whatever chunking strategy
   is loaded, with no hard-coding;
3. for each gold question runs ``orchestrator.search()``, turns the ranked
   chunks into a :class:`QuerySample` (their ``covered_node_ids`` + the gold
   ``node_id``s + ``|R|``);
4. feeds the samples to :func:`evaluate_full` and writes
   ``evaluation/results/<label>.json`` with provenance, aggregate metrics
   (overall + per-category) and a per-query log for error analysis.

Design
------
* **Dependency-injected engine.**  The variant *is* the injected
  ``orchestrator`` (+ its ``store``); the runner does not construct models, so
  it reuses exactly the engine you already build in the Kaggle notebook.  The
  :class:`VariantConfig` only records knobs + metadata for the result file and
  is shaped so a future *sweep* can vary these keys without touching the core.
* **Negatives excluded.**  Questions with no gold node (``negative``) are
  skipped for retrieval scoring, matching the metric design.
* **Soft guard on ``|R| = 0``.**  If a question's gold nodes are covered by *no*
  indexed chunk (an indexing / mapping mismatch), the runner warns loudly and
  records it, but keeps going — never sacrifices a Kaggle GPU run to a hard
  failure.

Notebook usage (Kaggle)::

    from evaluation.runner import BenchmarkRunner, VariantConfig

    # build the SAME engine you already use (orchestrator + its store)
    runner = BenchmarkRunner(
        orchestrator=orchestrator,
        store=store,
        config=VariantConfig(label="adaptive__parsbert__hybrid__safora",
                             chunker="adaptive", embedder="parsbert",
                             retriever="hybrid", reranker="safora"),
    )
    result = runner.run(
        resolved_path="/kaggle/working/project/evaluation/dataset/resolved_gold.jsonl",
        docs_dir="/kaggle/input/datasets/aidinsahneh1/persian-rag-docs/persian-rag-docs/",
        index=True,            # set False if the collection is already built
        results_dir="/kaggle/working/project/evaluation/results",
    )
    print(result["metrics"]["overall"])
"""
from __future__ import annotations

import json
import logging
import re
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional, Union

from evaluation.metrics.retrieval_metrics import (
    DEFAULT_KS,
    QuerySample,
    evaluate_full,
    recall_node,
)

logger = logging.getLogger(__name__)

DEFAULT_RESOLVED = "evaluation/dataset/resolved_gold.jsonl"
DEFAULT_RESULTS_DIR = "evaluation/results"


@dataclass
class VariantConfig:
    """Knobs + metadata for one experiment variant (sweep-friendly).

    ``label`` becomes the result filename.  The ``chunker``/``embedder``/
    ``retriever``/``reranker`` fields are descriptive provenance (the actual
    engine is the injected orchestrator); a future sweep iterates over these.
    """

    label: str
    chunker: str = ""
    embedder: str = ""
    retriever: str = "hybrid"
    reranker: str = ""
    top_k: int = 10
    ks: tuple[int, ...] = DEFAULT_KS
    notes: str = ""

    def __post_init__(self) -> None:
        self.ks = tuple(self.ks)
        # Must retrieve at least as deep as the largest cut-off we report.
        self.top_k = max(self.top_k, max(self.ks))


@dataclass
class BenchmarkRunner:
    """Runs one variant end-to-end against the resolved gold set.

    Args:
        orchestrator: A ready ``RAGOrchestrator`` (the variant's engine).  Only
            ``search()`` and ``index_batch()`` are used.
        store: The same ``ChromaDBStore`` the orchestrator retrieves from; the
            runner calls ``all_covered_node_ids()`` and ``count()`` on it.
        config: The :class:`VariantConfig`.
    """

    orchestrator: Any
    store: Any
    config: VariantConfig

    # -- indexing -------------------------------------------------------

    def index_corpus(self, docs_dir: Union[str, Path]) -> int:
        """Index every ``.md`` under ``docs_dir`` via the orchestrator.

        Returns the number of documents indexed.
        """
        docs_dir = Path(docs_dir)
        paths = sorted(docs_dir.glob("*.md")) or sorted(docs_dir.rglob("*.md"))
        if not paths:
            raise FileNotFoundError(f"no .md files found under {docs_dir}")
        logger.info("Indexing %d documents from %s", len(paths), docs_dir)
        self.orchestrator.index_batch([str(p) for p in paths])
        return len(paths)

    # -- reverse index --------------------------------------------------

    def build_reverse_index(self) -> dict[str, set[str]]:
        """Build ``node_id -> {chunk_ids}`` from the indexed collection."""
        coverage = self.store.all_covered_node_ids()   # chunk_id -> [node_id]
        reverse: dict[str, set[str]] = {}
        for chunk_id, node_ids in coverage.items():
            for node_id in node_ids:
                reverse.setdefault(node_id, set()).add(chunk_id)
        logger.info("Reverse index built: %d distinct nodes across %d chunks",
                    len(reverse), len(coverage))
        return reverse

    @staticmethod
    def _relevant_chunks(gold_ids: set[str],
                         reverse: dict[str, set[str]]) -> set[str]:
        """All chunks in the collection covering at least one gold node (= R)."""
        relevant: set[str] = set()
        for node_id in gold_ids:
            relevant |= reverse.get(node_id, set())
        return relevant

    # -- gold loading ---------------------------------------------------

    @staticmethod
    def _load_records(resolved_path: Union[str, Path]) -> list[dict]:
        text = Path(resolved_path).read_text(encoding="utf-8")
        return [json.loads(line) for line in text.splitlines() if line.strip()]

    @staticmethod
    def _gold_ids(record: dict) -> set[str]:
        """Resolved gold node-ids for a record (drops null / unresolved pairs)."""
        return {p["node_id"] for p in record.get("relevant", []) if p.get("node_id")}

    @staticmethod
    def _first_hit_ranks(retrieved: list[list[str]],
                         gold_ids: set[str]) -> dict[str, Optional[int]]:
        """For each gold node, the 1-based rank of the first chunk covering it."""
        ranks: dict[str, Optional[int]] = {nid: None for nid in gold_ids}
        for rank, covered in enumerate(retrieved, start=1):
            covered_set = set(covered)
            for nid in gold_ids:
                if ranks[nid] is None and nid in covered_set:
                    ranks[nid] = rank
        return ranks

    # -- main loop ------------------------------------------------------

    def run(
        self,
        resolved_path: Union[str, Path] = DEFAULT_RESOLVED,
        *,
        docs_dir: Optional[Union[str, Path]] = None,
        index: bool = False,
        results_dir: Union[str, Path] = DEFAULT_RESULTS_DIR,
        write: bool = True,
    ) -> dict:
        """Index (optionally), retrieve, score, and write the result file.

        Args:
            resolved_path: ``resolved_gold.jsonl`` (gold enriched with node_ids).
            docs_dir:      Corpus directory; required only when ``index=True``.
            index:         When True, (re)index the corpus before scoring.
            results_dir:   Where to write ``<label>.json``.
            write:         When False, compute and return the result without
                           writing a file (used by tests).

        Returns:
            The full result dict (also written to disk unless ``write=False``).
        """
        if index:
            if docs_dir is None:
                raise ValueError("index=True requires docs_dir")
            self.index_corpus(docs_dir)

        reverse = self.build_reverse_index()
        records = self._load_records(resolved_path)

        # When the engine exposes two-stage search, also score the first-stage
        # (pre-rerank) candidate pool — so we can show the division of labour:
        # the first stage maximises recall INTO the pool, the reranker turns
        # that into precision without dropping recall.  Falls back gracefully
        # (final stage only) for engines that lack search_stages (e.g. tests).
        staged_fn = getattr(self.orchestrator, "search_stages", None)

        samples: list[QuerySample] = []
        first_samples: list[QuerySample] = []   # pre-rerank pool, when available
        first_pool_recalls: list[float] = []
        pool_sizes: list[int] = []
        per_query: list[dict] = []
        warnings: list[dict] = []
        skipped_no_gold = 0

        for record in records:
            gold_ids = self._gold_ids(record)
            if not gold_ids:                    # negative / fully-unresolved
                skipped_no_gold += 1
                continue

            relevant_chunks = self._relevant_chunks(gold_ids, reverse)
            total_relevant = len(relevant_chunks)
            if total_relevant == 0:
                missing = sorted(gold_ids)
                logger.warning(
                    "Q %s: no indexed chunk covers gold nodes %s "
                    "(|R|=0 — indexing/mapping mismatch)",
                    record.get("id"), missing,
                )
                warnings.append({"id": record.get("id"),
                                 "issue": "no_chunk_covers_gold",
                                 "gold_node_ids": missing})

            if staged_fn is not None:
                staged = staged_fn(record["question"], top_k=self.config.top_k)
                final_chunks = staged.final
                first_chunks = staged.first_stage
            else:
                final_chunks = self.orchestrator.search(
                    record["question"], top_k=self.config.top_k)
                first_chunks = None

            retrieved = [list((c.metadata or {}).get("covered_node_ids") or [])
                         for c in final_chunks]

            samples.append(QuerySample(
                retrieved=retrieved,
                gold=gold_ids,
                total_relevant_chunks=total_relevant,
                category=record.get("category", ""),
                query_id=record.get("id", ""),
            ))

            pool_recall: Optional[float] = None
            if first_chunks is not None:
                first_retrieved = [
                    list((c.metadata or {}).get("covered_node_ids") or [])
                    for c in first_chunks]
                fs_sample = QuerySample(
                    retrieved=first_retrieved,
                    gold=gold_ids,
                    total_relevant_chunks=total_relevant,
                    category=record.get("category", ""),
                    query_id=record.get("id", ""),
                )
                first_samples.append(fs_sample)
                # recall over the WHOLE pool (k = pool size) — the reranker ceiling.
                pool_recall = recall_node(fs_sample, len(first_retrieved))
                first_pool_recalls.append(pool_recall)
                pool_sizes.append(len(first_retrieved))

            per_query.append({
                "id": record.get("id"),
                "category": record.get("category", ""),
                "question": record.get("question", ""),
                "gold_node_ids": sorted(gold_ids),
                "total_relevant_chunks": total_relevant,
                "first_hit_rank": self._first_hit_ranks(retrieved, gold_ids),
                "first_stage_pool_recall": pool_recall,
                "retrieved_node_ids": retrieved,
            })

        metrics = evaluate_full(samples, self.config.ks)
        result = {
            "variant": asdict(self.config),
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "dataset": str(resolved_path),
            "corpus_chunks": self._safe_count(),
            "n_records": len(records),
            "n_scored": len(samples),
            "n_skipped_no_gold": skipped_no_gold,
            "n_warnings": len(warnings),
            "warnings": warnings,
            "metrics": metrics,
            "first_stage": self._first_stage_metrics(
                first_samples, first_pool_recalls, pool_sizes, self.config.ks),
            "per_query": per_query,
        }

        if write:
            out_path = Path(results_dir) / f"{self._slug(self.config.label)}.json"
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(
                json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
            logger.info("Wrote results to %s", out_path)
            result["_path"] = str(out_path)

        return result

    # -- helpers --------------------------------------------------------

    @staticmethod
    def _first_stage_metrics(
        first_samples: list[QuerySample],
        pool_recalls: list[float],
        pool_sizes: list[int],
        ks: tuple[int, ...],
    ) -> Optional[dict]:
        """Macro-averaged first-stage (pre-rerank) recall, or ``None``.

        ``recall_node`` at the report cut-offs measures how much the candidate
        order already helps; ``recall_node_pool`` (recall over the *entire*
        pre-rerank pool) is the ceiling the reranker can reach — the number that
        proves the first stage is doing its recall job.
        """
        if not first_samples:
            return None

        def _mean(values: list[float]) -> float:
            return sum(values) / len(values) if values else 0.0

        return {
            "n_queries": len(first_samples),
            "recall_node": {k: _mean([recall_node(s, k) for s in first_samples])
                            for k in ks},
            "recall_node_pool": _mean(pool_recalls),
            "pool_size_mean": _mean([float(n) for n in pool_sizes]),
        }

    def _safe_count(self) -> Optional[int]:
        try:
            return int(self.store.count())
        except Exception:  # noqa: BLE001  (count is best-effort provenance)
            return None

    @staticmethod
    def _slug(label: str) -> str:
        """Filesystem-safe variant label."""
        slug = re.sub(r"[^0-9A-Za-z._-]+", "_", label.strip())
        return slug.strip("_") or "variant"
