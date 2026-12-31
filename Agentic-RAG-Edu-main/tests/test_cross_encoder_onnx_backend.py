# -*- coding: utf-8 -*-
"""Unit tests for the optional ONNX/int8 reranker backend + torch fallback."""
from __future__ import annotations

import logging
import sys
import types

import numpy as np

import modules.retrieval.cross_encoder_reranker as cer
from modules.retrieval.cross_encoder_reranker import CrossEncoderReranker


def _bare_reranker(**attrs):
    r = CrossEncoderReranker.__new__(CrossEncoderReranker)
    r._logger = logging.getLogger("test-onnx")
    r._model_name = "safora/reranker-xlm-roberta-large"
    r._use_vector_text = False
    r._batch_size = 2
    r._max_length = 512
    r._score_warn_fired = False
    r._backend = "onnx_int8"
    for key, value in attrs.items():
        setattr(r, key, value)
    return r


def test_onnx_predict_batches_and_applies_sigmoid():
    class FakeTokenizer:
        def __init__(self):
            self.calls = []

        def __call__(self, queries, passages, **kwargs):
            self.calls.append((list(queries), list(passages), kwargs))
            n = len(passages)
            return {
                "input_ids": np.zeros((n, 4), dtype=np.int64),
                "attention_mask": np.ones((n, 4), dtype=np.int64),
            }

    class FakeSession:
        def __init__(self):
            self.calls = 0

        def run(self, _outputs, feeds):
            self.calls += 1
            n = feeds["input_ids"].shape[0]
            # logit 0 -> sigmoid 0.5; logit large -> ~1
            return [np.array([[0.0] if i == 0 else [8.0] for i in range(n)])]

    tok = FakeTokenizer()
    sess = FakeSession()
    r = _bare_reranker(
        _onnx_tokenizer=tok,
        _onnx_session=sess,
        _onnx_input_names={"input_ids", "attention_mask"},
    )
    scores = r._predict_pairs([("q", f"p{i}") for i in range(3)])
    assert sess.calls == 2  # batch size 2 respects _batch_size
    assert len(tok.calls) == 2
    assert tok.calls[0][2]["max_length"] == 512
    assert tok.calls[0][2]["truncation"] is True
    assert scores[0] == 0.5
    assert scores[1] > 0.99
    assert scores[2] == 0.5


def test_missing_onnx_dir_falls_back_to_torch(monkeypatch):
    monkeypatch.setenv("RERANK_BACKEND", "onnx_int8")
    monkeypatch.setenv("RERANK_ONNX_DIR", "/definitely/not/here")
    constructed = {}

    class FakeCE:
        def __init__(self, model_name, **kwargs):
            constructed["model_name"] = model_name
            constructed["kwargs"] = kwargs

        def predict(self, pairs):
            return [0.25 for _ in pairs]

    monkeypatch.setattr(cer, "_ST_AVAILABLE", True)
    monkeypatch.setattr(cer, "_CrossEncoder", FakeCE)
    r = CrossEncoderReranker(model_name="safora/reranker-xlm-roberta-large", device="cpu")
    assert r.backend == "torch"
    assert constructed["model_name"] == "safora/reranker-xlm-roberta-large"
    assert r.score_texts("q", ["p1", "p2"]) == [0.25, 0.25]


def test_runtime_onnx_error_falls_back_to_torch_model(monkeypatch):
    class FakeTorchModel:
        def predict(self, pairs):
            return [0.75 for _ in pairs]

    r = _bare_reranker(_model=FakeTorchModel())
    r._predict_onnx_pairs = lambda pairs, batch: (_ for _ in ()).throw(
        RuntimeError("onnx boom")
    )
    loaded = {"called": False}

    def fake_load():
        loaded["called"] = True
        r._model = FakeTorchModel()
        r._backend = "torch"

    monkeypatch.setattr(r, "_load_torch_backend", fake_load)
    scores = r._predict_pairs([("q", "p1"), ("q", "p2")])
    assert loaded["called"] is True
    assert scores == [0.75, 0.75]
    assert r.backend == "torch"
