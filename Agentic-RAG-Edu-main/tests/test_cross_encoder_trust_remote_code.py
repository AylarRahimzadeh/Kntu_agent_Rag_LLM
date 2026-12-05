"""Tests that CrossEncoderReranker forwards trust_remote_code to CrossEncoder.

Models like ``jinaai/jina-reranker-v2-base-multilingual`` ship custom modelling
code and require ``trust_remote_code=True``.  ``sentence-transformers`` is not
installed in the dev environment, so we stub it with a fake CrossEncoder that
records the kwargs it was constructed with — enough to prove the flag is wired
through correctly without loading any model.
"""
from __future__ import annotations

import sys
import types


# --- stub sentence_transformers.CrossEncoder (records construction kwargs) ----
class _FakeCrossEncoder:
    last_kwargs: dict = {}

    def __init__(self, model_name, **kwargs):
        self.model_name = model_name
        _FakeCrossEncoder.last_kwargs = {"model_name": model_name, **kwargs}

    def predict(self, pairs):
        return [0.0 for _ in pairs]


_mod = sys.modules.get("sentence_transformers") or types.ModuleType("sentence_transformers")
if not hasattr(_mod, "CrossEncoder"):
    _mod.CrossEncoder = _FakeCrossEncoder
sys.modules["sentence_transformers"] = _mod

# Force the reranker module to see the stub as available even if it was imported
# earlier (it caches _ST_AVAILABLE / _CrossEncoder at import time).
import modules.retrieval.cross_encoder_reranker as cer  # noqa: E402

cer._ST_AVAILABLE = True
cer._CrossEncoder = _mod.CrossEncoder
from modules.retrieval.cross_encoder_reranker import CrossEncoderReranker  # noqa: E402


def test_default_does_not_pass_trust_remote_code():
    # Standard models must load exactly as before — the kwarg is omitted so
    # older sentence-transformers builds are never affected.
    CrossEncoderReranker(model_name="some/standard-reranker", device="cpu")
    assert "trust_remote_code" not in cer._CrossEncoder.last_kwargs


def test_explicit_trust_remote_code_true_is_forwarded():
    CrossEncoderReranker(
        model_name="jinaai/jina-reranker-v2-base-multilingual",
        device="cpu", trust_remote_code=True)
    kw = cer._CrossEncoder.last_kwargs
    assert kw["model_name"] == "jinaai/jina-reranker-v2-base-multilingual"
    assert kw["trust_remote_code"] is True


def test_construction_still_passes_core_kwargs():
    CrossEncoderReranker(model_name="m", device="cpu", max_length=384)
    kw = cer._CrossEncoder.last_kwargs
    assert kw["device"] == "cpu"
    assert kw["max_length"] == 384


if __name__ == "__main__":  # standalone runner (pytest not required)
    import io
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
