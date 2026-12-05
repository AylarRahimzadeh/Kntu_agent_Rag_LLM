"""Phase 1 — retrieval ablation sweep (chunker × retriever × reranker).

This module runs the full retrieval ablation grid for the thesis evaluation
chapter, writes one raw JSON result per variant, then aggregates everything into
a tidy ``pandas`` DataFrame and renders defense-ready figures.

Grid (3 × 5 × 2 = 30 variants)
------------------------------
* **chunker**   ∈ ``{adaptive, hierarchical, fixed}``
      - ``adaptive``     : AdaptiveHierarchicalChunker (3 Laws, structure-aware)
      - ``hierarchical`` : HierarchicalChunker (pre-order DFS, structure-aware)
      - ``fixed``         : FixedSizeChunker — naive, structure-blind baseline
                             (the RQ1 comparison point; no prior sweep ever
                             benchmarked a naive chunker against the two
                             structure-aware strategies above)
* **retriever** ∈ ``{dense, sparse, hybrid55, hybrid64, hybrid46}``
      - ``dense``    : pure semantic (BM25 disabled)
      - ``sparse``   : pure BM25 (dense disabled)
      - ``hybrid55`` : weighted RRF, dense 0.5 / sparse 0.5
      - ``hybrid64`` : weighted RRF, dense 0.6 / sparse 0.4
      - ``hybrid46`` : weighted RRF, dense 0.4 / sparse 0.6
* **reranker**  ∈ ``{safora, none}``                  (SaforA cross-encoder on/off)

The embedding model (ParsBERT) and the reranker (SaforA) are **never swapped** in
this phase, so dimension/compatibility mismatches cannot occur — we isolate the
contribution of each *strategy*.

Critical optimisation — index ONCE per chunker
----------------------------------------------
Embedding the corpus is by far the most expensive step.  The sweep therefore
builds the ChromaDB collection + BM25 index **once per chunker** (the OUTER
loop) — exactly three index builds total — and every cheaper retriever/reranker
variant reuses that already-indexed engine in memory.  Switching the retriever
mode/weights and toggling the reranker are O(1) attribute updates on the live
engine; the inner loop never re-embeds and never rebuilds BM25.  This keeps the
whole 30-variant sweep within a single Kaggle GPU session.

The heavy engine imports (chromadb, hazm, the chunkers) are done lazily inside
:func:`run_sweep`, so importing this module to call :func:`aggregate_results` or
the plotting helpers stays dependency-light and works offline.

Notebook usage (Kaggle)::

    from evaluation.sweep import run_sweep, aggregate_results, make_all_figures
    from modules.embedding.parsbert_embedder import ParsBERTEmbedder
    from modules.retrieval.cross_encoder_reranker import CrossEncoderReranker

    embedder = ParsBERTEmbedder(model_name=MODEL_NAME, device=DEVICE)  # once
    reranker = CrossEncoderReranker()                                  # once

    run_sweep(
        embedder=embedder, reranker=reranker,
        count_tokens=count_tokens, max_tokens=MAX_TOKENS, model_name=MODEL_NAME,
        docs_dir="/kaggle/input/datasets/aidinsahneh1/persian-rag-docs/persian-rag-docs/",
        resolved_path="/kaggle/working/project/evaluation/dataset/resolved_gold.jsonl",
        results_dir="/kaggle/working/project/evaluation/results",
    )
    df = aggregate_results("/kaggle/working/project/evaluation/results")
    make_all_figures(df, "/kaggle/working/project/evaluation/results/figures")
"""
from __future__ import annotations

import json
import logging
import os
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Optional, Sequence, Union

logger = logging.getLogger(__name__)

DEFAULT_WORK_DIR = "/kaggle/working/vector_store"
DEFAULT_RESULTS_DIR = "evaluation/results"
DEFAULT_RESOLVED = "evaluation/dataset/resolved_gold.jsonl"

#: Cut-offs reported for every metric (must match the runner's DEFAULT_KS).
SWEEP_KS: tuple[int, ...] = (1, 3, 5, 10)


# ---------------------------------------------------------------------------
# Variant definitions
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class RetrieverVariant:
    """One retriever configuration in the sweep.

    Attributes:
        name:          Short, filesystem-safe id used in the result label
                       (e.g. ``"hybrid64"``).
        mode:          ``"dense"`` | ``"sparse"`` | ``"hybrid"`` — controls which
                       search engines :class:`SweepRetriever` actually runs.
        dense_weight:  RRF weight for the dense ranking (used in ``hybrid`` mode).
        sparse_weight: RRF weight for the BM25 ranking (used in ``hybrid`` mode).
    """

    name: str
    mode: str
    dense_weight: float
    sparse_weight: float


#: The five retriever variants, ordered by *dense ratio* (0.0 → 1.0) so that
#: weight-sweep plots read left-to-right from "all lexical" to "all semantic".
RETRIEVER_VARIANTS: tuple[RetrieverVariant, ...] = (
    RetrieverVariant("sparse",   "sparse", 0.0, 1.0),
    RetrieverVariant("hybrid46", "hybrid", 0.4, 0.6),
    RetrieverVariant("hybrid55", "hybrid", 0.5, 0.5),
    RetrieverVariant("hybrid64", "hybrid", 0.6, 0.4),
    RetrieverVariant("dense",    "dense",  1.0, 0.0),
)

#: (label, use_reranker) pairs for the reranker axis.
RERANKER_OPTIONS: tuple[tuple[str, bool], ...] = (
    ("safora", True),
    ("none",   False),
)

#: Dense-weight of each retriever name — the x-axis for weight-sweep figures.
DENSE_WEIGHT_BY_NAME: dict[str, float] = {
    v.name: v.dense_weight for v in RETRIEVER_VARIANTS
}

#: Canonical left-to-right ordering of retriever names for tables/plots.
RETRIEVER_ORDER: tuple[str, ...] = tuple(v.name for v in RETRIEVER_VARIANTS)
#: "fixed" (the naive baseline) is ordered last so structure-aware-vs-naive
#: reads left-to-right as "best → worst" in every table/plot.
CHUNKER_ORDER: tuple[str, ...] = ("adaptive", "hierarchical", "fixed")
ALL_CHUNKER_ORDER: tuple[str, ...] = (
    "adaptive",
    "hierarchical",
    "fixed",
    "recursive",
    "header_with_breadcrumb",
    "header_without_breadcrumb",
    "adaptive_no_l1",
    "adaptive_no_l2",
    "adaptive_no_l3",
    "adaptive_no_laws",
)


# ---------------------------------------------------------------------------
# SweepRetriever — runtime mode switch (lazy subclass of HybridRetriever)
# ---------------------------------------------------------------------------

_SWEEP_RETRIEVER_CLS: Optional[type] = None


def _sweep_retriever_cls() -> type:
    """Return (and cache) a ``HybridRetriever`` subclass with a ``mode`` switch.

    Defined lazily so this module imports without hazm / rank-bm25 present.
    ``mode`` selects which engines actually run:

    * ``"dense"``  — BM25 search is short-circuited to ``[]`` (pure semantic).
    * ``"sparse"`` — dense search is short-circuited to ``[]`` (pure BM25).
    * ``"hybrid"`` — both run and are fused by the parent's weighted RRF.

    Short-circuiting the disabled engine (rather than zeroing its weight) is the
    only correct way to get *pure* dense/sparse rankings: a zero-weighted engine
    still injects its candidates at RRF score 0, which would then leak into the
    reranker's candidate pool and contaminate the result.
    """
    global _SWEEP_RETRIEVER_CLS
    if _SWEEP_RETRIEVER_CLS is not None:
        return _SWEEP_RETRIEVER_CLS

    from modules.retrieval.hybrid_retriever import HybridRetriever

    class SweepRetriever(HybridRetriever):  # type: ignore[misc,valid-type]
        """``HybridRetriever`` whose dense/sparse passes can be toggled at runtime."""

        def __init__(self, *args: Any, mode: str = "hybrid", **kwargs: Any) -> None:
            super().__init__(*args, **kwargs)
            self.mode = mode

        def _dense_search(self, query, top_k):  # type: ignore[override]
            if self.mode == "sparse":
                return []
            return super()._dense_search(query, top_k)

        def _sparse_search(self, query, top_k):  # type: ignore[override]
            if self.mode == "dense":
                return []
            return super()._sparse_search(query, top_k)

    _SWEEP_RETRIEVER_CLS = SweepRetriever
    return SweepRetriever


def _configure_engine(orchestrator: Any, retriever: Any,
                      variant: RetrieverVariant, use_reranker: bool,
                      reranker: Any) -> None:
    """Flip the live engine to a new variant — O(1), no re-indexing.

    Intentionally mutates the engine's knobs in place: this *is* the sweep
    optimisation — one indexed engine, only cheap retrieval knobs change between
    variants, so the corpus is never re-embedded inside the inner loop.
    """
    retriever.mode = variant.mode
    retriever._dense_weight = variant.dense_weight
    retriever._sparse_weight = variant.sparse_weight
    orchestrator._reranker = reranker if use_reranker else None


# ---------------------------------------------------------------------------
# Chunker factory
# ---------------------------------------------------------------------------

def _build_chunker(name: str, max_tokens: int,
                   count_tokens: Callable[[str], int]) -> Any:
    """Construct a chunker by name (lazy heavy import)."""
    if name == "adaptive":
        from modules.chunking.adaptive_hierarchical_chunker import (
            AdaptiveHierarchicalChunker,
        )
        return AdaptiveHierarchicalChunker(
            max_chunk_tokens=max_tokens, token_estimator=count_tokens)
    if name == "adaptive_no_l1":
        from modules.chunking.adaptive_hierarchical_chunker import AdaptiveNoL1Chunker
        return AdaptiveNoL1Chunker(
            max_chunk_tokens=max_tokens, token_estimator=count_tokens)
    if name == "adaptive_no_l2":
        from modules.chunking.adaptive_hierarchical_chunker import AdaptiveNoL2Chunker
        return AdaptiveNoL2Chunker(
            max_chunk_tokens=max_tokens, token_estimator=count_tokens)
    if name == "adaptive_no_l3":
        from modules.chunking.adaptive_hierarchical_chunker import AdaptiveNoL3Chunker
        return AdaptiveNoL3Chunker(
            max_chunk_tokens=max_tokens, token_estimator=count_tokens)
    if name == "adaptive_no_laws":
        from modules.chunking.adaptive_hierarchical_chunker import AdaptiveNoLawsChunker
        return AdaptiveNoLawsChunker(
            max_chunk_tokens=max_tokens, token_estimator=count_tokens)
    if name == "hierarchical":
        from modules.chunking.hierarchical_chunker import HierarchicalChunker
        return HierarchicalChunker(
            max_chunk_tokens=max_tokens, token_estimator=count_tokens)
    if name == "fixed":
        from modules.chunking.fixed_size_chunker import FixedSizeChunker
        return FixedSizeChunker(
            max_chunk_tokens=max_tokens, token_estimator=count_tokens)
    if name == "recursive":
        from modules.chunking.recursive_chunker import RecursiveChunker
        return RecursiveChunker(
            max_chunk_tokens=max_tokens, token_estimator=count_tokens)
    if name in ("header", "header_with_breadcrumb"):
        from modules.chunking.header_chunker import HeaderChunker
        return HeaderChunker(
            max_chunk_tokens=max_tokens, with_breadcrumb=True, token_estimator=count_tokens)
    if name == "header_without_breadcrumb":
        from modules.chunking.header_chunker import HeaderChunker
        return HeaderChunker(
            max_chunk_tokens=max_tokens, with_breadcrumb=False, token_estimator=count_tokens)
    raise ValueError(
        f"unknown chunker {name!r} (expected one of 'adaptive', 'hierarchical', 'fixed', 'recursive', 'header_with_breadcrumb', 'header_without_breadcrumb', 'adaptive_no_l1', 'adaptive_no_l2', 'adaptive_no_l3', 'adaptive_no_laws')")


# ---------------------------------------------------------------------------
# The sweep
# ---------------------------------------------------------------------------

def run_sweep(
    *,
    embedder: Any,
    reranker: Any,
    count_tokens: Callable[[str], int],
    max_tokens: int,
    model_name: str,
    docs_dir: Union[str, Path],
    resolved_path: Union[str, Path] = DEFAULT_RESOLVED,
    results_dir: Union[str, Path] = DEFAULT_RESULTS_DIR,
    work_dir: Union[str, Path] = DEFAULT_WORK_DIR,
    chunkers: Sequence[str] = CHUNKER_ORDER,
    retriever_variants: Sequence[RetrieverVariant] = RETRIEVER_VARIANTS,
    reranker_options: Sequence[tuple[str, bool]] = RERANKER_OPTIONS,
    cand_pool: int = 40,
    top_k: int = 10,
    rrf_k: int = 60,
    verbose: bool = True,
) -> list[dict]:
    """Run the full retrieval ablation grid and write one JSON per variant.

    The embedder and reranker are dependency-injected (built once by the
    caller) and shared across every variant.  For each chunker the corpus is
    indexed exactly once; the inner loop only flips retrieval knobs.

    Args:
        embedder:       A ready ``BaseEmbedder`` (built once, shared).
        reranker:       A ready ``BaseReranker`` (built once, shared); attached
                        only for the ``reranker="safora"`` variants.
        count_tokens:   Token-count callable aligned with the embedding model.
        max_tokens:     Token ceiling passed to the chunkers (settings.yaml may
                        still override it via ``chunking.max_chunk_tokens``).
        model_name:     Embedding model id, recorded in store/result provenance.
        docs_dir:       Directory of ``.md`` corpus documents.
        resolved_path:  ``resolved_gold.jsonl`` (gold enriched with node_ids).
        results_dir:    Where ``retr_<chunker>_<retriever>_<reranker>.json`` go.
        work_dir:       Scratch dir for the per-chunker Chroma DB + BM25 pickle.
        chunkers:       Which chunkers to sweep (outer loop).
        retriever_variants: Which retriever variants to sweep (inner loop).
        reranker_options:   ``(label, use_reranker)`` pairs (inner loop).
        cand_pool:      Dense/sparse candidate-pool size per engine.  Should be
                        ``>= top_k * pipeline.retrieval_top_k_multiplier`` so the
                        reranker sees the full intended pool.
        top_k:          Final cut-off the runner retrieves to (>= max(ks)).
        rrf_k:          RRF smoothing constant.
        verbose:        Print live progress (Kaggle shows ``print`` even though
                        the ``evaluation.*`` loggers are silent there).

    Returns:
        The list of per-variant result dicts (also written to ``results_dir``).
    """
    def _say(msg: str, **kw: Any) -> None:
        if verbose:
            print(msg, flush=True, **kw)
    from modules.ingestion.ingestion_pipeline import IngestionPipeline
    from modules.vector_store.chroma_store import ChromaDBStore
    from pipeline.rag_orchestrator import RAGOrchestrator
    from evaluation.runner import BenchmarkRunner, VariantConfig

    results_dir = Path(results_dir)
    results_dir.mkdir(parents=True, exist_ok=True)
    work_dir = Path(work_dir)

    docs = sorted(Path(docs_dir).glob("*.md")) or sorted(Path(docs_dir).rglob("*.md"))
    if not docs:
        raise FileNotFoundError(f"no .md files found under {docs_dir}")

    sweep_cls = _sweep_retriever_cls()
    all_results: list[dict] = []
    n_total = len(chunkers) * len(retriever_variants) * len(reranker_options)
    done = 0
    t_sweep = time.perf_counter()

    for ci, chunker_name in enumerate(chunkers, start=1):
        logger.info("=" * 72)
        logger.info("OUTER LOOP — indexing once for chunker=%s", chunker_name)
        logger.info("=" * 72)
        _say("=" * 72)
        _say(f"[chunker {ci}/{len(chunkers)}] {chunker_name} — indexing corpus once "
             f"(the only expensive step)...")

        chunker = _build_chunker(chunker_name, max_tokens, count_tokens)

        persist_dir = str(work_dir / f"sweep_{chunker_name}_db")
        bm25_path = str(work_dir / f"sweep_{chunker_name}_bm25.pkl")
        if os.path.exists(bm25_path):          # start from a clean BM25 corpus
            os.remove(bm25_path)

        store = ChromaDBStore(
            collection_name=f"sweep_{chunker_name}",
            persist_directory=persist_dir,
            recreate_if_exists=True,
            model_name=model_name,
            token_estimator=count_tokens,
        )
        retriever = sweep_cls(
            embedder=embedder,
            vector_store=store,
            dense_weight=0.6,
            sparse_weight=0.4,
            top_k_dense=cand_pool,
            top_k_sparse=cand_pool,
            rrf_k=rrf_k,
            bm25_index_path=bm25_path,
        )
        orchestrator = RAGOrchestrator(
            ingestion_pipeline=IngestionPipeline(token_estimator=count_tokens),
            chunker=chunker,
            embedder=embedder,
            vector_store=store,
            retriever=retriever,
            reranker=reranker,
        )

        # The one expensive step — done twice in the whole sweep.
        t_idx = time.perf_counter()
        orchestrator.index_batch([str(p) for p in docs])
        n_chunks = store.count()
        logger.info("Indexed %d chunks for chunker=%s", n_chunks, chunker_name)
        _say(f"  indexed {n_chunks} chunks in {time.perf_counter() - t_idx:5.1f}s")
        _say("-" * 72)

        for variant in retriever_variants:
            for rer_name, use_rer in reranker_options:
                _configure_engine(orchestrator, retriever, variant, use_rer, reranker)

                label = f"retr_{chunker_name}_{variant.name}_{rer_name}"
                _say(f"[{done + 1:2d}/{n_total}] {label:36s} ", end="")
                t_var = time.perf_counter()
                config = VariantConfig(
                    label=label,
                    chunker=chunker_name,
                    embedder="parsbert",
                    retriever=variant.name,
                    reranker=rer_name,
                    top_k=top_k,
                    ks=SWEEP_KS,
                    notes=(f"mode={variant.mode} "
                           f"dense_w={variant.dense_weight} "
                           f"sparse_w={variant.sparse_weight} "
                           f"cand_pool={cand_pool}"),
                )
                runner = BenchmarkRunner(
                    orchestrator=orchestrator, store=store, config=config)
                result = runner.run(
                    resolved_path=resolved_path,
                    index=False,                # already indexed for this chunker
                    results_dir=results_dir,
                )
                all_results.append(result)
                done += 1

                o = result["metrics"]["overall"]
                dt = time.perf_counter() - t_var
                logger.info(
                    "[%2d/%2d] %-32s  R@5(node)=%.3f  nDCG@5=%.3f  MRR=%.3f  "
                    "P@1=%.3f  |R|warn=%d",
                    done, n_total, label,
                    o["recall_node"][5], o["ndcg"][5], o["mrr"],
                    o["precision_chunk"][1], result["n_warnings"],
                )
                _say(f"done {dt:5.1f}s | R@5={o['recall_node'][5]:.3f} "
                     f"nDCG@5={o['ndcg'][5]:.3f} MRR={o['mrr']:.3f} "
                     f"P@1={o['precision_chunk'][1]:.3f} warn={result['n_warnings']}")

    total = time.perf_counter() - t_sweep
    logger.info("Sweep complete — %d variants written to %s", done, results_dir)
    _say("=" * 72)
    _say(f"Sweep complete — {done} variants in {total / 60:.1f} min "
         f"→ {results_dir}")
    return all_results


# ---------------------------------------------------------------------------
# Aggregation
# ---------------------------------------------------------------------------

def _at_k(metric: Optional[dict], k: int) -> Optional[float]:
    """Read ``metric[k]`` tolerating JSON's int→str key coercion."""
    if not isinstance(metric, dict):
        return None
    if k in metric:
        return metric[k]
    return metric.get(str(k))


def aggregate_results(results_dir: Union[str, Path] = DEFAULT_RESULTS_DIR,
                      *, pattern: str = "retr_*.json",
                      ks: Sequence[int] = SWEEP_KS):
    """Read every sweep result JSON into one tidy ``pandas`` DataFrame.

    One row per variant with the headline metrics flattened to columns
    (``recall@k``, ``precision@k``, ``ndcg@k``, ``hit@k``, ``mrr``) plus the
    variant provenance (``chunker``, ``retriever``, ``reranker``,
    ``dense_weight``).  Rows are sorted by ``(chunker, retriever order,
    reranker)`` for stable, readable output and plotting.

    Args:
        results_dir: Directory holding ``retr_*.json`` files.
        pattern:     Glob for the result files.
        ks:          Cut-offs to flatten into columns.

    Returns:
        A ``pandas.DataFrame`` (empty if no files match).
    """
    import pandas as pd

    rows: list[dict[str, Any]] = []
    for fp in sorted(Path(results_dir).glob(pattern)):
        data = json.loads(fp.read_text(encoding="utf-8"))
        variant = data.get("variant", {})
        overall = data.get("metrics", {}).get("overall", {})

        retriever = variant.get("retriever", "")
        row: dict[str, Any] = {
            "file":        fp.name,
            "chunker":     variant.get("chunker", ""),
            "retriever":   retriever,
            "reranker":    variant.get("reranker", ""),
            "dense_weight": DENSE_WEIGHT_BY_NAME.get(retriever),
            "n_queries":   overall.get("n_queries"),
            "n_warnings":  data.get("n_warnings"),
            "mrr":         overall.get("mrr"),
        }
        for k in ks:
            row[f"recall@{k}"]    = _at_k(overall.get("recall_node"), k)
            row[f"precision@{k}"] = _at_k(overall.get("precision_chunk"), k)
            row[f"ndcg@{k}"]      = _at_k(overall.get("ndcg"), k)
            row[f"hit@{k}"]       = _at_k(overall.get("hit"), k)
        # First-stage (pre-rerank) recall — present only for two-stage runs.
        fs = data.get("first_stage") or {}
        row["fs_recall@5"]   = _at_k(fs.get("recall_node"), 5)
        row["fs_recall_pool"] = fs.get("recall_node_pool")
        row["pool_size"]     = fs.get("pool_size_mean")
        rows.append(row)

    df = pd.DataFrame(rows)
    if df.empty:
        logger.warning("aggregate_results: no files matched %s in %s",
                       pattern, results_dir)
        return df

    # Stable, human-friendly ordering for tables and plots.
    df["chunker"] = pd.Categorical(df["chunker"], CHUNKER_ORDER, ordered=True)
    df["retriever"] = pd.Categorical(df["retriever"], RETRIEVER_ORDER, ordered=True)
    df = df.sort_values(["chunker", "retriever", "reranker"]).reset_index(drop=True)
    return df


def save_summary_csv(df, path: Union[str, Path]) -> str:
    """Write the aggregated DataFrame to CSV (UTF-8) and return the path."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path, index=False, encoding="utf-8-sig")
    logger.info("Wrote summary CSV → %s", path)
    return str(path)


# ---------------------------------------------------------------------------
# Figures  (English labels on purpose: matplotlib renders Persian/RTL poorly
# without arabic_reshaper + a Persian font — standard for thesis metric plots)
# ---------------------------------------------------------------------------

def _setup_style() -> None:
    import seaborn as sns
    sns.set_theme(style="whitegrid", context="talk")


def _annotate_bars(ax, fmt: str = "{:.3f}", fontsize: int = 11) -> None:
    """Print the value on top of every real bar in an Axes.

    seaborn >=0.13's barplot() adds zero-size proxy Rectangles (used to build
    the legend swatches) to ``ax.patches`` alongside the real bars. Skipping
    any patch with zero width filters those out — real bars always have a
    non-zero dodge width, so this never drops genuine (including legitimately
    zero-height) data bars.
    """
    for patch in ax.patches:
        if patch.get_width() == 0:  # seaborn's zero-size legend-proxy patch
            continue
        height = patch.get_height()
        if height is None or (isinstance(height, float) and height != height):  # NaN
            continue
        ax.annotate(
            fmt.format(height),
            (patch.get_x() + patch.get_width() / 2, height),
            ha="center", va="bottom", fontsize=fontsize,
            xytext=(0, 2), textcoords="offset points",
        )


def _save(fig, out_path: Optional[Union[str, Path]]):
    if out_path is None:
        return None
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=200, bbox_inches="tight")
    logger.info("Saved figure → %s", out_path)
    return str(out_path)


def plot_chunker_comparison(df, *, retriever: str = "hybrid64",
                            reranker: str = "safora",
                            metrics: Sequence[str] = ("recall@5", "ndcg@5", "mrr"),
                            out_path: Optional[Union[str, Path]] = None):
    """Adaptive vs Hierarchical vs Fixed-size, at a fixed retriever+reranker.

    Holding the retriever and reranker fixed isolates the *chunking* effect —
    both the headline structure-aware-vs-structure-aware claim (adaptive beats
    hierarchical) and the RQ1 baseline claim (both beat the naive fixed-size
    chunker) read directly off this one figure. Renders one bar group per
    chunker present in ``df["chunker"]`` — no code change needed when a new
    chunker's results are added, only ``CHUNKER_ORDER``.
    """
    import matplotlib.pyplot as plt
    import pandas as pd

    _setup_style()
    sub = df[(df["retriever"] == retriever) & (df["reranker"] == reranker)]
    if sub.empty:
        raise ValueError(f"no rows for retriever={retriever} reranker={reranker}")

    long = sub.melt(id_vars="chunker", value_vars=list(metrics),
                    var_name="metric", value_name="score")
    long["chunker"] = long["chunker"].astype(str)

    fig, ax = plt.subplots(figsize=(10, 6))
    import seaborn as sns
    sns.barplot(data=long, x="metric", y="score", hue="chunker",
                palette="Set2", ax=ax, edgecolor="black", linewidth=0.6)
    _annotate_bars(ax)
    ax.set_ylim(0, 1.05)
    ax.set_xlabel("")
    ax.set_ylabel("score")
    ax.set_title(f"Chunking strategy — {retriever} + reranker:{reranker}")
    ax.legend(title="chunker", frameon=True)
    fig.tight_layout()
    _save(fig, out_path)
    return fig


def plot_reranker_effect(df, *, chunker: str = "adaptive",
                         metric: str = "ndcg@5",
                         out_path: Optional[Union[str, Path]] = None):
    """Reranker on/off across every retriever, for one chunker.

    The vertical gap between the two bars at each retriever is the cross-encoder
    lift — the visual argument for keeping reranking in the pipeline.
    """
    import matplotlib.pyplot as plt
    import seaborn as sns

    _setup_style()
    sub = df[df["chunker"] == chunker]
    if sub.empty:
        raise ValueError(f"no rows for chunker={chunker}")

    fig, ax = plt.subplots(figsize=(11, 6))
    sns.barplot(data=sub, x="retriever", y=metric, hue="reranker",
                order=[r for r in RETRIEVER_ORDER if r in set(sub["retriever"])],
                hue_order=["safora", "none"], palette="Set1",
                ax=ax, edgecolor="black", linewidth=0.6)
    _annotate_bars(ax)
    ax.set_ylim(0, 1.05)
    ax.set_xlabel("retriever")
    ax.set_ylabel(metric)
    ax.set_title(f"Reranker effect on {metric} — chunker:{chunker}")
    ax.legend(title="reranker", frameon=True)
    fig.tight_layout()
    _save(fig, out_path)
    return fig


def plot_weight_heatmap(df, *, reranker: str = "safora",
                        metric: str = "ndcg@5",
                        out_path: Optional[Union[str, Path]] = None):
    """Heatmap of one metric over (chunker × retriever weight), fixed reranker.

    Columns run from all-lexical (sparse) to all-semantic (dense), so the
    gradient shows directly how the dense/sparse balance moves accuracy.
    """
    import matplotlib.pyplot as plt
    import seaborn as sns

    _setup_style()
    sub = df[df["reranker"] == reranker]
    if sub.empty:
        raise ValueError(f"no rows for reranker={reranker}")

    pivot = sub.pivot_table(index="chunker", columns="retriever",
                            values=metric, observed=True)
    pivot = pivot.reindex(index=[c for c in CHUNKER_ORDER if c in pivot.index],
                          columns=[r for r in RETRIEVER_ORDER if r in pivot.columns])

    fig, ax = plt.subplots(figsize=(10, 4.5))
    sns.heatmap(pivot, annot=True, fmt=".3f", cmap="YlGnBu",
                vmin=float(pivot.min().min()), vmax=float(pivot.max().max()),
                linewidths=0.5, linecolor="white", cbar_kws={"label": metric}, ax=ax)
    ax.set_xlabel("retriever  (lexical → semantic)")
    ax.set_ylabel("chunker")
    ax.set_title(f"{metric} across retriever weights — reranker:{reranker}")
    fig.tight_layout()
    _save(fig, out_path)
    return fig


def plot_weight_lines(df, *, reranker: str = "safora",
                      metric: str = "ndcg@5",
                      out_path: Optional[Union[str, Path]] = None):
    """Line plot of one metric vs dense-weight, one line per chunker.

    A continuous view of the same information as :func:`plot_weight_heatmap`:
    x is the dense RRF weight (0.0 = pure BM25 … 1.0 = pure semantic).
    """
    import matplotlib.pyplot as plt
    import seaborn as sns

    _setup_style()
    sub = df[(df["reranker"] == reranker) & df["dense_weight"].notna()].copy()
    if sub.empty:
        raise ValueError(f"no rows for reranker={reranker}")
    sub = sub.sort_values("dense_weight")
    sub["chunker"] = sub["chunker"].astype(str)

    fig, ax = plt.subplots(figsize=(10, 6))
    sns.lineplot(data=sub, x="dense_weight", y=metric, hue="chunker",
                 marker="o", markersize=10, linewidth=2.5,
                 palette="Set2", ax=ax)
    ax.set_xticks(sorted(sub["dense_weight"].unique()))
    ax.set_xlabel("dense weight   (0.0 = BM25 only  →  1.0 = dense only)")
    ax.set_ylabel(metric)
    ax.set_title(f"{metric} vs dense/sparse balance — reranker:{reranker}")
    ax.legend(title="chunker", frameon=True)
    fig.tight_layout()
    _save(fig, out_path)
    return fig


def make_all_figures(df, fig_dir: Union[str, Path],
                     *, fmt: str = "png") -> list[str]:
    """Render and save the full defense figure set; return the saved paths."""
    import matplotlib.pyplot as plt

    fig_dir = Path(fig_dir)
    fig_dir.mkdir(parents=True, exist_ok=True)
    saved: list[str] = []
    specs = [
        ("01_chunker_comparison", lambda p: plot_chunker_comparison(df, out_path=p)),
        ("02_reranker_effect_adaptive",
         lambda p: plot_reranker_effect(df, chunker="adaptive", out_path=p)),
        ("03_reranker_effect_hierarchical",
         lambda p: plot_reranker_effect(df, chunker="hierarchical", out_path=p)),
        ("04_reranker_effect_fixed",
         lambda p: plot_reranker_effect(df, chunker="fixed", out_path=p)),
        ("05_weight_heatmap_ndcg", lambda p: plot_weight_heatmap(df, out_path=p)),
        ("06_weight_lines_ndcg", lambda p: plot_weight_lines(df, out_path=p)),
        ("07_weight_lines_recall",
         lambda p: plot_weight_lines(df, metric="recall@5", out_path=p)),
    ]
    for name, fn in specs:
        path = fig_dir / f"{name}.{fmt}"
        try:
            fig = fn(path)
            saved.append(str(path))
            plt.close(fig)
        except Exception as exc:  # noqa: BLE001 — one bad facet shouldn't abort all
            logger.warning("figure %s skipped: %s", name, exc)
    return saved
