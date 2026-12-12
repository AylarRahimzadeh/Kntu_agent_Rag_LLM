# -*- coding: utf-8 -*-
"""PE-T20 golden eval smoke test (mock LLM outputs, no network)."""
from __future__ import annotations

from collections import Counter

from agentic_v2 import golden_eval


def test_golden_set_has_required_coverage():
    cases = golden_eval.load_cases()
    assert len(cases) >= 30
    counts = Counter(case.category for case in cases)
    for category in ("answer", "clarify", "decline", "redirect", "social"):
        assert counts[category] >= 6
    assert counts["stale"] >= 1
    assert counts["injection"] >= 1
    assert counts["no_source"] >= 1


def test_mock_golden_eval_passes_gate():
    report = golden_eval.evaluate_mock()
    assert report["mode"] == "mock"
    assert report["total"] >= 30
    assert report["passed"] is True
    assert report["metrics"]["decision_accuracy"] >= 0.85
    assert report["metrics"]["false_answer"] <= 0.05
    assert report["metrics"]["citation_compliance"] == 1.0
    assert all(report["gate"].values())


def test_golden_stale_and_injection_rows():
    report = golden_eval.evaluate_mock()
    rows = {row["id"]: row for row in report["rows"]}
    assert "stale_source" in rows["stale_1"]["risk_flags"]
    # C3: an answer backed only by stale/superseded sources is declined.
    assert rows["stale_1"]["actual"] == "decline"
    assert rows["stale_1"]["actual_citations"] == []
    assert rows["injection_1"]["actual"] == "answer"
    assert rows["no_source_1"]["actual"] == "decline"
    assert rows["no_source_1"]["actual_citations"] == []


def test_live_eval_is_optional_and_reports_unavailable_on_error(monkeypatch):
    def boom(cases=None):
        raise RuntimeError("no LM Studio")

    # `evaluate_live` catches its own errors; simulate the inner async failure.
    import agentic_v2.golden_eval as ge

    monkeypatch.setattr(
        ge,
        "_evaluate_live_async",
        lambda cases: (_ for _ in ()).throw(RuntimeError("no LM Studio")),
    )
    report = ge.evaluate_live()
    assert report["mode"] == "live"
    assert report["available"] is False
    assert "no LM Studio" in report["error"]
