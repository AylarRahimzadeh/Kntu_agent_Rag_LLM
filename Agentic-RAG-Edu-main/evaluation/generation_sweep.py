"""Phase 2 — generation benchmark sweep (open-weight local models via vLLM).

With the retrieval architecture locked from Phase 1 (Adaptive chunker + Hybrid
0.5/0.5 + ``bge-reranker-v2-m3``), this sweep holds retrieval fixed and varies
only the **answer generator**, scoring five open-weight Persian-capable models
with an OpenAI ``gpt-4o`` judge:

* Qwen3.6-27B  (thinking on/off)     — AWQ
* Aya-Expanse-32B                    — GPTQ   (CC-BY-NC: research use only)
* Gemma-4-12B  (thinking on/off)     — QAT w4a16 (or fp16 fallback on T4)
* Qwen3.5-9B   (thinking on/off)     — fp16
* Dorna2-Llama3.1-8B                 — fp16

Thinking-capable models contribute **two** variants (on/off); the others one —
eight variants total.

Critical VRAM choreography (two phases)
---------------------------------------
The retrieval models (embedder + cross-encoder) and a 27B/32B vLLM engine cannot
coexist in 32 GB.  So the sweep is split:

1. :func:`retrieve_contexts` runs the fixed engine over every question **once**
   and returns a ``{query_id: chunks}`` cache.  Retrieval is generator-
   independent, so this happens a single time for all eight variants.
2. The caller **frees the retrieval engine** (``del`` + ``empty_cache``).
3. :func:`run_generation_sweep` takes the cached contexts (no GPU retrieval
   models alive) and loads the vLLM generators one at a time, freeing each
   before the next.

Heavy imports (vLLM, the engine) are lazy so importing this module for
aggregation/plotting stays light.

Notebook usage (Kaggle)::

    from evaluation.generation_sweep import (
        retrieve_contexts, run_generation_sweep,
        aggregate_generation_results, make_all_generation_figures)
    from evaluation.judges import APIJudge

    # 1. retrieve once with the winning engine, then FREE it
    contexts = retrieve_contexts(orchestrator, resolved_path, top_k=5)
    del orchestrator, retriever, reranker, embedder, store; gc.collect()
    import torch; torch.cuda.empty_cache()

    # 2. generation sweep (judge = gpt-4o)
    run_generation_sweep(
        contexts, resolved_path,
        judge=APIJudge(model="gpt-4o"),
        results_dir="/kaggle/working/project/evaluation/results")

    df = aggregate_generation_results(".../results")
    make_all_generation_figures(df, ".../results/figures")
"""
from __future__ import annotations

import gc
import json
import logging
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Callable, Optional, Sequence, Union

from evaluation.generation_runner import make_gen_sample
from evaluation.metrics.generation_metrics import evaluate_full
from evaluation.sweep import (
    DEFAULT_RESOLVED,
    DEFAULT_RESULTS_DIR,
    _annotate_bars,
    _save,
    _setup_style,
)

logger = logging.getLogger(__name__)

# Locked retrieval architecture (provenance only — the engine is injected).
FIXED_RETRIEVAL = "adaptive + hybrid55 + bge-reranker-v2-m3"


# ---------------------------------------------------------------------------
# Model specs  (add a model = append one entry — the "lightbulb" contract)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class GenModelSpec:
    """One generator model in the sweep.

    ``model_name`` is the HF repo actually loaded — a pre-quantised repo for the
    heavy models (T4 has no FP8, so AWQ/GPTQ/compressed-tensors are used).  A
    thinking-capable model is run twice (on/off); ``off_kwargs``/``on_kwargs``
    are the chat-template flags for each (empty dict = don't pass any flag).
    """

    key: str
    model_name: str
    # vllm backend: awq | gptq | gptq_marlin | compressed-tensors | None
    # hf backend:   bnb-4bit | bnb-8bit | None
    quantization: Optional[str] = None
    trust_remote_code: bool = False
    supports_thinking: bool = False
    max_model_len: int = 8192
    dtype: str = "float16"                     # Turing T4: no fast bf16
    off_kwargs: dict = field(default_factory=lambda: {"enable_thinking": False})
    on_kwargs: dict = field(default_factory=lambda: {"enable_thinking": True})
    off_max_tokens: int = 512
    on_max_tokens: int = 2048                  # thinking needs headroom
    license_note: str = ""
    notes: str = ""
    backend: str = "vllm"           # "vllm" | "hf"  — selects the inference engine

    def thinking_modes(self) -> tuple[bool, ...]:
        return (False, True) if self.supports_thinking else (False,)

    def label(self, thinking: bool) -> str:
        if not self.supports_thinking:
            return self.key
        return f"{self.key}__think{'on' if thinking else 'off'}"

    def build(
        self,
        thinking: bool,
        *,
        tensor_parallel_size: int = 2,
        gpu_memory_utilization: float = 0.90,
        temperature: float = 0.0,
        prompt_builder: Any = None,
    ) -> Any:
        """Construct the generator for this (spec, thinking) variant.

        ``backend="vllm"`` (default) → :class:`VLLMGenerator` — fast batched
        inference via vLLM; requires the model to be compatible with the T4's
        TRITON_ATTN backend.

        ``backend="hf"`` → :class:`LocalHuggingFaceGenerator` — sequential
        HuggingFace inference; slower but works for any transformers-compatible
        model (e.g. Gemma 4 whose global head_dim=512 exceeds T4's 64 KB shared
        memory limit under TRITON_ATTN).
        """
        if self.backend == "hf":
            from modules.generation.local_hf_generator import (
                LocalHuggingFaceGenerator,
            )
            hf_kwargs = self.on_kwargs if thinking else self.off_kwargs
            # Non-thinking models never get a thinking flag (mirror vLLM path).
            if not self.supports_thinking:
                hf_kwargs = {}
            return LocalHuggingFaceGenerator(
                model=self.model_name,
                dtype=self.dtype,
                quantization=self.quantization,   # "bnb-4bit"/"bnb-8bit"/None
                max_model_len=self.max_model_len,
                max_tokens=self.on_max_tokens if thinking else self.off_max_tokens,
                temperature=temperature,
                trust_remote_code=self.trust_remote_code,
                chat_template_kwargs=dict(hf_kwargs),
                prompt_builder=prompt_builder,
                name=self.label(thinking),
            )

        from modules.generation.vllm_generator import VLLMGenerator

        kwargs = self.on_kwargs if thinking else self.off_kwargs
        # Non-thinking models: never pass a thinking flag.
        if not self.supports_thinking:
            kwargs = {}
        return VLLMGenerator(
            model=self.model_name,
            quantization=self.quantization,
            tensor_parallel_size=tensor_parallel_size,
            dtype=self.dtype,
            max_model_len=self.max_model_len,
            gpu_memory_utilization=gpu_memory_utilization,
            trust_remote_code=self.trust_remote_code,
            temperature=temperature,
            max_tokens=self.on_max_tokens if thinking else self.off_max_tokens,
            enable_thinking=thinking,
            chat_template_kwargs=dict(kwargs),
            prompt_builder=prompt_builder,
            name=self.label(thinking),
        )


#: The five confirmed generation contenders with T4-feasible weights.
#: NOTE the heavy quantised repos were chosen for vLLM+T4; if a kernel is
#: unavailable on Turing, swap the repo/quantization here only — no code change.
GEN_MODEL_SPECS: tuple[GenModelSpec, ...] = (
    GenModelSpec(
        "qwen3.6-27b", "QuantTrio/Qwen3.6-27B-AWQ",
        quantization="awq", trust_remote_code=False, supports_thinking=True,
        notes="TRC off: vLLM has native Qwen3 arch; the repo's remote code "
              "imports the removed FLAX_WEIGHTS_NAME. alt: Qwen/Qwen3.6-27B-AWQ-INT4"),
    GenModelSpec(
        "aya-expanse-32b", "kevinbazira/aya-expanse-32b-gptq-4bit",
        quantization="gptq_marlin", supports_thinking=False,
        license_note="CC-BY-NC — research/thesis use only, not for production",
        notes="gptq_marlin: the plain gptq 4-bit kernel is flagged buggy by vLLM; "
              "marlin is correct + faster (vLLM auto-detected it as available)"),
    GenModelSpec(
        "aya-expanse-8b", "kevinbazira/aya-expanse-8b-gptq-4bit",
        quantization="gptq_marlin", supports_thinking=False,
        license_note="CC-BY-NC — research/thesis use only, not for production",
        notes="same pattern as 32b: gptq_marlin avoids plain-gptq kernel bug"),
    GenModelSpec(
        "gemma-4-12b", "google/gemma-4-12B-it-qat-w4a16-ct",
        quantization="compressed-tensors", supports_thinking=True,
        notes="if w4a16 needs Ampere (Marlin) and fails on T4, fall back to "
              "model='google/gemma-4-12B-it', quantization=None (fp16 fits 2xT4)"),
    GenModelSpec(
        "qwen3.5-9b", "Qwen/Qwen3.5-9B",
        quantization=None, trust_remote_code=False, supports_thinking=True,
        notes="TRC off: vLLM native arch. fp16 ~18GB across 2xT4"),
    GenModelSpec(
        "dorna2-8b", "PartAI/Dorna2-Llama3.1-8B-Instruct",
        quantization=None, supports_thinking=False,
        notes="Persian-tuned Llama-3.1-8B; fp16 ~16GB across 2xT4"),
)

#: Canonical plotting order (best→lightest), keyed by the per-variant label.
GEN_ORDER: tuple[str, ...] = (
    "qwen3.6-27b__thinkoff", "qwen3.6-27b__thinkon",
    "aya-expanse-32b", "aya-expanse-8b",
    "gemma-4-12b__thinkoff", "gemma-4-12b__thinkon",
    "qwen3.5-9b__thinkoff", "qwen3.5-9b__thinkon",
    "dorna2-8b",
)


# ---------------------------------------------------------------------------
# Records + retrieval cache
# ---------------------------------------------------------------------------

def _load_records(resolved_path: Union[str, Path]) -> list[dict]:
    text = Path(resolved_path).read_text(encoding="utf-8")
    return [json.loads(line) for line in text.splitlines() if line.strip()]


def _resolve_records(
    records_or_path: Union[str, Path, list[dict]]
) -> list[dict]:
    if isinstance(records_or_path, (str, Path)):
        return _load_records(records_or_path)
    return list(records_or_path)


def _resolve_normalizer(
    normalize: Optional[Callable[[str], str]]
) -> Callable[[str], str]:
    """Injected normaliser, or the canonical PersianNormalizer (hazm, lazy)."""
    if normalize is not None:
        return normalize
    from modules.preprocessing.persian_normalizer import PersianNormalizer
    return PersianNormalizer().normalize


def retrieve_contexts(
    orchestrator: Any,
    records_or_path: Union[str, Path, list[dict]] = DEFAULT_RESOLVED,
    *,
    top_k: int = 5,
    verbose: bool = True,
) -> dict[str, list]:
    """Retrieve the fixed-engine context chunks for every question, ONCE.

    Run this with the winning retrieval engine alive, then free that engine's
    GPU models before calling :func:`run_generation_sweep` — the generation
    models need the full 32 GB.

    Args:
        orchestrator: A ready ``RAGOrchestrator`` with the locked retrieval
            stack (only ``search`` is used).
        records_or_path: ``resolved_gold.jsonl`` path or pre-loaded records.
        top_k: Chunks per question (the generator's source list).
        verbose: Print progress.

    Returns:
        ``{query_id: [Chunk, ...]}`` — the post-rerank top_k per question.
    """
    records = _resolve_records(records_or_path)
    contexts: dict[str, list] = {}
    t0 = time.perf_counter()
    for i, rec in enumerate(records, start=1):
        qid = rec.get("id", f"q{i}")
        contexts[qid] = orchestrator.search(rec.get("question", ""), top_k=top_k)
        if verbose and (i % 10 == 0 or i == len(records)):
            print(f"  retrieved {i}/{len(records)} "
                  f"({time.perf_counter() - t0:4.1f}s)", flush=True)
    return contexts


def save_contexts(contexts: dict[str, list], path: Union[str, Path]) -> str:
    """Serialise the retrieval cache to JSON (text + breadcrumb + node ids only).

    Lets the retrieval and generation phases run in **separate Kaggle sessions** —
    avoiding both the VRAM clash (retrieval models vs a 27B engine) and the
    library-version clash (sentence-transformers vs the vLLM-pinned transformers).
    Retrieve once, save, then load in a fresh vLLM session.
    """
    out: dict[str, list[dict]] = {}
    for qid, chunks in contexts.items():
        out[qid] = [{
            "text": getattr(c, "text", "") or "",
            "hierarchy_path": getattr(c, "hierarchy_path", "") or "",
            "covered_node_ids": list(
                (getattr(c, "metadata", {}) or {}).get("covered_node_ids") or []),
        } for c in chunks]
    Path(path).write_text(json.dumps(out, ensure_ascii=False, indent=2),
                          encoding="utf-8")
    logger.info("Wrote %d contexts → %s", len(out), path)
    return str(path)


def load_contexts(path: Union[str, Path]) -> dict[str, list]:
    """Load contexts saved by :func:`save_contexts` as lightweight chunk objects.

    The returned objects expose exactly the ``.text`` / ``.hierarchy_path`` /
    ``.metadata['covered_node_ids']`` the prompt builder and scorer read.
    """
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    return {
        qid: [SimpleNamespace(
            text=c["text"], hierarchy_path=c["hierarchy_path"],
            metadata={"covered_node_ids": c["covered_node_ids"]})
            for c in chunks]
        for qid, chunks in raw.items()
    }


# ---------------------------------------------------------------------------
# The sweep
# ---------------------------------------------------------------------------

def run_generation_sweep(
    contexts: dict[str, list],
    records_or_path: Union[str, Path, list[dict]] = DEFAULT_RESOLVED,
    *,
    judge: Any,
    results_dir: Union[str, Path] = DEFAULT_RESULTS_DIR,
    specs: Sequence[GenModelSpec] = GEN_MODEL_SPECS,
    tensor_parallel_size: int = 2,
    gpu_memory_utilization: float = 0.90,
    top_k: int = 5,
    run_judge: bool = True,
    abstention_mode: str = "substring",
    tokenize: Optional[Callable[[str], list[str]]] = None,
    normalize: Optional[Callable[[str], str]] = None,
    prompt_builder: Any = None,
    limit: Optional[int] = None,
    verbose: bool = True,
) -> list[dict]:
    """Score each generator variant over the cached contexts; write result JSONs.

    Outer loop = model (one vLLM load each, freed after); inner loop = thinking
    mode.  Each variant batch-generates all answers, strips thinking, scores with
    the injected judge, and writes ``gen_<label>.json``.  A model that fails to
    load is logged and skipped — one bad model never aborts the sweep.

    Args:
        contexts:    ``{query_id: chunks}`` from :func:`retrieve_contexts`.
        records_or_path: gold records (must align with ``contexts`` ids).
        judge:       The scoring judge (``APIJudge(model="gpt-4o")`` here).
        results_dir: Where ``gen_<label>.json`` files go.
        specs:       Model specs (outer loop).
        tensor_parallel_size: vLLM TP degree (2 for 2×T4).
        gpu_memory_utilization: vLLM VRAM fraction.
        top_k:       Provenance only (contexts already truncated to top_k).
        run_judge:   When False, only deterministic metrics (citation/ROUGE).
        abstention_mode: ``"substring"`` | ``"llm_judge"``.
        tokenize:    Persian word tokeniser for ROUGE-L (hazm in prod).
        normalize:   Persian normaliser; defaults to the canonical one.
        prompt_builder: Optional shared :class:`CitationPromptBuilder`.
        limit:       Score only the first N questions — a fast smoke run to
            verify a backend/format fix before committing to the full set.
        verbose:     Print live progress.

    Returns:
        The per-variant result dicts (also written to ``results_dir``).
    """
    def _say(msg: str, **kw: Any) -> None:
        if verbose:
            print(msg, flush=True, **kw)

    records = _resolve_records(records_or_path)
    if limit is not None:
        records = records[:limit]
    results_dir = Path(results_dir)
    results_dir.mkdir(parents=True, exist_ok=True)
    norm = _resolve_normalizer(normalize)

    items = [(r.get("question", ""), contexts.get(r.get("id", ""), []))
             for r in records]

    import traceback as _tb

    n_total = sum(len(s.thinking_modes()) for s in specs)
    all_results: list[dict] = []
    skipped: list[dict] = []          # structured: label, model, error_type, error, traceback
    done = 0
    t_sweep = time.perf_counter()

    def _free_gpu(gen: Any) -> None:
        """Best-effort release of a (possibly half-built) engine's VRAM."""
        try:
            if gen is not None:
                gen.close()
        except Exception:  # noqa: BLE001
            pass
        gc.collect()
        try:
            import torch
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
        except Exception:  # noqa: BLE001
            pass

    for spec in specs:
        for thinking in spec.thinking_modes():
            label = spec.label(thinking)
            _say("=" * 72)
            _say(f"[{done + 1}/{n_total}] {label} "
                 f"({spec.model_name}, quant={spec.quantization}, "
                 f"thinking={'on' if thinking else 'off'}) — loading...")
            t_v = time.perf_counter()

            gen = None  # so the except/cleanup can reference it even if build() raised
            try:
                gen = spec.build(
                    thinking,
                    tensor_parallel_size=tensor_parallel_size,
                    gpu_memory_utilization=gpu_memory_utilization,
                    prompt_builder=prompt_builder,
                )
                gen_results = gen.generate_batch(items)
                # Scoring (incl. the LLM judge) is INSIDE the resilient block, so a
                # judge timeout/network blip skips just this variant — never the sweep.
                samples = [
                    make_gen_sample(rec, gr.answer, gr.sources_shown)
                    for rec, gr in zip(records, gen_results)
                ]
                metrics = evaluate_full(
                    samples, judge,
                    abstention_mode=abstention_mode,
                    tokenize=tokenize, normalize=norm, run_judge=run_judge,
                )
                n_negative = sum(1 for s in samples if s.is_negative)
                result = {
                    "variant": {
                        "label": label, "key": spec.key, "model": spec.model_name,
                        "thinking": thinking, "quantization": spec.quantization,
                        "retrieval": FIXED_RETRIEVAL, "top_k": top_k,
                        "license_note": spec.license_note, "notes": spec.notes,
                    },
                    "generated_at": datetime.now(timezone.utc).isoformat(),
                    "dataset": str(records_or_path)
                    if isinstance(records_or_path, (str, Path)) else "<records>",
                    "judge": getattr(judge, "name", None),
                    "run_judge": run_judge,
                    "n_records": len(records),
                    "n_positive": len(samples) - n_negative,
                    "n_negative": n_negative,
                    "metrics": metrics,
                    "generation": _generation_stats(gen_results, t_v),
                    # First few raw outputs → lets us verify on Kaggle that
                    # enable_thinking actually fired and split_thinking cleaved
                    # the model's real delimiters (also nice qualitative thesis
                    # examples). thinking_chars==0 on a thinkon variant = a leak.
                    "debug_samples": _debug_samples(items, gen_results),
                }
                _write(result, results_dir, label)
                all_results.append(result)
                done += 1

                o = metrics["overall"]
                neg = metrics.get("negatives", {})
                _say(f"    done {time.perf_counter() - t_v:5.1f}s | "
                     f"faith={o.get('faithfulness', float('nan')):.2f} "
                     f"cite_f1={o.get('citation_f1', float('nan')):.2f} "
                     f"correct={o.get('correctness', float('nan')):.2f} "
                     f"abst={neg.get('abstention_rate', float('nan')):.2f} | "
                     f"out_tok={result['generation']['mean_output_tokens']}")
            except Exception as exc:  # noqa: BLE001 — one bad model must NEVER abort the sweep
                tb = _tb.format_exc()
                logger.warning("variant %s FAILED — skipping.\n%s", label, tb)
                skipped.append({
                    "label": label, "key": spec.key, "model": spec.model_name,
                    "quantization": spec.quantization, "thinking": thinking,
                    "error_type": type(exc).__name__,
                    "error": str(exc)[:500],
                    "traceback": tb[-4000:],   # tail of the traceback for tracking
                })
                _say(f"    !! {label} FAILED — skipped  "
                     f"({type(exc).__name__}: {str(exc)[:160]})")
                # persist the skip report after every failure so it survives a
                # later hard crash / session loss → fully trackable.
                _write_skip_report(skipped, results_dir)
            finally:
                _free_gpu(gen)

    _say("=" * 72)
    _say(f"Generation sweep complete — {done}/{n_total} variants in "
         f"{(time.perf_counter() - t_sweep) / 60:.1f} min → {results_dir}")
    if skipped:
        _write_skip_report(skipped, results_dir)
        _say(f"skipped generators: {', '.join(s['label'] for s in skipped)}")
        _say(f"  → reasons in {Path(results_dir) / 'gen_skipped.json'}")
    return all_results


def _write_skip_report(skipped: list[dict], results_dir: Union[str, Path]) -> None:
    """Persist the list of failed variants + their tracebacks (trackable)."""
    path = Path(results_dir) / "gen_skipped.json"
    try:
        path.write_text(json.dumps(skipped, ensure_ascii=False, indent=2),
                        encoding="utf-8")
    except Exception as exc:  # noqa: BLE001
        logger.warning("could not write skip report: %s", exc)


def _generation_stats(gen_results: list, t_start: float) -> dict:
    """Cost/latency summary for one variant (means over all items)."""
    n = len(gen_results) or 1
    out_tokens = [g.output_tokens for g in gen_results if g.output_tokens is not None]
    return {
        "n": len(gen_results),
        "mean_thinking_chars": round(sum(g.thinking_chars for g in gen_results) / n, 1),
        "mean_answer_chars": round(sum(len(g.answer) for g in gen_results) / n, 1),
        "mean_output_tokens": round(sum(out_tokens) / len(out_tokens), 1)
        if out_tokens else None,
        "wall_time_s": round(time.perf_counter() - t_start, 1),
    }


#: How many (raw, thinking, answer) examples to embed in each result file.
_N_DEBUG_SAMPLES = 3


def _debug_samples(
    items: Sequence, gen_results: Sequence, n: int = _N_DEBUG_SAMPLES
) -> list[dict]:
    """Capture the first ``n`` raw outputs so the model's actual thinking format
    is inspectable from the result file.

    Without this the raw text is discarded and one cannot verify *empirically*
    that ``enable_thinking`` took effect, nor that :func:`split_thinking` cleaved
    the model's real ``<thinking>`` delimiters correctly (a silent leak would
    otherwise only show up as a quietly degraded correctness score).
    """
    samples: list[dict] = []
    for (question, _chunks), gr in list(zip(items, gen_results))[:n]:
        samples.append({
            "question": question,
            "raw": gr.raw,                       # exactly what the model emitted
            "answer": gr.answer,                 # after split_thinking cleaning
            "thinking_chars": gr.thinking_chars,  # 0 here ⇒ split_thinking missed it
            "output_tokens": gr.output_tokens,
        })
    return samples


def _write(result: dict, results_dir: Path, label: str) -> None:
    import re
    slug = re.sub(r"[^0-9A-Za-z._-]+", "_", label.strip()).strip("_") or "variant"
    out_path = results_dir / f"gen_{slug}.json"
    out_path.write_text(json.dumps(result, ensure_ascii=False, indent=2),
                        encoding="utf-8")
    result["_path"] = str(out_path)


# ---------------------------------------------------------------------------
# Aggregation
# ---------------------------------------------------------------------------

_HEADLINE = ("faithfulness", "correctness", "answer_relevance",
             "citation_f1", "citation_recall", "citation_precision", "rouge_l")


def aggregate_generation_results(results_dir: Union[str, Path] = DEFAULT_RESULTS_DIR,
                                 *, pattern: str = "gen_*.json"):
    """Read generation sweep result JSONs into one tidy DataFrame (one row/variant)."""
    import pandas as pd

    rows: list[dict[str, Any]] = []
    for fp in sorted(Path(results_dir).glob(pattern)):
        data = json.loads(fp.read_text(encoding="utf-8"))
        variant = data.get("variant", {})
        overall = data.get("metrics", {}).get("overall", {})
        negatives = data.get("metrics", {}).get("negatives", {})
        generation = data.get("generation", {})
        row: dict[str, Any] = {
            "file": fp.name,
            "label": variant.get("label", fp.stem),
            "key": variant.get("key", ""),
            "thinking": variant.get("thinking"),
            "quantization": variant.get("quantization"),
            "n_positive": data.get("n_positive"),
            "n_negative": data.get("n_negative"),
            "abstention_rate": negatives.get("abstention_rate"),
            "false_abstention_rate": negatives.get("false_abstention_rate"),
            "mean_output_tokens": generation.get("mean_output_tokens"),
            "mean_thinking_chars": generation.get("mean_thinking_chars"),
            "wall_time_s": generation.get("wall_time_s"),
        }
        for m in _HEADLINE:
            row[m] = overall.get(m)
        rows.append(row)

    df = pd.DataFrame(rows)
    if df.empty:
        logger.warning("aggregate_generation_results: no files matched %s in %s",
                       pattern, results_dir)
        return df

    order = [g for g in GEN_ORDER if g in set(df["label"])]
    extra = [g for g in df["label"] if g not in order]
    df["label"] = pd.Categorical(df["label"], order + extra, ordered=True)
    return df.sort_values("label").reset_index(drop=True)


def save_generation_summary_csv(df, path: Union[str, Path]) -> str:
    """Write the aggregated generation DataFrame to CSV (UTF-8) and return path."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path, index=False, encoding="utf-8-sig")
    logger.info("Wrote generation summary CSV → %s", path)
    return str(path)


# ---------------------------------------------------------------------------
# Figures  (English labels — matplotlib renders Persian/RTL poorly)
# ---------------------------------------------------------------------------

def plot_quality_bars(df, *, metric: str = "faithfulness",
                      out_path: Optional[Union[str, Path]] = None):
    """One bar per variant for a quality metric (1–5 judge or 0–1 citation)."""
    import matplotlib.pyplot as plt
    import seaborn as sns

    _setup_style()
    order = [g for g in GEN_ORDER if g in set(df["label"])] or list(df["label"])
    is_judge = metric in ("faithfulness", "correctness", "answer_relevance")
    fig, ax = plt.subplots(figsize=(1.4 * len(order) + 3, 6))
    sns.barplot(data=df, x="label", y=metric, order=order, hue="label",
                legend=False, palette="Set2", ax=ax,
                edgecolor="black", linewidth=0.6)
    _annotate_bars(ax, fontsize=9, fmt="{:.2f}")
    ax.set_ylim(0, 5.3 if is_judge else 1.05)
    ax.set_xlabel("generator variant")
    ax.set_ylabel(f"{metric}  ({'1–5 judge' if is_judge else '0–1'})")
    ax.set_title(f"{metric} by generator  ({FIXED_RETRIEVAL})")
    ax.tick_params(axis="x", rotation=30)
    for lbl in ax.get_xticklabels():
        lbl.set_ha("right")
    fig.tight_layout()
    _save(fig, out_path)
    return fig


def plot_quality_vs_cost(df, *, quality: str = "faithfulness",
                         out_path: Optional[Union[str, Path]] = None):
    """Scatter quality vs cost (mean output tokens) — the defense trade-off plot."""
    import matplotlib.pyplot as plt

    _setup_style()
    sub = df[df["mean_output_tokens"].notna() & df[quality].notna()]
    fig, ax = plt.subplots(figsize=(9, 6))
    ax.scatter(sub["mean_output_tokens"], sub[quality], s=90,
               edgecolor="black", linewidth=0.6, zorder=3)
    for _, r in sub.iterrows():
        ax.annotate(str(r["label"]), (r["mean_output_tokens"], r[quality]),
                    fontsize=8, xytext=(5, 4), textcoords="offset points")
    ax.set_xlabel("mean output tokens per answer  (cost / latency proxy)")
    ax.set_ylabel(f"{quality}  (1–5 judge)")
    ax.set_title(f"Quality vs cost across generators  ({FIXED_RETRIEVAL})")
    ax.grid(True, alpha=0.3)
    fig.tight_layout()
    _save(fig, out_path)
    return fig


def plot_abstention(df, *, out_path: Optional[Union[str, Path]] = None):
    """Negative-honesty: abstention rate per variant (higher = more honest)."""
    import matplotlib.pyplot as plt
    import seaborn as sns

    _setup_style()
    order = [g for g in GEN_ORDER if g in set(df["label"])] or list(df["label"])
    fig, ax = plt.subplots(figsize=(1.4 * len(order) + 3, 6))
    sns.barplot(data=df, x="label", y="abstention_rate", order=order, hue="label",
                legend=False, palette="Set2", ax=ax,
                edgecolor="black", linewidth=0.6)
    _annotate_bars(ax, fontsize=9, fmt="{:.2f}")
    ax.set_ylim(0, 1.05)
    ax.set_xlabel("generator variant")
    ax.set_ylabel("abstention rate on negatives")
    ax.set_title(f"Negative-query honesty  ({FIXED_RETRIEVAL})")
    ax.tick_params(axis="x", rotation=30)
    for lbl in ax.get_xticklabels():
        lbl.set_ha("right")
    fig.tight_layout()
    _save(fig, out_path)
    return fig


def make_all_generation_figures(df, fig_dir: Union[str, Path],
                                *, fmt: str = "png") -> list[str]:
    """Render and save the generation-benchmark defense figure set."""
    import matplotlib.pyplot as plt

    fig_dir = Path(fig_dir)
    fig_dir.mkdir(parents=True, exist_ok=True)
    saved: list[str] = []
    specs = [
        ("gen_01_faithfulness", lambda p: plot_quality_bars(df, metric="faithfulness", out_path=p)),
        ("gen_02_correctness", lambda p: plot_quality_bars(df, metric="correctness", out_path=p)),
        ("gen_03_citation_f1", lambda p: plot_quality_bars(df, metric="citation_f1", out_path=p)),
        ("gen_04_answer_relevance", lambda p: plot_quality_bars(df, metric="answer_relevance", out_path=p)),
        ("gen_05_quality_vs_cost", lambda p: plot_quality_vs_cost(df, out_path=p)),
        ("gen_06_abstention", lambda p: plot_abstention(df, out_path=p)),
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
