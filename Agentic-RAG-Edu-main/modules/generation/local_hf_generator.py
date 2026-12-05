"""HuggingFace Transformers local generator.

Fallback backend for models that cannot run on vLLM on Turing T4.  The
canonical example is Gemma 4: its global attention layers use head_dim=512,
which causes vLLM's forced TRITON_ATTN kernel to request 96 KB of GPU shared
memory — exceeding the T4's 64 KB hardware limit.

This class mirrors :class:`VLLMGenerator`'s public surface so the sweep can
use either backend transparently:

* ``generate_batch``  — sequential, one item at a time (benchmark hot path)
* ``generate_stream`` — real token streaming via TextIteratorStreamer (webapp)
* ``close``           — deterministic GPU cleanup before loading the next model

Select this backend by setting ``backend="hf"`` in :class:`GenModelSpec`.
"""
from __future__ import annotations

import logging
import threading
from typing import Any, Iterator, Optional

from core.interfaces.base_generator import BaseGenerator
from core.models.document import Chunk
from modules.generation.rag_prompt import CitationPromptBuilder
from modules.generation.thinking import split_thinking
from modules.generation.vllm_generator import GenerationResult

logger = logging.getLogger(__name__)

_FALLBACK_MESSAGE = (
    "ارتباط با هسته پردازشی (LLM) موقتاً قطع شده است. "
    "لطفاً منابع مرتبط را در پنل بررسی کنید."
)


class LocalHuggingFaceGenerator(BaseGenerator):
    """Offline HuggingFace generator — drop-in replacement for VLLMGenerator.

    Parameters
    ----------
    model:
        HuggingFace repo id (e.g. ``"google/gemma-4-E2B-it"``).
    dtype:
        Weight dtype when unquantized, and the 4-bit compute dtype when
        quantized — ``"float16"`` (T4 default), ``"bfloat16"``, or
        ``"float32"``.
    quantization:
        ``None`` → load full ``dtype`` weights.  ``"bnb-4bit"`` → bitsandbytes
        NF4 4-bit (double-quant) — shrinks a model ~3-4× so the whole Gemma 4
        family (E2B/E4B/12B, each ~10-24 GB in fp16) fits a single T4.
        ``"bnb-8bit"`` → bitsandbytes 8-bit.  Any other value (e.g. the vLLM
        ``"awq"``/``"gptq"`` strings) is ignored with a warning and falls back
        to full ``dtype``.
    max_model_len:
        Maximum total context window.  Inputs are truncated so that
        ``len(input_tokens) + max_tokens ≤ max_model_len``.
    max_tokens:
        Maximum new tokens per answer.
    temperature:
        Sampling temperature.  ``0.0`` → greedy decoding (default).
    trust_remote_code:
        Forwarded to transformers.  Enable only when the model requires it.
    device_map:
        ``"auto"`` distributes layers across all available GPUs automatically.
        A 4-bit-quantized model usually consolidates onto a single GPU.
    prompt_builder:
        Injected in tests; defaults to :class:`CitationPromptBuilder`.
    name:
        Label shown in sweep logs and result records.
    """

    #: Recognised bitsandbytes quantization keys (anything else → full dtype).
    _BNB_QUANTS = ("bnb-4bit", "bnb-8bit")

    def __init__(
        self,
        model: str,
        dtype: str = "float16",
        quantization: Optional[str] = None,
        max_model_len: int = 8192,
        max_tokens: int = 512,
        temperature: float = 0.0,
        trust_remote_code: bool = False,
        device_map: str = "auto",
        chat_template_kwargs: Optional[dict] = None,
        prompt_builder: Optional[CitationPromptBuilder] = None,
        name: str = "hf",
    ) -> None:
        self.model = model
        self.dtype = dtype
        self.quantization = quantization
        self.max_model_len = max_model_len
        self.max_tokens = max_tokens
        self.temperature = temperature
        self.trust_remote_code = trust_remote_code
        self.device_map = device_map
        self.chat_template_kwargs: dict = chat_template_kwargs or {}
        self.prompt_builder = prompt_builder or CitationPromptBuilder()
        self.name = name
        self._hf_model: Any = None
        self._tokenizer: Any = None

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def _build_quant_config(self, torch_dtype: Any) -> Any:
        """Return a ``BitsAndBytesConfig`` for ``self.quantization`` or ``None``.

        Unrecognised non-``None`` values (e.g. the vLLM ``"awq"``/``"gptq"``
        strings) are ignored with a warning so a mis-set spec degrades to full
        ``dtype`` rather than crashing.
        """
        if self.quantization is None:
            return None
        if self.quantization not in self._BNB_QUANTS:
            logger.warning(
                "quantization=%r not supported by the HF backend (expected one "
                "of %s or None); loading full %s weights instead.",
                self.quantization, self._BNB_QUANTS, self.dtype)
            return None
        from transformers import BitsAndBytesConfig

        if self.quantization == "bnb-4bit":
            return BitsAndBytesConfig(
                load_in_4bit=True,
                bnb_4bit_quant_type="nf4",
                bnb_4bit_compute_dtype=torch_dtype,
                bnb_4bit_use_double_quant=True,
            )
        return BitsAndBytesConfig(load_in_8bit=True)

    def _ensure_model(self) -> None:
        if self._hf_model is not None:
            return
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer

        _dtype_map = {
            "float16": torch.float16,
            "bfloat16": torch.bfloat16,
            "float32": torch.float32,
        }
        torch_dtype = _dtype_map.get(self.dtype, torch.float16)
        quant_config = self._build_quant_config(torch_dtype)
        logger.info("Loading HF model %s (dtype=%s, quant=%s, device_map=%s)",
                    self.model, self.dtype, self.quantization, self.device_map)
        self._tokenizer = AutoTokenizer.from_pretrained(
            self.model, trust_remote_code=self.trust_remote_code)
        load_kwargs: dict[str, Any] = {
            "device_map": self.device_map,
            "trust_remote_code": self.trust_remote_code,
        }
        if quant_config is not None:
            # bitsandbytes places the quantized weights itself; passing an
            # explicit dtype here would conflict with the quant config.
            load_kwargs["quantization_config"] = quant_config
        else:
            load_kwargs["torch_dtype"] = torch_dtype
        self._hf_model = AutoModelForCausalLM.from_pretrained(
            self.model, **load_kwargs)
        self._hf_model.eval()

    def close(self) -> None:
        """Release GPU memory — mirrors :meth:`VLLMGenerator.close`."""
        import gc
        import torch
        self._hf_model = None
        self._tokenizer = None
        gc.collect()
        if torch.cuda.is_available():
            torch.cuda.empty_cache()

    # ------------------------------------------------------------------
    # Internal helper
    # ------------------------------------------------------------------

    def _apply_template(self, prompt: str) -> tuple[Any, Any]:
        """Return ``(input_ids_tensor, attention_mask_tensor_or_None)`` on GPU.

        transformers 5.x changed ``apply_chat_template`` to return a
        ``BatchEncoding`` (dict-like) instead of a raw tensor.  This helper
        unpacks either form so the rest of the code stays version-agnostic.
        """
        max_input = self.max_model_len - self.max_tokens
        device = next(self._hf_model.parameters()).device
        messages = [{"role": "user", "content": prompt}]
        base_kwargs: dict[str, Any] = dict(
            tokenize=True,
            add_generation_prompt=True,
            return_tensors="pt",
            truncation=True,
            max_length=max_input,
        )
        # e.g. {"enable_thinking": True/False} — the on/off toggle for
        # thinking-capable models; an empty dict (default) passes nothing.
        # Not every chat template accepts the flag (the kwarg name varies per
        # model family), so degrade gracefully instead of crashing the sweep.
        try:
            encoded = self._tokenizer.apply_chat_template(
                messages, **base_kwargs, **self.chat_template_kwargs)
        except (TypeError, ValueError) as exc:
            if self.chat_template_kwargs and not getattr(
                    self, "_warned_chat_kwargs", False):
                logger.warning(
                    "chat template for %s rejected %s (%s); retrying without "
                    "thinking flag — on/off variants will be identical.",
                    self.model, self.chat_template_kwargs, exc)
                self._warned_chat_kwargs = True
            encoded = self._tokenizer.apply_chat_template(
                messages, **base_kwargs)
        # BatchEncoding (transformers 5.x) has an .input_ids attribute;
        # older versions return a plain tensor directly.
        if hasattr(encoded, "input_ids"):
            input_ids = encoded.input_ids.to(device)
            mask = encoded.get("attention_mask", None)
            attention_mask = mask.to(device) if mask is not None else None
        else:
            input_ids = encoded.to(device)
            attention_mask = None
        return input_ids, attention_mask

    def _pad_token_id(self) -> Optional[int]:
        """A single int pad id — Gemma 4's ``eos_token_id`` is a *list*
        (``[1, 106, 50]``), which ``generate`` rejects for ``pad_token_id``."""
        pad = getattr(self._tokenizer, "pad_token_id", None)
        if pad is not None:
            return pad
        eos = self._tokenizer.eos_token_id
        return eos[0] if isinstance(eos, (list, tuple)) else eos

    def _generate_one(self, prompt: str) -> tuple[str, int]:
        """Return ``(raw_text, n_output_tokens)`` for a single prompt."""
        import torch

        input_ids, attention_mask = self._apply_template(prompt)
        gen_kwargs: dict[str, Any] = {
            "input_ids": input_ids,
            "max_new_tokens": self.max_tokens,
            "pad_token_id": self._pad_token_id(),
            "do_sample": self.temperature > 0,
        }
        if attention_mask is not None:
            gen_kwargs["attention_mask"] = attention_mask
        if self.temperature > 0:
            gen_kwargs["temperature"] = self.temperature

        with torch.inference_mode():
            output_ids = self._hf_model.generate(**gen_kwargs)

        generated = output_ids[0, input_ids.shape[-1]:]
        # Decode WITH special tokens so the harmony channel markers
        # (<|channel|>thought … <channel|>) survive for split_thinking to
        # cleave; skip_special_tokens=True would erase the reasoning/answer
        # boundary and leak the whole chain-of-thought into the answer.
        raw = self._tokenizer.decode(generated, skip_special_tokens=False)
        return raw, int(len(generated))

    # ------------------------------------------------------------------
    # Benchmark hot path
    # ------------------------------------------------------------------

    def generate_batch(
        self, items: list[tuple[str, list[Chunk]]]
    ) -> list[GenerationResult]:
        """Generate answers sequentially, one per item.

        Unlike vLLM (continuous batching + its own ``use_tqdm`` bar), this
        backend runs one ``model.generate`` per question, so a **tqdm progress
        bar** is rendered here — otherwise the sweep looks frozen for the many
        minutes a 60-question variant takes (no per-prompt batching to report).

        Returns the same :class:`GenerationResult` list as
        :meth:`VLLMGenerator.generate_batch` so the sweep needs no changes.
        """
        if not items:
            return []
        self._ensure_model()
        try:                                  # notebook-friendly bar; optional dep
            from tqdm.auto import tqdm
            iterator = tqdm(items, desc=f"HF gen [{self.name}]", unit="q")
        except Exception:                     # noqa: BLE001 — tqdm absent → plain loop
            iterator = items
        results: list[GenerationResult] = []
        for question, chunks in iterator:
            prompt, kept = self.prompt_builder.build(question, chunks)
            raw, n_tokens = self._generate_one(prompt)
            thinking, answer = split_thinking(raw)
            results.append(GenerationResult(
                answer=answer,
                raw=raw,
                sources_shown=kept,
                thinking_chars=len(thinking),
                output_tokens=n_tokens,
            ))
        return results

    # ------------------------------------------------------------------
    # BaseGenerator contract — live web-app demo
    # ------------------------------------------------------------------

    def generate_stream(
        self, question: str, chunks: list[Chunk]
    ) -> Iterator[str]:
        """Stream tokens via TextIteratorStreamer for the live webapp."""
        try:
            from transformers import TextIteratorStreamer

            self._ensure_model()
            prompt, _ = self.prompt_builder.build(question, chunks)
            input_ids, attention_mask = self._apply_template(prompt)

            streamer = TextIteratorStreamer(
                self._tokenizer, skip_special_tokens=True, skip_prompt=True)
            gen_kwargs: dict[str, Any] = {
                "input_ids": input_ids,
                "max_new_tokens": self.max_tokens,
                "pad_token_id": self._tokenizer.eos_token_id,
                "do_sample": self.temperature > 0,
                "streamer": streamer,
            }
            if attention_mask is not None:
                gen_kwargs["attention_mask"] = attention_mask
            if self.temperature > 0:
                gen_kwargs["temperature"] = self.temperature

            thread = threading.Thread(
                target=lambda: self._hf_model.generate(**gen_kwargs),
                daemon=True)
            thread.start()
            for token in streamer:
                yield token
            thread.join()
        except Exception as exc:          # noqa: BLE001
            logger.error("LocalHuggingFaceGenerator.generate_stream failed: %s", exc)
            yield _FALLBACK_MESSAGE
