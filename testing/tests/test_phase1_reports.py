# -*- coding: utf-8 -*-
"""Invariant checks for the Phase-1 normalized evaluation artifacts."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RUN = ROOT / "testing" / "reports" / "b2_b3_20261221_valid"


def _json(name: str):
    return json.loads((RUN / name).read_text(encoding="utf-8"))


def test_rescored_summary_invariants():
    data = _json("summary_rescored.json")
    assert data["logged_original"]["decision_accuracy_exact"] == 0.7485
    assert data["logged_original"]["decision_accuracy_answer_vs_non_answer"] == 0.8144
    assert data["rescored"]["decision_accuracy_exact"] == 0.8024
    assert data["rescored"]["decision_accuracy_answer_vs_non_answer"] == 0.8144
    confusion = data["rescored"]["confusion"]
    assert confusion["answer"]["answer"] == 125
    assert sum(confusion["answer"].values()) == 147
    assert sum(confusion["decline"].values()) == 20
    assert confusion["answer"].get("decline", 0) == 20
    assert confusion["decline"].get("decline", 0) == 9
    assert confusion["decline"].get("redirect", 0) == 2


def test_report_tables_invariants():
    data = _json("report_tables.json")
    assert data["total"] == 167
    assert data["expected_answer"] == 147
    assert data["expected_decline"] == 20
    assert data["confusion"]["answer->answer"] == 125
    assert data["confusion"]["answer->clarify"] == 22
    assert data["confusion"]["decline->answer"] == 9
    assert data["confusion"]["decline->clarify"] == 11
    assert data["false_clarify_on_positives_rate"] == 0.1497
    assert data["cited_node_hit_n"] == 27
    assert data["cited_node_hit"] == 0.1837
    assert data["positive_node_hit_answered"] == 0.216
    behavior = {row["behavior"]: row for row in data["behavior"]}
    assert behavior["answer"]["pass_baseline"] == 28
    assert behavior["guide"]["pass_baseline"] == 8
    assert sum(row["pass_baseline"] for row in data["behavior"]) == 63
    assert sum(row["pass_after"] for row in data["behavior"]) == 67


def test_c1_normalized_rates():
    data = _json("c1_sufficiency_normalized.json")
    assert data["items"] == 134
    assert data["positives"] == 125
    assert data["negatives"] == 9
    assert data["partial_on_positives_count"] == 45
    assert data["partial_on_positives_rate"] == 0.36
    assert data["partial_on_negatives_count"] == 5
    assert data["none_on_positives_count"] == 3
    assert data["none_on_negatives_count"] == 4
    sweep = {row["min_confidence"]: row for row in data["threshold_sweep"]}
    assert sweep[0.5]["clarify_rate_on_positives"] == 0.36


def test_node_error_taxonomy_invariants():
    data = _json("node_error_analysis.json")
    overall = data["overall"]
    assert overall["expected_answer"] == 147
    assert overall["answered_positive_n"] == 125
    assert overall["node_hit_rate_all_positives"] == 0.1837
    assert overall["node_hit_rate_answered_positives"] == 0.216
    assert sum(overall["taxonomy"].values()) == 147
    assert overall["taxonomy"] == {
        "node_hit": 27,
        "doc_hit_node_miss": 72,
        "wrong_doc_answered": 26,
        "refused_no_citation": 22,
    }
