"""Generation benchmark runner — score one generator variant end-to-end.

Mirrors :class:`evaluation.runner.BenchmarkRunner`, but for the answer-
generation layer.  For each gold question it calls ``orchestrator.ask()``,
collects the streamed answer + its source chunks, parses the ``[i]`` citations
back to the cited chunks' ``covered_node_ids``, builds a
:class:`~evaluation.metrics.generation_metrics.GenSample`, and feeds the batch to
``evaluate_full`` (with an injected judge).  Results — overall + per-category +
negative-honesty + a per-query log — are written to
``evaluation/results/gen_<label>.json``.

The engine (``orchestrator``) and the ``judge`` are dependency-injected, so the
runner constructs no models and is exercised fully offline in tests with a fake
orchestrator and a ``FakeJudge``.  Negatives are scored here (unlike retrieval)
because abstention honesty is the whole point of the negative set.
"""
from __future__ import annotations

import json
import logging
import re
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Optional, Union

from evaluation.judges import BaseJudge
from evaluation.metrics.generation_metrics import (
    GenSample,
    evaluate_full,
    parse_citations,
)

logger = logging.getLogger(__name__)

DEFAULT_RESOLVED = "evaluation/dataset/resolved_gold.jsonl"
DEFAULT_RESULTS_DIR = "evaluation/results"
_CONTEXT_SEP = "\n---\n"


# ---------------------------------------------------------------------------
# Sample building — shared so the batched generation_sweep reuses the exact
# same citation mapping and GenSample shape as the per-question runner.
# ---------------------------------------------------------------------------

def gold_node_ids(record: dict) -> set[str]:
    """Resolved gold ``node_id``s for a record (drops unresolved pairs)."""
    return {p["node_id"] for p in record.get("relevant", []) if p.get("node_id")}


def cited_chunks(answer_text: str, sources: list) -> list[set[str]]:
    """Map an answer's ``[i]`` citations to the cited chunks' node sets.

    ``sources`` must be the chunks the model actually saw, in prompt order, so
    ``[i]`` maps to ``sources[i-1]``.
    """
    cited: list[set[str]] = []
    for i in sorted(parse_citations(answer_text, len(sources))):
        meta = getattr(sources[i - 1], "metadata", None) or {}
        cited.append(set(meta.get("covered_node_ids") or []))
    return cited


def make_gen_sample(record: dict, answer_text: str, sources: list) -> GenSample:
    """Build a :class:`GenSample` from a record and a generated answer.

    ``sources`` are the chunks shown to the model (in order); for the live
    runner that is the retrieved list, for the batched sweep it is the chunks
    that fit the prompt budget.
    """
    category = record.get("category", "")
    is_negative = category == "negative" or not record.get("relevant")
    return GenSample(
        answer=answer_text,
        reference="" if is_negative else record.get("ground_truth_answer", ""),
        question=record.get("question", ""),
        gold_node_ids=gold_node_ids(record),
        cited_chunks=cited_chunks(answer_text, sources),
        context=_CONTEXT_SEP.join((getattr(s, "text", "") or "") for s in sources),
        category=category,
        is_negative=is_negative,
        query_id=record.get("id", ""),
    )


@dataclass
class GenVariantConfig:
    """Knobs + provenance for one generation variant (sweep-friendly)."""

    label: str
    generator: str = ""
    judge: str = ""
    abstention_mode: str = "substring"   # "substring" | "llm_judge"
    top_k: int = 5
    notes: str = ""


@dataclass
class GenerationRunner:
    """Runs one generator variant against the resolved gold set.

    Args:
        orchestrator: A ready ``RAGOrchestrator`` (only ``ask()`` is used).
        judge: The injected :class:`BaseJudge` (default production = local Qwen);
            may be ``None`` when ``run_judge=False`` and
            ``abstention_mode="substring"`` (deterministic-only run).
        config: The :class:`GenVariantConfig`.
        tokenize: Optional Persian word tokeniser for ROUGE-L (hazm in prod).
        normalize: Persian normaliser applied to both sides of the lexical
            comparisons (ROUGE-L + substring abstention) so «ي/ك» and half-space
            variants don't distort them.  When ``None`` it **defaults to the
            canonical** ``PersianNormalizer().normalize`` — the very same single
            ``normalize()`` (hazm with built-in fallback) used by ingestion and
            NodeResolver, so all text normalisation in the system stays
            consistent.  Pass ``pipeline.normalize_text`` to reuse the exact
            ingestion instance.
        run_judge: When False, skip the LLM-scored metrics (faithfulness /
            correctness / answer-relevance) — useful for a quick deterministic
            pass.
    """

    orchestrator: Any
    judge: Optional[BaseJudge]
    config: GenVariantConfig
    tokenize: Optional[Callable[[str], list[str]]] = None
    normalize: Optional[Callable[[str], str]] = None
    run_judge: bool = True

    # -- gold loading ---------------------------------------------------

    @staticmethod
    def _load_records(resolved_path: Union[str, Path]) -> list[dict]:
        text = Path(resolved_path).read_text(encoding="utf-8")
        return [json.loads(line) for line in text.splitlines() if line.strip()]

    @staticmethod
    def _gold_ids(record: dict) -> set[str]:
        return {p["node_id"] for p in record.get("relevant", []) if p.get("node_id")}

    # -- one question ---------------------------------------------------

    def _answer(self, question: str):
        """Run the engine and return ``(answer_text, sources)``."""
        result = self.orchestrator.ask(question, top_k=self.config.top_k)
        answer_text = "".join(result.stream)          # drain the token stream
        sources = list(result.sources or [])
        return answer_text, sources

    def _build_sample(self, record: dict) -> GenSample:
        answer_text, sources = self._answer(record.get("question", ""))
        return make_gen_sample(record, answer_text, sources)

    # -- main loop ------------------------------------------------------

    def run(
        self,
        resolved_path: Union[str, Path] = DEFAULT_RESOLVED,
        *,
        results_dir: Union[str, Path] = DEFAULT_RESULTS_DIR,
        limit: Optional[int] = None,
        write: bool = True,
    ) -> dict:
        """Generate, score, and (optionally) write the result file.

        Args:
            resolved_path: ``resolved_gold.jsonl`` (gold + node_ids).
            results_dir:   Where to write ``gen_<label>.json``.
            limit:         Score only the first N records (smoke runs).
            write:         When False, return the result without writing.
        """
        records = self._load_records(resolved_path)
        if limit is not None:
            records = records[:limit]

        samples = [self._build_sample(r) for r in records]
        n_negative = sum(1 for s in samples if s.is_negative)

        metrics = evaluate_full(
            samples,
            self.judge,
            abstention_mode=self.config.abstention_mode,
            tokenize=self.tokenize,
            normalize=self._resolve_normalizer(),
            run_judge=self.run_judge,
        )
        result = {
            "variant": asdict(self.config),
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "dataset": str(resolved_path),
            "judge": getattr(self.judge, "name", None),
            "run_judge": self.run_judge,
            "n_records": len(records),
            "n_positive": len(samples) - n_negative,
            "n_negative": n_negative,
            "metrics": metrics,
        }

        if write:
            out_path = Path(results_dir) / f"gen_{self._slug(self.config.label)}.json"
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(
                json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
            logger.info("Wrote generation results to %s", out_path)
            result["_path"] = str(out_path)
        return result

    def _resolve_normalizer(self) -> Callable[[str], str]:
        """The injected normaliser, or the canonical PersianNormalizer default.

        Defaulting here (not in the pure metrics module) keeps the metrics
        dependency-free while guaranteeing that a real run always normalises
        with the same single ``normalize()`` used across the system — never a
        silent no-op.  hazm is imported lazily so importing this module stays
        cheap; tests inject an explicit normaliser to avoid the dependency.
        """
        if self.normalize is not None:
            return self.normalize
        from modules.preprocessing.persian_normalizer import PersianNormalizer
        return PersianNormalizer().normalize

    @staticmethod
    def _slug(label: str) -> str:
        slug = re.sub(r"[^0-9A-Za-z._-]+", "_", label.strip())
        return slug.strip("_") or "variant"
