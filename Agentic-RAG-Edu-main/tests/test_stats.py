# -*- coding: utf-8 -*-
"""Known-answer tests for evaluation/stats (roadmap Phase 2.2, rule R10).

Every test pins a fixed seed, so failures mean the math changed — not noise.
"""

import json

import numpy as np
import pytest

from evaluation.stats import (
    bootstrap_mean_ci,
    cluster_bootstrap_mean_ci,
    cohen_dz,
    compare,
    describe,
    exact_mcnemar,
    holm,
    load_results,
    wilcoxon_signed_rank,
    wilson,
    win_tie_loss,
)

SEED = 7


def test_bootstrap_ci_contains_true_diff():
    rng = np.random.default_rng(0)
    truth = rng.normal(loc=0.05, scale=0.2, size=200)
    mean, lo, hi = bootstrap_mean_ci(truth, n_boot=2000, seed=SEED)
    assert lo < 0.05 < hi
    assert abs(mean - float(np.mean(truth))) < 1e-12


def test_bootstrap_ci_all_ties_is_point():
    mean, lo, hi = bootstrap_mean_ci([0.0] * 20, n_boot=500, seed=SEED)
    assert (mean, lo, hi) == (0.0, 0.0, 0.0)


def test_bootstrap_empty_raises():
    with pytest.raises(ValueError):
        bootstrap_mean_ci([])


def test_cluster_bootstrap_matches_plain_when_singletons():
    diffs = [0.1, -0.05, 0.2, 0.0, 0.15]
    clusters = {f"d{i}": [d] for i, d in enumerate(diffs)}
    # same seed + singleton clusters: resampled sets differ only by draw order,
    # so compare means exactly and CIs loosely.
    m1, lo1, hi1 = cluster_bootstrap_mean_ci(clusters, n_boot=1000, seed=SEED)
    m2, lo2, hi2 = bootstrap_mean_ci(diffs, n_boot=1000, seed=SEED)
    assert m1 == pytest.approx(m2)
    assert abs((hi1 - lo1) - (hi2 - lo2)) < 0.05


def test_cluster_bootstrap_wider_than_naive_on_correlated_turns():
    # two dialogues, turns perfectly correlated within dialogue
    clusters = {"d1": [0.3] * 10, "d2": [-0.1] * 10}
    _, clo, chi = cluster_bootstrap_mean_ci(clusters, n_boot=2000, seed=SEED)
    _, plo, phi = bootstrap_mean_ci([0.3] * 10 + [-0.1] * 10,
                                    n_boot=2000, seed=SEED)
    assert (chi - clo) > (phi - plo)


def test_wilcoxon_known_small_sample():
    # classic textbook example: differences with ranks 1..6, W+ = 19
    diffs = [1.2, -0.4, 2.1, 0.8, -0.2, 1.5]
    p, n = wilcoxon_signed_rank(diffs)
    assert n == 6
    assert 0.0 < p < 1.0
    # strong one-sided-looking data gives a small p
    p2, _ = wilcoxon_signed_rank([0.5, 0.6, 0.7, 0.8, 0.9, 1.0])
    assert p2 < 0.05


def test_wilcoxon_all_zero_returns_one():
    p, n = wilcoxon_signed_rank([0.0, 0.0])
    assert (p, n) == (1.0, 0)


def test_mcnemar_known_values():
    # b=1, c=7: two-sided exact binomial p = 2*P(X<=1), X~Bin(8,.5) = 0.0703125
    assert exact_mcnemar(1, 7) == pytest.approx(0.0703125)
    assert exact_mcnemar(0, 0) == 1.0
    assert exact_mcnemar(5, 5) == 1.0


def test_wilson_known_interval():
    # 4/5: Wilson 95% ≈ (0.376, 0.964)
    p, lo, hi = wilson(4, 5)
    assert p == pytest.approx(0.8)
    assert lo == pytest.approx(0.376, abs=0.01)
    assert hi == pytest.approx(0.964, abs=0.01)


def test_wilson_empty_raises():
    with pytest.raises(ValueError):
        wilson(0, 0)


def test_cohen_dz_known():
    assert cohen_dz([1.0, 2.0, 3.0]) == pytest.approx(2.0 / 1.0)
    assert cohen_dz([0.0, 0.0]) == 0.0
    assert cohen_dz([1.0, 1.0]) == float("inf")


def test_win_tie_loss_counts():
    assert win_tie_loss([0.1, 0.0, -0.2, 1e-13, -1e-13]) == {
        "B_wins": 1, "ties": 3, "A_wins": 1}


def test_holm_known():
    adj = holm([0.01, 0.02, 0.03])
    # Holm is monotone: 3*.01=.03, max(.03, 2*.02)=.04, max(.04, 1*.03)=.04
    assert adj == pytest.approx([0.03, 0.04, 0.04])
    assert holm([0.5]) == [0.5]


def _write_jsonl(path, rows):
    with open(path, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def test_load_results_validates(tmp_path):
    good = tmp_path / "a.jsonl"
    _write_jsonl(good, [
        {"qid": "q1", "metrics": {"ndcg@5": 0.5}},
        {"qid": "q2", "metrics": {"ndcg@5": 1.0}},
    ])
    assert set(load_results(good)) == {"q1", "q2"}
    # legacy "id" key accepted
    legacy = tmp_path / "b.jsonl"
    _write_jsonl(legacy, [{"id": "q1", "metrics": {"ndcg@5": 0.5}}])
    assert set(load_results(legacy)) == {"q1"}
    dup = tmp_path / "c.jsonl"
    _write_jsonl(dup, [
        {"qid": "q1", "metrics": {"ndcg@5": 0.5}},
        {"qid": "q1", "metrics": {"ndcg@5": 0.6}},
    ])
    with pytest.raises(ValueError):
        load_results(dup)


def _toy_pair(tmp_path, avals, bvals, extra_a=None, extra_b=None, metric="ndcg@5"):
    pa, pb = tmp_path / "A.jsonl", tmp_path / "B.jsonl"
    _write_jsonl(pa, [
        {"qid": f"q{i}", "metrics": {metric: a},
         **(extra_a or {})} for i, a in enumerate(avals)])
    _write_jsonl(pb, [
        {"qid": f"q{i}", "metrics": {metric: b},
         **(extra_b or {})} for i, b in enumerate(bvals)])
    return pa, pb


def test_compare_graded_clear_win(tmp_path):
    pa, pb = _toy_pair(tmp_path, [0.5] * 20, [0.7] * 20)
    res = compare(pa, pb, "ndcg@5", n_boot=1000, seed=SEED)
    assert res.n == 20
    assert res.mean_diff_B_minus_A == pytest.approx(0.2)
    assert res.ci_lo > 0  # CI excludes 0 → real win
    assert (res.wins, res.ties, res.losses) == (20, 0, 0)
    assert not res.binary and not res.clustered
    assert "excludes 0" in res.verdict()


def test_compare_no_evidence_verdict(tmp_path):
    pa, pb = _toy_pair(tmp_path, [0.5, 0.6, 0.5, 0.6], [0.51, 0.59, 0.51, 0.59])
    res = compare(pa, pb, "ndcg@5", n_boot=1000, seed=SEED)
    assert "no evidence of a difference" in res.verdict()
    assert "equal" not in res.verdict().lower().replace("equivalent", "")
    # equivalence margin check
    assert "equivalent within" in res.verdict(delta=0.5)
    assert "NOT equivalent" in res.verdict(delta=0.001)


def test_compare_binary_mcnemar_and_wilson(tmp_path):
    avals = [1.0] * 8 + [0.0] * 2
    bvals = [1.0] * 8 + [1.0, 0.0]  # b=1 (A wrong/B right), c=0
    pa, pb = _toy_pair(tmp_path, avals, bvals, metric="hit@5")
    res = compare(pa, pb, "hit@5", n_boot=500, seed=SEED)
    assert res.binary
    assert (res.mcnemar_b, res.mcnemar_c) == (1, 0)
    assert res.mcnemar_p == pytest.approx(1.0)  # P(X>=1|X~Bin(1)) two-sided
    assert res.prop_A == pytest.approx(0.8)
    assert res.wilson_A[0] == pytest.approx(0.8)


def test_compare_clustered_multiturn(tmp_path):
    avals = [0.5] * 6
    bvals = [0.8, 0.8, 0.8, 0.2, 0.2, 0.2]
    extra_a = {}
    pa, pb = _toy_pair(
        tmp_path, avals, bvals,
        extra_a={"dialogue_id": "d1"},
        extra_b={"dialogue_id": "d1"},
        metric="recall@4",
    )
    # fix: per-record dialogue ids d1/d1/d1/d2/d2/d2
    import json as _json
    for p, vals in ((pa, avals), (pb, bvals)):
        rows = [_json.loads(l) for l in open(p, encoding="utf-8")]
        for i, r in enumerate(rows):
            r["dialogue_id"] = "d1" if i < 3 else "d2"
        _write_jsonl(p, rows)
    res = compare(pa, pb, "recall@4", n_boot=500, seed=SEED)
    assert res.clustered
    assert res.n == 6


def test_compare_shared_qids_only(tmp_path):
    pa = tmp_path / "A.jsonl"
    pb = tmp_path / "B.jsonl"
    _write_jsonl(pa, [{"qid": "q1", "metrics": {"m": 1.0}},
                      {"qid": "q2", "metrics": {"m": 0.0}}])
    _write_jsonl(pb, [{"qid": "q2", "metrics": {"m": 1.0}},
                      {"qid": "q3", "metrics": {"m": 1.0}}])
    res = compare(pa, pb, "m", n_boot=200, seed=SEED)
    assert res.n == 1


def test_compare_no_overlap_raises(tmp_path):
    pa = tmp_path / "A.jsonl"
    pb = tmp_path / "B.jsonl"
    _write_jsonl(pa, [{"qid": "q1", "metrics": {"m": 1.0}}])
    _write_jsonl(pb, [{"qid": "q9", "metrics": {"m": 1.0}}])
    with pytest.raises(ValueError):
        compare(pa, pb, "m")


def test_describe_single_file(tmp_path):
    pa, _ = _toy_pair(tmp_path, [0.5] * 10, [0.5] * 10)
    out = describe(pa, ["ndcg@5"], n_boot=500, seed=SEED)
    assert out["ndcg@5"]["mean"] == pytest.approx(0.5)
    assert out["ndcg@5"]["n"] == 10


def test_compare_skips_unscored_negatives(tmp_path):
    # negatives carry no retrieval metric by design (cf. n_skipped_no_gold):
    # they must be skipped, not scored as 0.0
    pa = tmp_path / "A.jsonl"
    pb = tmp_path / "B.jsonl"
    _write_jsonl(pa, [{"qid": "q1", "metrics": {"recall@4": 1.0}},
                      {"qid": "q-neg", "metrics": {}}])
    _write_jsonl(pb, [{"qid": "q1", "metrics": {"recall@4": 0.5}},
                      {"qid": "q-neg", "metrics": {}}])
    res = compare(pa, pb, "recall@4", n_boot=200, seed=SEED)
    assert res.n == 1
    assert res.n_skipped_unscored == 1
    assert res.mean_diff_B_minus_A == pytest.approx(-0.5)


def test_compare_all_unscored_raises(tmp_path):
    pa = tmp_path / "A.jsonl"
    pb = tmp_path / "B.jsonl"
    _write_jsonl(pa, [{"qid": "q-neg", "metrics": {}}])
    _write_jsonl(pb, [{"qid": "q-neg", "metrics": {}}])
    with pytest.raises(ValueError):
        compare(pa, pb, "recall@4")


def test_describe_skips_unscored(tmp_path):
    pa = tmp_path / "A.jsonl"
    _write_jsonl(pa, [{"qid": "q1", "metrics": {"m": 1.0}},
                      {"qid": "q-neg", "metrics": {}}])
    out = describe(pa, ["m"], n_boot=200, seed=SEED)
    assert out["m"]["n"] == 1
    assert out["m"]["n_skipped_unscored"] == 1
