"""Tests for modules.generation.vllm_generator.VLLMGenerator.

Fully offline: a fake ``llm`` with a ``.chat`` method is injected so vLLM is
never imported.  Covers batched generation, thinking stripping, source mapping,
the chat-template-kwargs graceful fallback, the streaming contract, and that
close() is a safe no-op for an injected engine.
"""
from __future__ import annotations

from types import SimpleNamespace

from modules.generation.vllm_generator import VLLMGenerator, _FALLBACK_MESSAGE


def _chunk(text, path="P", *covered):
    return SimpleNamespace(text=text, hierarchy_path=path,
                           metadata={"covered_node_ids": list(covered)})


class _FakeOut:
    def __init__(self, text, token_ids):
        self.outputs = [SimpleNamespace(text=text, token_ids=token_ids)]


class _FakeLLM:
    """Records calls; returns scripted (text, token_ids) per message."""

    def __init__(self, scripted, *, reject_kwargs=False, raise_always=False):
        self._scripted = scripted
        self.reject_kwargs = reject_kwargs
        self.raise_always = raise_always
        self.calls = []

    def chat(self, messages, sampling_params=None, chat_template_kwargs=None,
             use_tqdm=True):
        self.calls.append({"n": len(messages), "kwargs": chat_template_kwargs})
        if self.raise_always:
            raise RuntimeError("boom")
        if self.reject_kwargs and chat_template_kwargs is not None:
            raise ValueError("chat template does not accept enable_thinking")
        return [_FakeOut(t, ids) for t, ids in self._scripted[:len(messages)]]


def _gen(scripted, **kw):
    return VLLMGenerator(
        model="fake/model", llm=_FakeLLM(scripted, **kw),
        sampling_cls=lambda **k: SimpleNamespace(**k))


def test_generate_batch_strips_thinking_and_maps_sources():
    scripted = [("<think>reason [9]</think>پاسخ مستند [۱].", [1, 2, 3, 4, 5])]
    gen = _gen(scripted)
    chunks = [_chunk("alpha", "Fasl-1"), _chunk("beta", "Fasl-2")]
    [res] = gen.generate_batch([("سوال؟", chunks)])

    assert res.answer == "پاسخ مستند [۱]."        # thinking removed
    assert "[9]" not in res.answer                  # citation in thinking dropped
    assert res.thinking_chars > 0
    assert res.output_tokens == 5
    assert res.sources_shown == chunks              # exactly what was shown


def test_default_passes_enable_thinking_false_kwarg():
    gen = _gen([("ans", [1])])
    gen.generate_batch([("q", [_chunk("c")])])
    assert gen.llm.calls[0]["kwargs"] == {"enable_thinking": False}


def test_chat_kwargs_fallback_retries_without_them():
    gen = _gen([("ans [1]", [1, 2])], reject_kwargs=True)
    [res] = gen.generate_batch([("q", [_chunk("c")])])
    assert res.answer == "ans [1]"
    # two calls: first with kwargs (rejected), second without
    assert gen.llm.calls[0]["kwargs"] is not None
    assert gen.llm.calls[1]["kwargs"] is None


def test_empty_batch_returns_empty():
    gen = _gen([])
    assert gen.generate_batch([]) == []


def test_generate_stream_yields_clean_answer():
    gen = _gen([("<think>x</think>final [۱]", [1, 2])])
    out = "".join(gen.generate_stream("q", [_chunk("c")]))
    assert out == "final [۱]"


def test_generate_stream_degrades_to_fallback_on_error():
    gen = _gen([("x", [1])], raise_always=True)
    out = "".join(gen.generate_stream("q", [_chunk("c")]))
    assert out == _FALLBACK_MESSAGE


def test_close_is_safe_noop_for_injected_llm():
    gen = _gen([("a", [1])])
    gen.close()                 # imports torch/vllm.distributed → caught
    assert gen.llm is None


if __name__ == "__main__":  # standalone runner (pytest not required)
    import io
    import sys
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8",
                                  errors="replace")
    passed = failed = 0
    for name in [n for n in dir() if n.startswith("test_")]:
        try:
            globals()[name]()
            print(f"  PASS  {name}")
            passed += 1
        except Exception as e:  # noqa: BLE001
            print(f"  FAIL  {name}: {e!r}")
            failed += 1
    print(f"\n{passed} passed, {failed} failed")
