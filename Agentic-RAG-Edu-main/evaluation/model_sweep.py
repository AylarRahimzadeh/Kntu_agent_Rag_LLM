"""Phase 1 — base-model deep-dive sweep (embedding × reranker).

With the *architecture* locked from the ablation study — Adaptive chunker +
Hybrid retrieval (0.5/0.5) + reranker ON — this sweep varies only the two base
models to find the highest retrieval ceiling for Persian:

* **embedding** ∈ {bge-m3, e5-large, persian-e5}  (+ optional parsbert control)
* **reranker**  ∈ {safora, bge-v2-m3, jina-v2, minilm-l12}

Critical optimisation — re-index ONCE per embedding
---------------------------------------------------
Changing the embedding model changes the vector space, so each embedding needs
its own freshly-embedded ChromaDB collection (the expensive step).  Changing the
reranker needs **no** re-index — it only reorders an already-retrieved candidate
pool.  Therefore the OUTER loop is the embedding (one index build each) and the
INNER loop is the reranker (a cheap model swap).  Reranker models are loaded once
and cached across all embeddings; the embedding model + its store are freed
between outer iterations to bound T4 VRAM.

Heavy engine imports are lazy (inside :func:`run_model_sweep`) so importing this
module for :func:`aggregate_model_results` / plotting stays dependency-light.

Notebook usage (Kaggle)::

    from evaluation.model_sweep import run_model_sweep, aggregate_model_results, make_all_model_figures
    run_model_sweep(
        docs_dir="/kaggle/input/datasets/aidinsahneh1/persian-rag-docs/persian-rag-docs/",
        resolved_path="/kaggle/working/project/evaluation/dataset/resolved_gold.jsonl",
        results_dir="/kaggle/working/project/evaluation/results",
        device="cuda",
    )
    df = aggregate_model_results("/kaggle/working/project/evaluation/results")
    make_all_model_figures(df, "/kaggle/working/project/evaluation/results/figures")
"""
from __future__ import annotations

import gc
import json
import logging
import os
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Optional, Sequence, Union

from evaluation.sweep import (
    DEFAULT_RESOLVED,
    DEFAULT_RESULTS_DIR,
    DEFAULT_WORK_DIR,
    SWEEP_KS,
    _annotate_bars,
    _at_k,
    _save,
    _setup_style,
    _sweep_retriever_cls,
)

logger = logging.getLogger(__name__)

# Locked architecture (from the Phase-1 ablation study).
FIXED_CHUNKER = "adaptive"
FIXED_DENSE_WEIGHT = 0.5
FIXED_SPARSE_WEIGHT = 0.5


# ---------------------------------------------------------------------------
# Model specs  (add a model = append one entry — the "lightbulb" contract)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class EmbedderSpec:
    """One embedding model in the sweep.

    ``kind`` selects the concrete embedder class:
      * ``"sentence_transformer"`` → :class:`SentenceTransformerEmbedder`
        (auto pooling/dim; ``query_prefix``/``passage_prefix`` for the E5 family);
      * ``"auto_model"`` → the legacy :class:`ParsBERTEmbedder` (BERT mean/CLS),
        used only for the ParsBERT control.
    """

    key: str
    model_name: str
    kind: str = "sentence_transformer"
    query_prefix: str = ""
    passage_prefix: str = ""
    normalize: bool = True
    trust_remote_code: bool = False
    pooling: str = "mean"          # auto_model only
    max_length: int = 512

    def build(self, device: str, batch_size: int) -> Any:
        """Construct the embedder for this spec (lazy heavy imports)."""
        if self.kind == "auto_model":
            from modules.embedding.parsbert_embedder import ParsBERTEmbedder
            return ParsBERTEmbedder(
                model_name=self.model_name, device=device, batch_size=batch_size,
                pooling=self.pooling, normalize=self.normalize,
                max_length=self.max_length)
        from modules.embedding.sentence_transformer_embedder import (
            SentenceTransformerEmbedder,
        )
        return SentenceTransformerEmbedder(
            model_name=self.model_name, device=device, batch_size=batch_size,
            normalize=self.normalize, query_prefix=self.query_prefix,
            passage_prefix=self.passage_prefix,
            trust_remote_code=self.trust_remote_code, max_length=self.max_length)


@dataclass(frozen=True)
class RerankerSpec:
    """One cross-encoder reranker in the sweep."""

    key: str
    model_name: str
    trust_remote_code: bool = False

    def build(self, device: str) -> Any:
        from modules.retrieval.cross_encoder_reranker import CrossEncoderReranker
        return CrossEncoderReranker(
            model_name=self.model_name, device=device,
            trust_remote_code=self.trust_remote_code)


#: The three confirmed embedding contenders (ordered: cross-family, then the
#: general-vs-domain E5 pair so plots read left→right as a clean ablation).
EMBEDDER_SPECS: tuple[EmbedderSpec, ...] = (
    EmbedderSpec("bge-m3", "BAAI/bge-m3"),
    EmbedderSpec("e5-large", "intfloat/multilingual-e5-large",
                 query_prefix="query: ", passage_prefix="passage: "),
    EmbedderSpec("persian-e5", "safora/persian-e5-large-scientific-retrieval",
                 query_prefix="query: ", passage_prefix="passage: "),
)

#: Optional ParsBERT control — prepend to EMBEDDER_SPECS to include the baseline.
PARSBERT_CONTROL = EmbedderSpec(
    "parsbert", "HooshvareLab/bert-fa-base-uncased", kind="auto_model")

#: The four reranker contenders (jina needs trust_remote_code; minilm is the
#: lightweight English baseline for the cost/quality trade-off story).
RERANKER_SPECS: tuple[RerankerSpec, ...] = (
    RerankerSpec("safora", "safora/reranker-xlm-roberta-large"),
    RerankerSpec("bge-v2-m3", "BAAI/bge-reranker-v2-m3"),
    RerankerSpec("jina-v2", "jinaai/jina-reranker-v2-base-multilingual",
                 trust_remote_code=True),
    RerankerSpec("minilm-l12", "cross-encoder/ms-marco-MiniLM-L12-v2"),
)

EMBEDDER_ORDER: tuple[str, ...] = ("parsbert",) + tuple(s.key for s in EMBEDDER_SPECS)
RERANKER_ORDER: tuple[str, ...] = tuple(s.key for s in RERANKER_SPECS)


# ---------------------------------------------------------------------------
# The sweep
# ---------------------------------------------------------------------------

def _count_tokens_for(model_name: str, trust_remote_code: bool) -> Callable[[str], int]:
    """Build a token counter from a model's own tokenizer (per-model chunking)."""
    from transformers import AutoTokenizer
    tok = AutoTokenizer.from_pretrained(model_name, trust_remote_code=trust_remote_code)

    def count_tokens(text: str) -> int:
        return len(tok.encode(text, add_special_tokens=False))

    return count_tokens


def run_model_sweep(
    *,
    docs_dir: Union[str, Path],
    resolved_path: Union[str, Path] = DEFAULT_RESOLVED,
    results_dir: Union[str, Path] = DEFAULT_RESULTS_DIR,
    work_dir: Union[str, Path] = DEFAULT_WORK_DIR,
    device: str = "cuda",
    batch_size: int = 32,
    embedders: Sequence[EmbedderSpec] = EMBEDDER_SPECS,
    rerankers: Sequence[RerankerSpec] = RERANKER_SPECS,
    cand_pool: int = 40,
    top_k: int = 10,
    rrf_k: int = 60,
    max_chunk_tokens: int = 510,
    verbose: bool = True,
) -> list[dict]:
    """Run the embedding × reranker grid with the architecture locked.

    Each embedding is indexed once (fresh Chroma collection + BM25); each
    reranker is swapped onto the same engine with no re-index.  Reranker models
    are loaded once and cached; embedding models + stores are freed between
    outer iterations to bound VRAM.

    Args:
        docs_dir:       Corpus directory of ``.md`` files.
        resolved_path:  ``resolved_gold.jsonl``.
        results_dir:    Where ``model_<embed>__<rerank>.json`` files go.
        work_dir:       Scratch dir for per-embedding Chroma DB + BM25.
        device:         ``"cuda"`` on Kaggle.
        batch_size:     Embedding batch size.
        embedders:      Embedding specs (outer loop). Prepend ``PARSBERT_CONTROL``
                        to include the baseline.
        rerankers:      Reranker specs (inner loop).
        cand_pool:      Dense/sparse candidate-pool size per engine.
        top_k:          Final cut-off (>= max(ks)).
        rrf_k:          RRF smoothing constant.
        max_chunk_tokens: Passed to the Adaptive chunker (settings.yaml may
                        override via ``chunking.max_chunk_tokens``).
        verbose:        Print live progress (Kaggle hides evaluation.* loggers).

    Returns:
        The list of per-variant result dicts (also written to ``results_dir``).
    """
    from modules.ingestion.ingestion_pipeline import IngestionPipeline
    from modules.chunking.adaptive_hierarchical_chunker import (
        AdaptiveHierarchicalChunker,
    )
    from modules.vector_store.chroma_store import ChromaDBStore
    from pipeline.rag_orchestrator import RAGOrchestrator
    from evaluation.runner import BenchmarkRunner, VariantConfig

    def _say(msg: str, **kw: Any) -> None:
        if verbose:
            print(msg, flush=True, **kw)

    results_dir = Path(results_dir)
    results_dir.mkdir(parents=True, exist_ok=True)
    work_dir = Path(work_dir)

    docs = sorted(Path(docs_dir).glob("*.md")) or sorted(Path(docs_dir).rglob("*.md"))
    if not docs:
        raise FileNotFoundError(f"no .md files found under {docs_dir}")

    sweep_cls = _sweep_retriever_cls()
    reranker_cache: dict[str, Any] = {}

    def _get_reranker(spec: RerankerSpec) -> Any:
        # Cache stores the built reranker, or None if it failed to load — so a
        # model that won't load (e.g. a custom-code reranker incompatible with
        # the installed transformers) is tried ONCE, skipped, and never kills
        # the whole sweep.
        if spec.key not in reranker_cache:
            _say(f"    loading reranker {spec.key} ({spec.model_name})"
                 f"{' [trust_remote_code]' if spec.trust_remote_code else ''} ...")
            t = time.perf_counter()
            try:
                reranker_cache[spec.key] = spec.build(device)
                _say(f"    reranker {spec.key} ready in {time.perf_counter() - t:5.1f}s")
            except Exception as exc:  # noqa: BLE001 — one bad model must not abort all
                logger.warning("reranker %s failed to load — skipping all its "
                               "variants. error=%s", spec.key, exc)
                _say(f"    !! reranker {spec.key} FAILED to load — skipping its "
                     f"variants  ({type(exc).__name__}: {str(exc)[:120]})")
                reranker_cache[spec.key] = None
        return reranker_cache[spec.key]

    all_results: list[dict] = []
    n_total = len(embedders) * len(rerankers)
    done = 0
    t_sweep = time.perf_counter()

    for ei, espec in enumerate(embedders, start=1):
        _say("=" * 72)
        _say(f"[embedding {ei}/{len(embedders)}] {espec.key} ({espec.model_name}) "
             f"— indexing corpus once...")
        t_e = time.perf_counter()

        count_tokens = _count_tokens_for(espec.model_name, espec.trust_remote_code)
        chunker = AdaptiveHierarchicalChunker(
            max_chunk_tokens=max_chunk_tokens, token_estimator=count_tokens)
        embedder = espec.build(device, batch_size)

        persist_dir = str(work_dir / f"model_{espec.key}_db")
        bm25_path = str(work_dir / f"model_{espec.key}_bm25.pkl")
        if os.path.exists(bm25_path):
            os.remove(bm25_path)

        store = ChromaDBStore(
            collection_name=f"model_{espec.key}",
            persist_directory=persist_dir,
            recreate_if_exists=True,
            model_name=espec.model_name,
            token_estimator=count_tokens,
        )
        retriever = sweep_cls(
            embedder=embedder, vector_store=store,
            dense_weight=FIXED_DENSE_WEIGHT, sparse_weight=FIXED_SPARSE_WEIGHT,
            top_k_dense=cand_pool, top_k_sparse=cand_pool, rrf_k=rrf_k,
            bm25_index_path=bm25_path,
        )
        retriever.mode = "hybrid"
        orchestrator = RAGOrchestrator(
            ingestion_pipeline=IngestionPipeline(token_estimator=count_tokens),
            chunker=chunker, embedder=embedder, vector_store=store,
            retriever=retriever, reranker=None,
        )
        orchestrator.index_batch([str(p) for p in docs])
        _say(f"  indexed {store.count()} chunks (dim={embedder.embedding_dim}) "
             f"in {time.perf_counter() - t_e:5.1f}s")
        _say("-" * 72)

        for rspec in rerankers:
            reranker = _get_reranker(rspec)
            if reranker is None:                 # failed to load → skip cleanly
                continue
            orchestrator._reranker = reranker

            label = f"model_{espec.key}__{rspec.key}"
            _say(f"[{done + 1:2d}/{n_total}] {label:34s} ", end="")
            t_v = time.perf_counter()

            config = VariantConfig(
                label=label, chunker=FIXED_CHUNKER, embedder=espec.key,
                retriever="hybrid55", reranker=rspec.key, top_k=top_k, ks=SWEEP_KS,
                notes=(f"embed={espec.model_name} rerank={rspec.model_name} "
                       f"dense_w={FIXED_DENSE_WEIGHT} sparse_w={FIXED_SPARSE_WEIGHT} "
                       f"cand_pool={cand_pool}"),
            )
            result = BenchmarkRunner(
                orchestrator=orchestrator, store=store, config=config,
            ).run(resolved_path=resolved_path, index=False, results_dir=results_dir)
            all_results.append(result)
            done += 1

            o = result["metrics"]["overall"]
            _say(f"done {time.perf_counter() - t_v:5.1f}s | "
                 f"R@5={o['recall_node'][5]:.3f} nDCG@5={o['ndcg'][5]:.3f} "
                 f"MRR={o['mrr']:.3f} P@1={o['precision_chunk'][1]:.3f} "
                 f"warn={result['n_warnings']}")

        # Free this embedding's VRAM before the next outer iteration.
        del orchestrator, retriever, store, embedder, chunker
        gc.collect()
        try:
            import torch
            torch.cuda.empty_cache()
        except Exception:  # noqa: BLE001 — best-effort VRAM release
            pass

    skipped = [k for k, v in reranker_cache.items() if v is None]
    _say("=" * 72)
    _say(f"Model sweep complete — {done}/{n_total} variants in "
         f"{(time.perf_counter() - t_sweep) / 60:.1f} min → {results_dir}")
    if skipped:
        _say(f"skipped rerankers (failed to load): {', '.join(skipped)}")
    return all_results


# ---------------------------------------------------------------------------
# Aggregation
# ---------------------------------------------------------------------------

def aggregate_model_results(results_dir: Union[str, Path] = DEFAULT_RESULTS_DIR,
                            *, pattern: str = "model_*.json",
                            ks: Sequence[int] = SWEEP_KS):
    """Read the base-model sweep result JSONs into one tidy DataFrame.

    One row per (embedding, reranker) with headline metrics flattened to columns.
    Rows are ordered by the canonical embedding/reranker order for clean plots.
    """
    import pandas as pd

    rows: list[dict[str, Any]] = []
    for fp in sorted(Path(results_dir).glob(pattern)):
        data = json.loads(fp.read_text(encoding="utf-8"))
        variant = data.get("variant", {})
        overall = data.get("metrics", {}).get("overall", {})
        row: dict[str, Any] = {
            "file":       fp.name,
            "embedder":   variant.get("embedder", ""),
            "reranker":   variant.get("reranker", ""),
            "n_queries":  overall.get("n_queries"),
            "n_warnings": data.get("n_warnings"),
            "mrr":        overall.get("mrr"),
        }
        for k in ks:
            row[f"recall@{k}"]    = _at_k(overall.get("recall_node"), k)
            row[f"precision@{k}"] = _at_k(overall.get("precision_chunk"), k)
            row[f"ndcg@{k}"]      = _at_k(overall.get("ndcg"), k)
            row[f"hit@{k}"]       = _at_k(overall.get("hit"), k)
        # First-stage (pre-rerank) recall — the reranker's ceiling per embedding.
        fs = data.get("first_stage") or {}
        row["fs_recall@5"]    = _at_k(fs.get("recall_node"), 5)
        row["fs_recall_pool"] = fs.get("recall_node_pool")
        row["pool_size"]      = fs.get("pool_size_mean")
        rows.append(row)

    df = pd.DataFrame(rows)
    if df.empty:
        logger.warning("aggregate_model_results: no files matched %s in %s",
                       pattern, results_dir)
        return df

    emb_order = [e for e in EMBEDDER_ORDER if e in set(df["embedder"])]
    rer_order = [r for r in RERANKER_ORDER if r in set(df["reranker"])]
    df["embedder"] = pd.Categorical(df["embedder"], emb_order, ordered=True)
    df["reranker"] = pd.Categorical(df["reranker"], rer_order, ordered=True)
    df = df.sort_values(["embedder", "reranker"]).reset_index(drop=True)
    return df


def save_model_summary_csv(df, path: Union[str, Path]) -> str:
    """Write the aggregated base-model DataFrame to CSV (UTF-8) and return path."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path, index=False, encoding="utf-8-sig")
    logger.info("Wrote base-model summary CSV → %s", path)
    return str(path)


# ---------------------------------------------------------------------------
# Figures  (English labels — matplotlib renders Persian/RTL poorly)
# ---------------------------------------------------------------------------

def plot_model_heatmap(df, *, metric: str = "ndcg@5",
                       out_path: Optional[Union[str, Path]] = None):
    """Heatmap of one metric over (embedding × reranker) — the best-combo map."""
    import matplotlib.pyplot as plt
    import seaborn as sns

    _setup_style()
    pivot = df.pivot_table(index="embedder", columns="reranker",
                           values=metric, observed=True)
    emb_order = [e for e in EMBEDDER_ORDER if e in pivot.index]
    rer_order = [r for r in RERANKER_ORDER if r in pivot.columns]
    pivot = pivot.reindex(index=emb_order, columns=rer_order)

    fig, ax = plt.subplots(figsize=(1.6 * len(rer_order) + 3, 1.1 * len(emb_order) + 2))
    sns.heatmap(pivot, annot=True, fmt=".3f", cmap="YlGnBu",
                linewidths=0.5, linecolor="white",
                cbar_kws={"label": metric}, ax=ax)
    ax.set_xlabel("reranker")
    ax.set_ylabel("embedding")
    ax.set_title(f"{metric} across embedding × reranker  "
                 f"(Adaptive + Hybrid 0.5/0.5)")
    fig.tight_layout()
    _save(fig, out_path)
    return fig


def plot_embedder_bars(df, *, metric: str = "recall@5",
                       out_path: Optional[Union[str, Path]] = None):
    """Grouped bars: one group per embedding, one bar per reranker."""
    import matplotlib.pyplot as plt
    import seaborn as sns

    _setup_style()
    emb_order = [e for e in EMBEDDER_ORDER if e in set(df["embedder"])]
    rer_order = [r for r in RERANKER_ORDER if r in set(df["reranker"])]

    fig, ax = plt.subplots(figsize=(2.4 * len(emb_order) + 3, 6))
    sns.barplot(data=df, x="embedder", y=metric, hue="reranker",
                order=emb_order, hue_order=rer_order, palette="Set2",
                ax=ax, edgecolor="black", linewidth=0.6)
    _annotate_bars(ax, fontsize=9)
    ax.set_ylim(0, 1.05)
    ax.set_xlabel("embedding model")
    ax.set_ylabel(metric)
    ax.set_title(f"{metric} by embedding × reranker  (Adaptive + Hybrid 0.5/0.5)")
    ax.legend(title="reranker", frameon=True, ncol=2)
    fig.tight_layout()
    _save(fig, out_path)
    return fig


def plot_stage_comparison(df, *, reranker: str = "safora", k: int = 5,
                          out_path: Optional[Union[str, Path]] = None):
    """Division of labour: first-stage pool recall (ceiling) vs final recall@k.

    For each embedding, the left bar is how much of the gold the *first stage*
    pulls into the candidate pool (recall ceiling, reranker-independent) and the
    right bar is what survives to the post-rerank top-k.  A small gap means the
    reranker keeps recall while it adds precision — the design we argued for.
    Requires two-stage runs (``first_stage`` present in the result JSONs).
    """
    import matplotlib.pyplot as plt
    import pandas as pd
    import seaborn as sns

    _setup_style()
    sub = df[(df["reranker"] == reranker) & df["fs_recall_pool"].notna()]
    if sub.empty:
        raise ValueError(
            f"no two-stage rows for reranker={reranker} "
            "(re-run the sweep so results carry a 'first_stage' block)")

    rows: list[dict] = []
    for _, r in sub.iterrows():
        emb = str(r["embedder"])
        rows.append({"embedder": emb, "stage": "first-stage pool (ceiling)",
                     "recall": r["fs_recall_pool"]})
        rows.append({"embedder": emb, "stage": f"final recall@{k}",
                     "recall": r[f"recall@{k}"]})
    long = pd.DataFrame(rows)
    emb_order = [e for e in EMBEDDER_ORDER if e in set(long["embedder"])]

    fig, ax = plt.subplots(figsize=(2.4 * len(emb_order) + 3, 6))
    sns.barplot(data=long, x="embedder", y="recall", hue="stage",
                order=emb_order, palette="Set2", ax=ax,
                edgecolor="black", linewidth=0.6)
    _annotate_bars(ax, fontsize=9)
    ax.set_ylim(0, 1.05)
    ax.set_xlabel("embedding model")
    ax.set_ylabel("recall")
    ax.set_title(f"First-stage ceiling vs final recall@{k}  (reranker:{reranker})")
    ax.legend(title="", frameon=True)
    fig.tight_layout()
    _save(fig, out_path)
    return fig


def make_all_model_figures(df, fig_dir: Union[str, Path],
                           *, fmt: str = "png") -> list[str]:
    """Render and save the base-model defense figure set; return saved paths."""
    import matplotlib.pyplot as plt

    fig_dir = Path(fig_dir)
    fig_dir.mkdir(parents=True, exist_ok=True)
    saved: list[str] = []
    specs = [
        ("model_01_heatmap_ndcg", lambda p: plot_model_heatmap(df, metric="ndcg@5", out_path=p)),
        ("model_02_heatmap_recall", lambda p: plot_model_heatmap(df, metric="recall@5", out_path=p)),
        ("model_03_bars_recall", lambda p: plot_embedder_bars(df, metric="recall@5", out_path=p)),
        ("model_04_bars_ndcg", lambda p: plot_embedder_bars(df, metric="ndcg@5", out_path=p)),
        ("model_05_bars_mrr", lambda p: plot_embedder_bars(df, metric="mrr", out_path=p)),
        ("model_06_stage_comparison", lambda p: plot_stage_comparison(df, out_path=p)),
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
