"""Model registry — the single, code-side source of truth for available models.

Decision (locked): a model's *intrinsic* parameters (the E5 ``query:`` /
``passage:`` prefixes, ParsBERT's mean pooling, dimension, trust_remote_code)
are fixed properties of the model and live HERE, in code — never entered by the
admin. The web-app admin only picks a model id and tunes safe operational knobs
(top_k, weights, rerank on/off). This mirrors
``evaluation/model_sweep.py::EMBEDDER_SPECS`` (the benchmark-side registry); both
should stay in sync. Adding a model = appending one entry (the "lightbulb"
contract) — pooling/dim are auto-handled by SentenceTransformer.

Each spec knows how to BUILD its concrete component via dependency-injected
heavy imports, so importing this module stays light.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict


@dataclass(frozen=True)
class EmbedderSpec:
    """One embedding model.

    ``kind`` selects the concrete embedder class:
      * ``"sentence_transformer"`` → :class:`SentenceTransformerEmbedder`
        (auto pooling/dim; ``query_prefix`` / ``passage_prefix`` for E5);
      * ``"auto_model"`` → :class:`ParsBERTEmbedder` (BERT mean/CLS pooling).
    """

    key: str
    model_name: str
    label: str
    dim: int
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
                max_length=self.max_length,
            )
        from modules.embedding.sentence_transformer_embedder import (
            SentenceTransformerEmbedder,
        )
        return SentenceTransformerEmbedder(
            model_name=self.model_name, device=device, batch_size=batch_size,
            normalize=self.normalize, query_prefix=self.query_prefix,
            passage_prefix=self.passage_prefix,
            trust_remote_code=self.trust_remote_code, max_length=self.max_length,
        )


@dataclass(frozen=True)
class RerankerSpec:
    """One cross-encoder reranker.

    ``score_type`` declares the scale of the model's raw output so the serving
    layer can map it to the [0, 1] the source-card bar expects:
      * ``"prob"``  — already a sigmoid relevance probability in [0, 1]
        (num_labels=1 models like safora / bge-reranker-v2-m3);
      * ``"logit"`` — a raw logit (ms-marco cross-encoders) → needs sigmoid.
    """

    key: str
    model_name: str
    label: str
    trust_remote_code: bool = False
    score_type: str = "prob"

    def build(self, device: str) -> Any:
        from modules.retrieval.cross_encoder_reranker import CrossEncoderReranker
        return CrossEncoderReranker(
            model_name=self.model_name, device=device,
            trust_remote_code=self.trust_remote_code,
        )


# --- Embedding models (keyed by HF id) ------------------------------------
EMBEDDERS: Dict[str, EmbedderSpec] = {
    s.model_name: s for s in (
        EmbedderSpec(
            "parsbert", "HooshvareLab/bert-fa-base-uncased",
            "ParsBERT (bert-fa-base)", dim=768, kind="auto_model"),
        EmbedderSpec(
            # bge-m3 natively supports 8192 tokens — let the embedder use the
            # full context so the admin can opt into larger chunks if desired
            # (others are 512-token models → keep the default).
            "bge-m3", "BAAI/bge-m3", "BGE-M3 (چندزبانه)", dim=1024,
            max_length=8192),
        EmbedderSpec(
            "e5-large", "intfloat/multilingual-e5-large",
            "Multilingual E5-Large", dim=1024,
            query_prefix="query: ", passage_prefix="passage: "),
        EmbedderSpec(
            "persian-e5", "safora/persian-e5-large-scientific-retrieval",
            "Persian-E5 (علمی)", dim=1024,
            query_prefix="query: ", passage_prefix="passage: "),
    )
}

# --- Reranker models (keyed by HF id) -------------------------------------
RERANKERS: Dict[str, RerankerSpec] = {
    s.model_name: s for s in (
        RerankerSpec(
            "safora", "safora/reranker-xlm-roberta-large",
            "SaforA XLM-R Large (فارسی)"),
        RerankerSpec(
            "bge-v2-m3", "BAAI/bge-reranker-v2-m3", "BGE Reranker v2-m3"),
        # NOTE: the canonical HF id used by the engine sweep is the no-dash
        # form below; the web app's static mirror uses the equivalent
        # "ms-marco-MiniLM-L-12-v2". minilm is the lightweight multilingual
        # baseline (weak on Persian — kept for the cost/quality story).
        RerankerSpec(
            "minilm-l12", "cross-encoder/ms-marco-MiniLM-L12-v2",
            "MiniLM-L12 (چندزبانه سبک)", score_type="logit"),
    )
}


def models_payload() -> Dict[str, Any]:
    """Registry as the GET /models response (what the admin pickers consume)."""
    return {
        "embedding": {
            m: {"label": s.label, "dim": s.dim, "kind": s.kind,
                "max_tokens": s.max_length}
            for m, s in EMBEDDERS.items()
        },
        "reranker": {
            m: {"label": s.label} for m, s in RERANKERS.items()
        },
    }
