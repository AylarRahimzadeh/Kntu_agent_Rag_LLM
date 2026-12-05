"""LLM-judge interfaces for the generation-metrics harness.

A *judge* is a thin wrapper over a single LLM completion: given a prompt string,
return text.  All rubric construction and score parsing live in
``generation_metrics`` — judges stay dumb and swappable.

Three concrete judges:

* :class:`FakeJudge`  — scripted responses; backs the offline unit tests.
* :class:`APIJudge`   — any OpenAI-compatible ``/chat/completions`` endpoint
  (OpenAI, Gemini-compat, etc.), for variety / external cross-checking.
* :class:`LocalJudge` — Qwen2.5-7B (or any HF causal LM) loaded locally.  This
  is the **default production judge**: free on Kaggle and free of the
  self-preference bias an OpenAI judge would have toward an OpenAI generator.

Determinism: API/Local default to ``temperature=0`` and a tiny token budget —
a judge only needs to emit a short verdict (a digit or «بله/خیر»).

Heavy model execution (loading Qwen, hitting an API) is intentionally NOT
exercised by the test-suite; the implementations are complete so the
benchmark phase only flips a switch, but tests run entirely on
:class:`FakeJudge`.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Callable, Optional, Union


class BaseJudge(ABC):
    """A single-call LLM text completer used to score generated answers."""

    name: str = "base"

    @abstractmethod
    def complete(self, prompt: str) -> str:
        """Return the model's text completion for ``prompt`` (no streaming)."""
        raise NotImplementedError


class FakeJudge(BaseJudge):
    """Deterministic judge for tests.

    ``responder`` is either a constant string returned for every prompt, or a
    callable ``(prompt) -> str`` so a test can branch on the rubric in the
    prompt (e.g. return ``"5"`` for a faithfulness prompt, ``"بله"`` for an
    abstention prompt).
    """

    name = "fake"

    def __init__(self, responder: Union[str, Callable[[str], str]]) -> None:
        self._responder = responder
        self.calls: list[str] = []          # captured prompts, for assertions

    def complete(self, prompt: str) -> str:
        self.calls.append(prompt)
        r = self._responder
        return r(prompt) if callable(r) else str(r)


class APIJudge(BaseJudge):
    """Judge backed by an OpenAI-compatible ``/chat/completions`` endpoint.

    Reads the API key from ``api_key_env`` at call time so no secret is held on
    the instance.  ``requests`` is imported lazily so importing this module
    never requires the dependency.
    """

    name = "api"

    def __init__(
        self,
        model: str,
        base_url: str = "https://api.openai.com/v1",
        api_key_env: str = "OPENAI_API_KEY",
        temperature: float = 0.0,
        max_tokens: int = 16,
        timeout: int = 60,
        max_retries: int = 4,
        backoff: float = 2.0,
    ) -> None:
        self._model = model
        self._base_url = base_url.rstrip("/")
        self._api_key_env = api_key_env
        self._temperature = temperature
        self._max_tokens = max_tokens
        self._timeout = timeout
        self._max_retries = max_retries
        self._backoff = backoff

    def complete(self, prompt: str) -> str:
        """Return the judge completion, resilient to transient API failures.

        A single slow/timed-out request must never abort a long benchmark, so we
        retry with exponential backoff and, if every attempt fails, degrade to an
        empty string — the metric parser turns that into ``None`` (skipped in the
        macro-average) rather than raising.  An empty/misconfigured API key is a
        non-transient setup error and still raises loudly.
        """
        import logging
        import os
        import time
        import requests  # lazy: only needed when actually judging via API

        api_key = os.environ.get(self._api_key_env, "")
        if not api_key:
            raise RuntimeError(
                f"APIJudge: environment variable {self._api_key_env!r} is empty"
            )
        payload = {
            "model": self._model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": self._temperature,
            "max_tokens": self._max_tokens,
        }
        headers = {"Authorization": f"Bearer {api_key}",
                   "Content-Type": "application/json"}
        last_exc: Exception | None = None
        for attempt in range(self._max_retries):
            try:
                resp = requests.post(f"{self._base_url}/chat/completions",
                                     headers=headers, json=payload,
                                     timeout=self._timeout)
                resp.raise_for_status()
                return resp.json()["choices"][0]["message"]["content"].strip()
            except Exception as exc:  # noqa: BLE001 — transient API/network errors
                last_exc = exc
                if attempt < self._max_retries - 1:
                    time.sleep(self._backoff * (2 ** attempt))
        logging.getLogger(__name__).warning(
            "APIJudge: all %d attempts failed (%s) — scoring this item as None",
            self._max_retries, last_exc)
        return ""


class LocalJudge(BaseJudge):
    """Judge backed by a local HuggingFace causal LM (default Qwen2.5-7B).

    The default production judge.  The model is loaded lazily on the first
    ``complete()`` so constructing the object is cheap and import-safe; the
    heavy load happens only when judging actually runs (Kaggle GPU, benchmark
    phase).  ``transformers``/``torch`` are imported lazily for the same reason.
    """

    name = "local"

    def __init__(
        self,
        model_name: str = "Qwen/Qwen2.5-7B-Instruct",
        device: str = "cuda",
        load_in_4bit: bool = True,
        max_new_tokens: int = 16,
        temperature: float = 0.0,
        cache_dir: Optional[str] = None,
    ) -> None:
        self._model_name = model_name
        self._device = device
        self._load_in_4bit = load_in_4bit
        self._max_new_tokens = max_new_tokens
        self._temperature = temperature
        self._cache_dir = cache_dir
        self._model = None
        self._tokenizer = None

    def _ensure_loaded(self) -> None:
        if self._model is not None:
            return
        from transformers import AutoModelForCausalLM, AutoTokenizer  # lazy

        kwargs: dict = {"cache_dir": self._cache_dir}
        if self._load_in_4bit:
            kwargs["load_in_4bit"] = True
            kwargs["device_map"] = "auto"
        self._tokenizer = AutoTokenizer.from_pretrained(
            self._model_name, cache_dir=self._cache_dir)
        self._model = AutoModelForCausalLM.from_pretrained(self._model_name, **kwargs)
        if not self._load_in_4bit:
            self._model = self._model.to(self._device)

    def complete(self, prompt: str) -> str:
        self._ensure_loaded()
        messages = [{"role": "user", "content": prompt}]
        text = self._tokenizer.apply_chat_template(
            messages, tokenize=False, add_generation_prompt=True)
        inputs = self._tokenizer([text], return_tensors="pt").to(self._model.device)
        generated = self._model.generate(
            **inputs,
            max_new_tokens=self._max_new_tokens,
            do_sample=self._temperature > 0,
            temperature=self._temperature if self._temperature > 0 else None,
        )
        new_tokens = generated[0][inputs["input_ids"].shape[1]:]
        return self._tokenizer.decode(new_tokens, skip_special_tokens=True).strip()


def build_judge(config: Optional[dict] = None) -> BaseJudge:
    """Factory: build the configured judge (default = local Qwen).

    ``config`` shape (all optional)::

        {"backend": "local" | "api",
         "local": {"model_name": ..., "device": ..., "load_in_4bit": ...},
         "api":   {"model": ..., "base_url": ..., "api_key_env": ...}}
    """
    config = config or {}
    backend = config.get("backend", "local")
    if backend == "api":
        return APIJudge(**config.get("api", {"model": "gpt-4o-mini"}))
    return LocalJudge(**config.get("local", {}))
