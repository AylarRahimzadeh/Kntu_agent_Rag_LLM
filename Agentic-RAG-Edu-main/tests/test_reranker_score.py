"""Reranker score plumbing: raw score on the chunk + model-aware display map.

Two units, both offline (sentence_transformers is stubbed; the embedder/store
are never built):

1. ``CrossEncoderReranker.rerank`` writes each chunk's RAW score into
   ``chunk.metadata[SCORE_KEY]`` and returns chunks sorted by it (desc).
2. ``EngineManager._display_score`` maps a raw score into the [0, 1] the
   source-card bar expects: ``prob`` models clamp, ``logit`` models sigmoid.

Standalone runner at the bottom — ``PYTHONPATH=. python tests/test_reranker_score.py``
(pytest optional).
"""

from __future__ import annotations

import math
import sys
import types
from dataclasses import dataclass, field

# --- stub sentence_transformers.CrossEncoder so the reranker imports offline ---
_mod = sys.modules.get("sentence_transformers") or types.ModuleType("sentence_transformers")


class _StubCrossEncoder:
    def __init__(self, *a, **k):
        pass


_mod.CrossEncoder = _StubCrossEncoder
sys.modules["sentence_transformers"] = _mod

import modules.retrieval.cross_encoder_reranker as cer  # noqa: E402
from serving.engine_manager import EngineManager  # noqa: E402


@dataclass
class _Chunk:
    chunk_id: str
    doc_id: str
    text: str
    hierarchy_path: str
    metadata: dict = field(default_factory=dict)
    vector_text: str = None


def _make_reranker(scores):
    """Build a reranker bypassing __init__, with a fake model returning ``scores``."""
    r = cer.CrossEncoderReranker.__new__(cer.CrossEncoderReranker)
    import logging
    r._logger = logging.getLogger("test")
    r._model_name = "fake"
    r._use_vector_text = False
    r._batch_size = 32
    r._score_warn_fired = False

    class _Model:
        def predict(self, pairs):
            return scores[: len(pairs)]

    r._model = _Model()
    return r


def test_rerank_writes_raw_score_and_sorts():
    r = _make_reranker([0.2, 0.95, 0.6])
    chunks = [_Chunk("a", "d", "t1", "p1"),
              _Chunk("b", "d", "t2", "p2"),
              _Chunk("c", "d", "t3", "p3")]
    out = r.rerank("q", chunks)
    assert [c.chunk_id for c in out] == ["b", "c", "a"], "sorted by score desc"
    assert out[0].metadata[cer.CrossEncoderReranker.SCORE_KEY] == 0.95
    assert out[2].metadata[cer.CrossEncoderReranker.SCORE_KEY] == 0.2
    # every returned chunk carries a raw score
    assert all(cer.CrossEncoderReranker.SCORE_KEY in c.metadata for c in out)


def test_rerank_empty_is_noop():
    r = _make_reranker([])
    assert r.rerank("q", []) == []


def _manager(score_type, reranker_on=True):
    m = EngineManager.__new__(EngineManager)
    m._doc_names = {"d": "ayinname.md"}
    m._reranker = object() if reranker_on else None
    m._reranker_score_type = score_type
    return m


def test_display_score_prob_clamps():
    m = _manager("prob")
    assert m._display_score(0.873) == 0.873
    assert m._display_score(1.4) == 1.0      # clamp high
    assert m._display_score(-0.2) == 0.0     # clamp low


def test_display_score_logit_sigmoids():
    m = _manager("logit")
    assert abs(m._display_score(0.0) - 0.5) < 1e-6
    assert abs(m._display_score(8.0) - 1 / (1 + math.exp(-8.0))) < 1e-3
    assert m._display_score(-5.0) < 0.02


def test_to_source_uses_real_score_then_falls_back():
    m = _manager("prob")
    scored = _Chunk("x", "d", "content", "fasl 1 > madde 1",
                    {cer.CrossEncoderReranker.SCORE_KEY: 0.84})
    s = m._to_source(scored, 0)
    assert s["score"] == 0.84
    assert s["doc_name"] == "ayinname.md"      # content-hash → filename map
    assert s["retriever"] == "rerank"

    # no stored score → rank-derived fallback (ordering still real)
    bare = _Chunk("y", "d", "c", "p", {})
    assert m._to_source(bare, 0)["score"] == 1.0
    assert m._to_source(bare, 3)["score"] < 1.0


def test_to_source_rerank_off_label():
    m = _manager("prob", reranker_on=False)
    bare = _Chunk("z", "d", "c", "p", {})
    assert m._to_source(bare, 1)["retriever"] == "hybrid"


if __name__ == "__main__":  # standalone runner (pytest not required)
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    passed = failed = 0
    for t in tests:
        try:
            t()
            print(f"  PASS  {t.__name__}")
            passed += 1
        except AssertionError as exc:
            print(f"  FAIL  {t.__name__}: {exc}")
            failed += 1
    print(f"\n{passed} passed, {failed} failed")
    sys.exit(1 if failed else 0)
