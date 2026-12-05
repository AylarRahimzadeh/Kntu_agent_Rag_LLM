"""Build a local Phase-3 index from the frozen chunks.jsonl.

This is the verification harness for ``POST /chunks``: it uses the exact same
``Phase3Indexer``/``ChromaDBStore``/``HybridRetriever`` code path, but with a
local embedder.  The production index is built on the GPU engine with
BGE-M3; this local index is only for acceptance tests on the laptop.

Examples
--------
    python phase3_build_index.py --embedder chroma
    python phase3_build_index.py --embedder sentence --model BAAI/bge-m3

The default ``chroma`` embedder is ChromaDB's bundled ONNX all-MiniLM-L6-v2
(no torch); it is deliberately lightweight and not a production model.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ENGINE_ROOT = HERE.parent / "Agentic-RAG-Edu-main"
DEFAULT_CHUNKS = HERE / "knowledge" / "chunks.jsonl"
DEFAULT_WORK = HERE / "knowledge" / "phase3_index"

# Engine modules resolve config/settings.yaml relative to the process cwd.
os.chdir(ENGINE_ROOT)
sys.path.insert(0, str(ENGINE_ROOT))

from core.interfaces.base_embedder import BaseEmbedder  # noqa: E402
from modules.preprocessing.persian_normalizer import PersianNormalizer  # noqa: E402
from modules.retrieval.hybrid_retriever import HybridRetriever  # noqa: E402
from modules.vector_store.chroma_store import ChromaDBStore  # noqa: E402
from serving.phase3_indexer import Phase3Indexer  # noqa: E402


class ChromaDefaultEmbedder(BaseEmbedder):
    """Thin BaseEmbedder wrapper around ChromaDB's bundled ONNX model."""

    def __init__(self) -> None:
        from chromadb.utils.embedding_functions import DefaultEmbeddingFunction

        self._fn = DefaultEmbeddingFunction()
        self._dim: int | None = None

    def embed_batch(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.empty((0, self.embedding_dim), dtype=np.float32)
        vectors = self._fn(texts)
        array = np.asarray(vectors, dtype=np.float32)
        if array.ndim == 1:
            array = array.reshape(1, -1)
        self._dim = int(array.shape[1])
        return array

    def embed(self, text: str) -> np.ndarray:
        return self.embed_batch([text])[0]

    @property
    def embedding_dim(self) -> int:
        if self._dim is None:
            self._dim = int(self.embed_batch(["dimension probe"]).shape[1])
        return self._dim

    @property
    def model_name(self) -> str:
        return "chromadb-default/all-MiniLM-L6-v2"


def _build_embedder(args: argparse.Namespace) -> BaseEmbedder:
    if args.embedder == "chroma":
        return ChromaDefaultEmbedder()
    from modules.embedding.sentence_transformer_embedder import (
        SentenceTransformerEmbedder,
    )

    return SentenceTransformerEmbedder(
        args.model,
        device=args.device,
        batch_size=args.batch_size,
        max_length=args.max_length,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--chunks", default=str(DEFAULT_CHUNKS))
    parser.add_argument("--work-dir", default=str(DEFAULT_WORK))
    parser.add_argument("--collection", default="persian_rag__phase3_local")
    parser.add_argument("--embedder", choices=("chroma", "sentence"), default="chroma")
    parser.add_argument("--model", default="BAAI/bge-m3")
    parser.add_argument("--device", default="cpu")
    parser.add_argument("--batch-size", type=int, default=32)
    parser.add_argument("--max-length", type=int, default=512)
    parser.add_argument("--build-id", default="phase3-v1")
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--no-recreate", action="store_true")
    args = parser.parse_args()

    work_dir = Path(args.work_dir)
    work_dir.mkdir(parents=True, exist_ok=True)
    records = Phase3Indexer.load_records(args.chunks)
    if args.limit:
        records = records[: args.limit]

    embedder = _build_embedder(args)
    store = ChromaDBStore(
        collection_name=args.collection,
        persist_directory=str(work_dir / "chroma_db"),
        distance_metric="cosine",
        recreate_if_exists=not args.no_recreate,
        model_name=embedder.model_name,
        token_estimator=lambda text: max(1, len(text) // 4),
    )
    retriever = HybridRetriever(
        embedder=embedder,
        vector_store=store,
        dense_weight=0.5,
        sparse_weight=0.5,
        top_k_dense=max(40, args.batch_size * 2),
        top_k_sparse=max(40, args.batch_size * 2),
        rrf_k=60,
        bm25_index_path=str(work_dir / "bm25_index.pkl"),
    )
    indexer = Phase3Indexer(
        store,
        retriever,
        embedder,
        batch_size=args.batch_size,
        normalize_text=PersianNormalizer().normalize,
    )
    result = indexer.index_records(
        records,
        build_id=args.build_id,
        replace_all=False,
    )
    result.update(
        {
            "records_in_file": len(records),
            "embedder": embedder.model_name,
            "embedding_dim": embedder.embedding_dim,
            "collection": args.collection,
            "work_dir": str(work_dir),
            "unique_chunk_ids": len({r["chunk_id"] for r in records}),
        }
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
