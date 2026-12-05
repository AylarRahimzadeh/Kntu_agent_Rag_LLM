"""Local generation backend powered by vLLM (offline, batched).

This is the engine behind the **generation benchmark** (Phase 2).  The five
candidate open-weight models — Qwen3.6-27B, Aya-Expanse-32B, Gemma-4-12B,
Qwen3.5-9B and Dorna2-8B — all run through this one class on the Kaggle 2×T4
(32 GB) node via vLLM with ``tensor_parallel_size=2``; the heavy models use
pre-quantised AWQ/GPTQ/compressed-tensors weights to fit.

Why vLLM offline (the ``LLM`` class) rather than the OpenAI-compatible server
or plain ``transformers``:

* Benchmarking 60 questions × many variants is throughput-bound, not latency-
  bound — the runner drains the whole answer before scoring, so streaming buys
  nothing.  vLLM's batched :meth:`generate_batch` issues all prompts at once and
  lets continuous batching saturate both GPUs.
* No background HTTP server to babysit inside a Kaggle notebook.
* ``transformers`` + ``device_map`` would run the 27B/32B models layer-serially
  across the two cards — far slower than tensor parallelism.

The class still satisfies :class:`~core.interfaces.base_generator.BaseGenerator`
(:meth:`generate_stream`) so the very same model can drive the live web-app demo
later; the benchmark hot path is the batched method.

Two T4-specific facts are baked into the defaults:

* ``dtype="float16"`` — Turing (sm75) has no fast bfloat16 path.
* ``quantization`` selects the kernel; FP8 is **not** available on T4.

Thinking control is handled in two layers (see
:mod:`modules.generation.thinking`): the chat-template flag asks the model not
to think, and :func:`~modules.generation.thinking.strip_thinking` always cleans
the output regardless — so the citation parser and the judge only ever see the
final answer.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Iterator, Optional

from core.interfaces.base_generator import BaseGenerator
from core.models.document import Chunk
from modules.generation.rag_prompt import CitationPromptBuilder
from modules.generation.thinking import split_thinking

logger = logging.getLogger(__name__)

# Same user-facing fallback wording as APIGenerator — keep them identical so the
# UI behaves the same no matter which backend is live.
_FALLBACK_MESSAGE = (
    "ارتباط با هسته پردازشی (LLM) موقتاً قطع شده است. "
    "لطفاً منابع مرتبط را در پنل بررسی کنید."
)


@dataclass
class GenerationResult:
    """One generated answer plus the provenance needed to score it.

    Attributes:
        answer:        The cleaned final answer (thinking removed) — what the
            judge and the ``[i]`` citation parser see.
        raw:           The model's full output including any thinking trace.
        sources_shown: The chunks actually placed in the prompt, in order; a
            ``[i]`` citation refers to ``sources_shown[i-1]``.
        thinking_chars: Length of the removed thinking trace (cost signal).
        output_tokens: Total tokens the model produced (thinking + answer),
            ``None`` when the backend did not report token ids.
    """

    answer: str
    raw: str
    sources_shown: list[Chunk]
    thinking_chars: int = 0
    output_tokens: Optional[int] = None


@dataclass
class VLLMGenerator(BaseGenerator):
    """Batched, offline vLLM generator for the Persian RAG benchmark.

    Parent contract: ``core/interfaces/base_generator.py``.

    Construct one per model variant, run the benchmark, then call :meth:`close`
    to release the GPUs before loading the next model.
    """

    model: str
    quantization: Optional[str] = None              # awq | gptq | compressed-tensors | None
    tensor_parallel_size: int = 2
    dtype: str = "float16"                           # T4 has no fast bf16
    max_model_len: Optional[int] = 8192
    gpu_memory_utilization: float = 0.90
    trust_remote_code: bool = False
    seed: int = 0
    # T4 (sm75) specifics: no FlashAttention-2, and FlashInfer's runtime ninja
    # build fails to link -lcuda on Kaggle.  Force the Triton attention backend
    # (pure-Triton, no C++ link) and skip torch.compile + cudagraph capture
    # (which otherwise adds ~8 min/model AND triggers the failing FlashInfer build).
    enforce_eager: bool = True
    attention_backend: Optional[str] = "TRITON_ATTN"

    # sampling
    temperature: float = 0.0                         # greedy → faithful, deterministic
    max_tokens: int = 512

    # thinking control
    enable_thinking: bool = False
    chat_template_kwargs: Optional[dict[str, Any]] = None

    # prompt assembly
    prompt_builder: Optional[CitationPromptBuilder] = None

    # provenance / injection
    name: str = "vllm"
    llm: Any = None                                  # inject a fake in tests
    sampling_cls: Any = field(default=None, repr=False)  # inject SamplingParams in tests

    def __post_init__(self) -> None:
        if self.prompt_builder is None:
            self.prompt_builder = CitationPromptBuilder()
        if self.chat_template_kwargs is None:
            # Qwen-style flag by default; harmless to pass and stripped anyway.
            self.chat_template_kwargs = {"enable_thinking": self.enable_thinking}

    # ------------------------------------------------------------------
    # vLLM lifecycle
    # ------------------------------------------------------------------

    @staticmethod
    def _ensure_cuda_linkable() -> None:
        """Make ``libcuda.so`` findable by the linker (Kaggle T4 + FlashInfer).

        On Turing (sm75) vLLM falls back to FlashInfer, which JIT-compiles its
        attention kernel at runtime and links ``-lcuda``.  The Kaggle image ships
        only ``libcuda.so.1`` (the driver), with no ``libcuda.so`` symlink in any
        searched dir, so the build dies with ``cannot find -lcuda``.  Create the
        missing symlink and add its dir to the linker path.  Best-effort: any
        failure is ignored (a non-T4 box doesn't need this).
        """
        import glob
        import os
        import subprocess

        cands: list[str] = []
        for pat in ("/usr/lib/x86_64-linux-gnu/libcuda.so*",
                    "/usr/local/cuda*/lib64/stubs/libcuda.so",
                    "/usr/local/nvidia/lib*/libcuda.so*",
                    "/usr/lib64/libcuda.so*"):
            cands += glob.glob(pat)
        # ldconfig is the most reliable locator on Kaggle (driver lives in a
        # non-standard, container-mounted dir the globs above can miss).
        try:
            out = subprocess.run(
                ["bash", "-c",
                 "ldconfig -p 2>/dev/null | grep -oE '/[^ ]*libcuda\\.so[^ ]*'; "
                 "find / -name 'libcuda.so*' 2>/dev/null"],
                capture_output=True, text=True, timeout=60).stdout
            cands += [p.strip() for p in out.splitlines() if p.strip()]
        except Exception:  # noqa: BLE001
            pass
        if not cands:
            return
        # Prefer the real driver (under nvidia / cuda compat), not Julia artifacts.
        def _rank(p: str) -> int:
            if "/nvidia/" in p:
                return 0
            if "/compat/" in p or "/cuda" in p:
                return 1
            return 2
        cands = sorted(set(cands), key=_rank)

        link_dirs: list[str] = []
        # 1) Dirs that already contain an exact `libcuda.so` are directly linkable.
        for p in cands:
            if os.path.basename(p) == "libcuda.so":
                link_dirs.append(os.path.dirname(p))
        # 2) Otherwise symlink a real `.so.1` into a writable scratch dir (system
        #    lib dirs are read-only on Kaggle) and link from there.
        if not link_dirs:
            real = next((p for p in cands if ".so.1" in p), cands[0])
            scratch = "/tmp/cuda_link"
            try:
                os.makedirs(scratch, exist_ok=True)
                link = os.path.join(scratch, "libcuda.so")
                if not os.path.exists(link):
                    os.symlink(real, link)
                link_dirs.append(scratch)
            except OSError:
                return
        prefix = ":".join(dict.fromkeys(link_dirs))  # de-dup, keep order
        for var in ("LIBRARY_PATH", "LD_LIBRARY_PATH"):
            os.environ[var] = prefix + ":" + os.environ.get(var, "")

    def _ensure_llm(self) -> None:
        """Lazily construct the vLLM engine (skipped when one was injected)."""
        if self.llm is not None:
            return
        import os
        self._ensure_cuda_linkable()  # before workers spawn → they inherit the fix
        # Must be set before the engine selects its attention backend.
        if self.attention_backend:
            os.environ["VLLM_ATTENTION_BACKEND"] = self.attention_backend
        from vllm import LLM, SamplingParams  # lazy: heavy, GPU-only import

        self.sampling_cls = SamplingParams
        kwargs: dict[str, Any] = {
            "model": self.model,
            "tensor_parallel_size": self.tensor_parallel_size,
            "dtype": self.dtype,
            "gpu_memory_utilization": self.gpu_memory_utilization,
            "trust_remote_code": self.trust_remote_code,
            "enforce_eager": self.enforce_eager,
            "seed": self.seed,
        }
        if self.quantization:
            kwargs["quantization"] = self.quantization
        if self.max_model_len:
            kwargs["max_model_len"] = self.max_model_len
        logger.info("Loading vLLM model %s (quant=%s, tp=%d, eager=%s, attn=%s)",
                    self.model, self.quantization, self.tensor_parallel_size,
                    self.enforce_eager, self.attention_backend)
        self.llm = LLM(**kwargs)

    def _sampling_params(self) -> Any:
        if self.sampling_cls is None:
            from vllm import SamplingParams
            self.sampling_cls = SamplingParams
        return self.sampling_cls(
            temperature=self.temperature, max_tokens=self.max_tokens)

    def close(self) -> None:
        """Release the GPUs so the next variant can load.

        vLLM with tensor parallelism spawns worker state that must be torn down
        explicitly; this runs the documented cleanup incantation and is a no-op
        for an injected fake.  If a step is unavailable in the installed vLLM
        version it is ignored — freeing memory is best-effort.
        """
        self.llm = None
        try:                                    # pragma: no cover - GPU only
            import gc
            import torch
            from vllm.distributed.parallel_state import (
                destroy_model_parallel,
                destroy_distributed_environment,
            )
            destroy_model_parallel()
            destroy_distributed_environment()
            gc.collect()
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
        except Exception as exc:                # noqa: BLE001
            logger.debug("vLLM cleanup skipped: %s", exc)

    # ------------------------------------------------------------------
    # Batched generation — the benchmark hot path
    # ------------------------------------------------------------------

    def generate_batch(
        self, items: list[tuple[str, list[Chunk]]]
    ) -> list[GenerationResult]:
        """Generate answers for many ``(question, chunks)`` pairs in one call.

        Builds a numbered ``[i]``-citation prompt per item, submits the whole
        batch to vLLM (continuous batching across both GPUs), then strips the
        thinking trace from each answer.

        Args:
            items: ``(question, retrieved_chunks)`` pairs.

        Returns:
            One :class:`GenerationResult` per input item, in the same order.
        """
        if not items:
            return []
        self._ensure_llm()

        prompts: list[str] = []
        kept_per_item: list[list[Chunk]] = []
        for question, chunks in items:
            prompt, kept = self.prompt_builder.build(question, chunks)
            prompts.append(prompt)
            kept_per_item.append(kept)

        messages = [[{"role": "user", "content": p}] for p in prompts]
        outputs = self._chat(messages)

        results: list[GenerationResult] = []
        for kept, output in zip(kept_per_item, outputs):
            raw, n_tokens = self._read_output(output)
            thinking, answer = split_thinking(raw)
            results.append(GenerationResult(
                answer=answer,
                raw=raw,
                sources_shown=kept,
                thinking_chars=len(thinking),
                output_tokens=n_tokens,
            ))
        return results

    def _chat(self, messages: list[list[dict]]) -> list[Any]:
        """Call ``llm.chat`` with thinking kwargs, degrading if unsupported."""
        sampling = self._sampling_params()
        try:
            return self.llm.chat(
                messages,
                sampling_params=sampling,
                chat_template_kwargs=self.chat_template_kwargs,
                use_tqdm=True,
            )
        except (TypeError, ValueError, KeyError) as exc:
            # An older vLLM, or a chat template that doesn't accept our thinking
            # kwarg, raises here.  Retry plainly — strip_thinking still cleans
            # any trace that the model produces anyway.
            logger.warning(
                "chat_template_kwargs=%s rejected (%s); retrying without it",
                self.chat_template_kwargs, exc)
            return self.llm.chat(messages, sampling_params=sampling, use_tqdm=True)

    @staticmethod
    def _read_output(output: Any) -> tuple[str, Optional[int]]:
        """Pull ``(text, n_output_tokens)`` from a vLLM ``RequestOutput``."""
        first = output.outputs[0]
        text = first.text or ""
        token_ids = getattr(first, "token_ids", None)
        return text, (len(token_ids) if token_ids is not None else None)

    # ------------------------------------------------------------------
    # BaseGenerator contract — single-answer streaming for the live demo
    # ------------------------------------------------------------------

    def generate_stream(
        self, question: str, chunks: list[Chunk]
    ) -> Iterator[str]:
        """Yield one cleaned answer (vLLM offline is not token-streaming).

        Provided so :class:`RAGOrchestrator.ask` works with this backend in the
        web-app demo.  Never raises: any failure degrades to the Persian
        fallback message, matching :class:`APIGenerator`.
        """
        try:
            result = self.generate_batch([(question, chunks)])[0]
            yield result.answer
        except Exception as exc:                # noqa: BLE001
            logger.error("VLLMGenerator.generate_stream failed: %s", exc)
            yield _FALLBACK_MESSAGE
