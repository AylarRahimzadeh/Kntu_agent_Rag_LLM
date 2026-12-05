"""Tests for Multi-turn Systems S0–S5 (Roadmap §Phase 4.3)."""
from __future__ import annotations

import pytest

from evaluation.fusion_systems import (
    SYSTEMS_REGISTRY,
    SystemS0_RawOnly,
    SystemS1_CondensedOnly,
    SystemS2_ConcatHistory,
    SystemS3_DualRankRRF,
    SystemS4_AnchoredCrossRerank,
    SystemS5_CWRRFFallback,
    TurnQueryBundle,
)


@pytest.fixture
def sample_turn() -> TurnQueryBundle:
    return TurnQueryBundle(
        dialogue_id="mt001",
        turn=2,
        raw_question="واحدهای تابستان هم جزوش حساب میشه؟",
        history_turns=[
            {"role": "user", "content": "شرایط واحدی و معدلی لازم برای تغییر رشتهٔ داخلی چیست؟"},
            {"role": "assistant", "content": "دانشجوی متقاضی باید حداقل ۳۰ واحد درسی گذرانده باشد."},
        ],
        condensed_question="آیا واحدهای گذرانده در نیمسال تابستان جزء ۳۰ واحد درسی تغییر رشته محسوب می‌شود؟",
        gold_node_ids=["339a8901-node-0003"],
    )


def test_turn_bundle_concat_query(sample_turn: TurnQueryBundle):
    concat_q = sample_turn.format_concat_query()
    assert "تغییر رشته" in concat_q
    assert "پرسش فعلی" in concat_q
    assert sample_turn.raw_question in concat_q


def test_system_registry():
    assert set(SYSTEMS_REGISTRY.keys()) == {"S0", "S1", "S2", "S3", "S4", "S5"}


def test_system_s0(sample_turn: TurnQueryBundle):
    s0 = SystemS0_RawOnly()
    q = s0.get_queries(sample_turn)
    assert q == {"raw": sample_turn.raw_question}

    raw_cands = [
        {"chunk_id": "c1", "score": 0.5},
        {"chunk_id": "c2", "score": 0.8},
    ]
    ranked = s0.fuse_and_rank(sample_turn, raw_cands, top_k=2)
    assert ranked[0]["chunk_id"] == "c2"
    assert ranked[1]["chunk_id"] == "c1"


def test_system_s1(sample_turn: TurnQueryBundle):
    s1 = SystemS1_CondensedOnly()
    q = s1.get_queries(sample_turn)
    assert q == {"condensed": sample_turn.condensed_question}

    cond_cands = [
        {"chunk_id": "c1", "score": 0.9},
        {"chunk_id": "c2", "score": 0.2},
    ]
    ranked = s1.fuse_and_rank(sample_turn, [], cond_candidates=cond_cands, top_k=2)
    assert ranked[0]["chunk_id"] == "c1"


def test_system_s2(sample_turn: TurnQueryBundle):
    s2 = SystemS2_ConcatHistory(history_window=2)
    q = s2.get_queries(sample_turn)
    assert "concat" in q
    assert sample_turn.raw_question in q["concat"]


def test_system_s3(sample_turn: TurnQueryBundle):
    s3 = SystemS3_DualRankRRF(kappa=60)
    q = s3.get_queries(sample_turn)
    assert "raw" in q and "condensed" in q

    raw_cands = [{"chunk_id": "c1"}, {"chunk_id": "c2"}]
    cond_cands = [{"chunk_id": "c2"}, {"chunk_id": "c3"}]
    ranked = s3.fuse_and_rank(sample_turn, raw_cands, cond_cands, top_k=3)
    # c2 is in both lists -> should be ranked #1
    assert ranked[0]["chunk_id"] == "c2"


def test_system_s4_anchored(sample_turn: TurnQueryBundle):
    s4 = SystemS4_AnchoredCrossRerank(alpha=0.6, epsilon=0.02)
    q = s4.get_queries(sample_turn)
    assert "raw" in q and "condensed" in q

    raw_cands = [{"chunk_id": "c1"}, {"chunk_id": "c2"}]
    cond_cands = [{"chunk_id": "c1"}, {"chunk_id": "c3"}]
    sigma_raw = {"c1": 0.7, "c2": 0.8, "c3": 0.1}
    sigma_cond = {"c1": 0.8, "c2": 0.2, "c3": 0.9}

    ranked = s4.fuse_and_rank(
        sample_turn, raw_cands, cond_cands, sigma_raw=sigma_raw, sigma_cond=sigma_cond, top_k=3
    )
    # c1 fused = 0.6*0.7 + 0.4*0.8 = 0.42 + 0.32 = 0.74
    # c2 fused = 0.6*0.8 + 0.4*0.2 = 0.48 + 0.08 = 0.56
    # c3 fused = 0.6*0.1 + 0.4*0.9 = 0.06 + 0.36 = 0.42
    assert ranked[0]["chunk_id"] == "c1"
    assert round(ranked[0]["fused_score"], 2) == 0.74
    assert ranked[1]["chunk_id"] == "c2"
    assert round(ranked[1]["fused_score"], 2) == 0.56


def test_system_s5_cw_rrf(sample_turn: TurnQueryBundle):
    s5 = SystemS5_CWRRFFallback(w_raw=0.6, w_cond=0.4, kappa=60)
    raw_cands = [{"chunk_id": "c_raw_first"}, {"chunk_id": "c_shared"}]
    cond_cands = [{"chunk_id": "c_cond_first"}, {"chunk_id": "c_shared"}]

    ranked = s5.fuse_and_rank(sample_turn, raw_cands, cond_cands, top_k=3)
    # c_shared has both ranks -> score is highest
    assert ranked[0]["chunk_id"] == "c_shared"
