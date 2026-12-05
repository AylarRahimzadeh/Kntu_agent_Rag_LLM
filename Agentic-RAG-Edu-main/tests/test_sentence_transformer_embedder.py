"""Tests for modules.embedding.sentence_transformer_embedder.

``sentence-transformers`` is not installed in the dev environment, so we stub it
in ``sys.modules`` with a fake model that simply records the exact texts it is
asked to encode.  That lets us prove the two things this class is responsible
for — query-vs-passage prefix routing and a clean BaseEmbedder surface — without
downloading or running any real model.
"""
from __future__ import annotations

import sys
import types

import numpy as np


# --- stub sentence_transformers with a recording fake model ------------------
class _FakeST:
    """Stand-in for SentenceTransformer that records encode() inputs."""

    def __init__(self, model_name=None, device=None, trust_remote_code=False, **kw):
        self.model_name = model_name
        self.device = device
        self.trust_remote_code = trust_remote_code
        self.max_seq_length = None
        self.encoded: list = []          # list of (texts, kwargs)

    def get_sentence_embedding_dimension(self):
        return 4

    def encode(self, texts, **kw):
        self.encoded.append((list(texts), kw))
        # deterministic, length-based vectors (value irrelevant to these tests)
        return np.array([[float(len(t))] * 4 for t in texts], dtype=np.float32)


_mod = sys.modules.get("sentence_transformers") or types.ModuleType("sentence_transformers")
if not hasattr(_mod, "SentenceTransformer"):
    _mod.SentenceTransformer = _FakeST
sys.modules["sentence_transformers"] = _mod

from modules.embedding.sentence_transformer_embedder import (  # noqa: E402
    EMBEDDER_PRESETS,
    SentenceTransformerEmbedder,
)


def _emb(**kw):
    """Build an embedder around a fresh recording fake model."""
    return SentenceTransformerEmbedder(model_name="fake/model", model=_FakeST(), **kw)


# -- prefix routing (the core responsibility) ------------------------------

def test_query_uses_query_prefix():
    e = _emb(query_prefix="query: ", passage_prefix="passage: ")
    e.embed("سلام")
    sent, _ = e._model.encoded[-1]
    assert sent == ["query: سلام"]


def test_passage_uses_passage_prefix():
    e = _emb(query_prefix="query: ", passage_prefix="passage: ")
    e.embed_batch(["یک", "دو"])
    sent, _ = e._model.encoded[-1]
    assert sent == ["passage: یک", "passage: دو"]


def test_embed_and_embed_query_are_the_same_role():
    e = _emb(query_prefix="Q:", passage_prefix="P:")
    e.embed("x")
    a, _ = e._model.encoded[-1]
    e.embed_query("x")
    b, _ = e._model.encoded[-1]
    assert a == b == ["Q:x"]


def test_no_prefix_when_unset():
    e = _emb()                                  # bge/parsbert style: no prefixes
    e.embed("q")
    e.embed_batch(["p"])
    assert e._model.encoded[0][0] == ["q"]
    assert e._model.encoded[1][0] == ["p"]


# -- BaseEmbedder surface --------------------------------------------------

def test_normalize_flag_passed_through():
    e = _emb(normalize=True)
    e.embed_batch(["a"])
    _, kw = e._model.encoded[-1]
    assert kw["normalize_embeddings"] is True

    e2 = _emb(normalize=False)
    e2.embed_batch(["a"])
    _, kw2 = e2._model.encoded[-1]
    assert kw2["normalize_embeddings"] is False


def test_dim_and_name_and_dtype():
    e = _emb()
    assert e.embedding_dim == 4
    assert e.model_name == "fake/model"
    vec = e.embed("hello")
    assert vec.shape == (4,)
    assert vec.dtype == np.float32


def test_empty_batch_returns_zero_rows():
    e = _emb()
    out = e.embed_batch([])
    assert out.shape == (0, 4)


def test_max_length_override_sets_seq_length():
    e = _emb(max_length=256)
    assert e._model.max_seq_length == 256


# -- preset registry -------------------------------------------------------

def test_presets_cover_the_three_confirmed_models():
    assert set(EMBEDDER_PRESETS) == {"bge-m3", "e5-large", "persian-e5"}
    # E5 family carries the asymmetric prefixes; bge does not.
    assert EMBEDDER_PRESETS["e5-large"].query_prefix == "query: "
    assert EMBEDDER_PRESETS["e5-large"].passage_prefix == "passage: "
    assert EMBEDDER_PRESETS["bge-m3"].query_prefix == ""
    assert EMBEDDER_PRESETS["persian-e5"].model_name.startswith("safora/")


def test_from_preset_applies_prefix_convention():
    # constructs via the stubbed SentenceTransformer class (no model injection)
    e = SentenceTransformerEmbedder.from_preset("e5-large", device="cpu")
    e.embed("پرسش")
    assert e._model.encoded[-1][0] == ["query: پرسش"]


def test_from_preset_unknown_key_raises():
    try:
        SentenceTransformerEmbedder.from_preset("does-not-exist")
        raise AssertionError("expected KeyError")
    except KeyError:
        pass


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
