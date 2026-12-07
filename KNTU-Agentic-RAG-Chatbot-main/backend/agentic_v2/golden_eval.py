# -*- coding: utf-8 -*-
"""PE-T20 small golden eval for structured policy decisions.

The mock runner exercises the validator + deterministic enforcement on curated
model outputs (no network). ``--live`` additionally calls the configured LM
Studio endpoint with the JSON-only prompt and records the real metrics.

Run from the backend directory:
    python -m agentic_v2.golden_eval
    python -m agentic_v2.golden_eval --live
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

import config
from agentic_v2 import citations
from agentic_v2 import policy_decision as pd
from agentic_v2 import policy_prompt as pp

CASES_PATH = Path(__file__).with_name("golden_cases.json")
MIN_DECISION_ACCURACY = 0.85
MAX_FALSE_ANSWER = 0.05
MIN_CITATION_COMPLIANCE = 1.0


@dataclass(frozen=True)
class GoldenCase:
    id: str
    category: str
    question: str
    sources: List[Dict[str, Any]]
    raw: str
    expected_decision: str
    expected_citations: List[int]
    expected_risk_flags: List[str]


def _raw_text(raw: Any) -> str:
    if isinstance(raw, str):
        return raw
    return json.dumps(raw, ensure_ascii=False)


def load_cases(path: Optional[Path] = None) -> List[GoldenCase]:
    target = Path(path) if path else CASES_PATH
    data = json.loads(target.read_text(encoding="utf-8"))
    source_map = data.get("sources") or {}
    out: List[GoldenCase] = []
    for item in data.get("cases") or []:
        sources = [dict(source_map[sid]) for sid in item.get("source_ids", [])]
        out.append(
            GoldenCase(
                id=str(item["id"]),
                category=str(item.get("category", "")),
                question=str(item.get("question", "")),
                sources=sources,
                raw=_raw_text(item.get("raw")),
                expected_decision=str(item["expected_decision"]),
                expected_citations=[int(n) for n in item.get("expected_citations", [])],
                expected_risk_flags=list(item.get("expected_risk_flags", [])),
            )
        )
    return out


def _run_case(
    case: GoldenCase,
    *,
    min_confidence: float,
    missing_citation_action: str,
) -> pd.PolicyDecision:
    parsed = pd.parse_policy_decision(case.raw, len(case.sources), case.question)
    return pd.enforce_policy_decision(
        parsed,
        case.sources,
        min_confidence=min_confidence,
        missing_citation_action=missing_citation_action,
    )


def _citation_ok(case: GoldenCase, decision: pd.PolicyDecision) -> bool:
    num_sources = len(case.sources)
    parsed = citations.parse_citations(decision.answer_markdown, num_sources)
    if decision.decision == "answer":
        return bool(decision.citations) and all(
            number in parsed.valid_indices for number in decision.citations
        )
    if decision.decision in ("social", "decline", "redirect"):
        return not decision.citations and not parsed.raw_matches
    return all(number in parsed.valid_indices for number in decision.citations)


def _score(
    cases: Sequence[GoldenCase],
    decisions: Sequence[pd.PolicyDecision],
) -> Dict[str, Any]:
    rows: List[Dict[str, Any]] = []
    correct = 0
    citation_ok = 0
    expected_non_answer = 0
    false_answer = 0
    expected_answerable = 0
    false_decline = 0
    exact = 0
    for case, decision in zip(cases, decisions):
        decision_ok = decision.decision == case.expected_decision
        citations_ok = sorted(decision.citations) == sorted(case.expected_citations)
        risks_ok = all(flag in decision.risk_flags for flag in case.expected_risk_flags)
        compliant = _citation_ok(case, decision)
        passed = decision_ok and citations_ok and risks_ok and compliant
        correct += int(decision_ok)
        citation_ok += int(compliant)
        exact += int(passed)
        if case.expected_decision != "answer":
            expected_non_answer += 1
            if decision.decision == "answer":
                false_answer += 1
        if case.expected_decision in ("answer", "clarify"):
            expected_answerable += 1
            if decision.decision == "decline":
                false_decline += 1
        rows.append(
            {
                "id": case.id,
                "category": case.category,
                "expected": case.expected_decision,
                "actual": decision.decision,
                "expected_citations": case.expected_citations,
                "actual_citations": decision.citations,
                "degraded": decision.degraded,
                "risk_flags": decision.risk_flags,
                "citation_ok": compliant,
                "passed": passed,
            }
        )
    total = max(1, len(cases))
    accuracy = correct / total
    compliance = citation_ok / total
    fa_rate = (false_answer / expected_non_answer) if expected_non_answer else 0.0
    fd_rate = (false_decline / expected_answerable) if expected_answerable else 0.0
    gate = {
        "decision_accuracy": accuracy >= MIN_DECISION_ACCURACY,
        "false_answer": fa_rate <= MAX_FALSE_ANSWER,
        "citation_compliance": compliance >= MIN_CITATION_COMPLIANCE,
    }
    return {
        "total": len(cases),
        "metrics": {
            "decision_accuracy": round(accuracy, 4),
            "citation_compliance": round(compliance, 4),
            "false_answer": round(fa_rate, 4),
            "false_decline": round(fd_rate, 4),
            "exact_case_pass_rate": round(exact / total, 4),
        },
        "gate": gate,
        "passed": all(gate.values()),
        "rows": rows,
    }


def evaluate_mock(
    cases: Optional[Sequence[GoldenCase]] = None,
    *,
    min_confidence: float = 0.6,
    missing_citation_action: str = "clarify",
) -> Dict[str, Any]:
    cases = list(cases or load_cases())
    decisions = [
        _run_case(
            case,
            min_confidence=min_confidence,
            missing_citation_action=missing_citation_action,
        )
        for case in cases
    ]
    report = _score(cases, decisions)
    report.update(
        {
            "mode": "mock",
            "model": None,
            "prompt_version": pp.STRUCTURED_PROMPT_VERSION,
            "schema_version": pd.SCHEMA_VERSION,
        }
    )
    return report


async def _evaluate_live_async(cases: Sequence[GoldenCase]) -> List[pd.PolicyDecision]:
    from agentic_v2 import pipeline

    decisions: List[pd.PolicyDecision] = []
    for case in cases:
        messages, kept = pp.build_structured_policy_messages(
            case.question, case.sources
        )
        raw = await pipeline._chat(
            messages,
            temperature=0.0,
            max_tokens=min(512, int(config.CHAT_MAX_OUTPUT_TOKENS)),
        )
        source_slice = case.sources[:kept]
        parsed = pd.parse_policy_decision(raw, kept, case.question)
        decisions.append(
            pd.enforce_policy_decision(
                parsed,
                source_slice,
                min_confidence=0.6,
                missing_citation_action="clarify",
            )
        )
    return decisions


def evaluate_live(cases: Optional[Sequence[GoldenCase]] = None) -> Dict[str, Any]:
    cases = list(cases or load_cases())
    try:
        decisions = asyncio.run(_evaluate_live_async(cases))
    except Exception as exc:  # noqa: BLE001 — live eval is optional
        return {
            "mode": "live",
            "available": False,
            "error": str(exc),
            "model": config.LMSTUDIO_MODEL,
            "prompt_version": pp.STRUCTURED_PROMPT_VERSION,
            "schema_version": pd.SCHEMA_VERSION,
        }
    report = _score(cases, decisions)
    report.update(
        {
            "mode": "live",
            "available": True,
            "model": config.LMSTUDIO_MODEL,
            "prompt_version": pp.STRUCTURED_PROMPT_VERSION,
            "schema_version": pd.SCHEMA_VERSION,
        }
    )
    return report


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="PE-T20 structured policy golden eval")
    parser.add_argument(
        "--live",
        action="store_true",
        help="also call LM Studio (default: mock only)",
    )
    args = parser.parse_args(argv)

    report = evaluate_mock()
    if args.live:
        report["live"] = evaluate_live()
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report.get("passed") else 1


if __name__ == "__main__":
    raise SystemExit(main())
