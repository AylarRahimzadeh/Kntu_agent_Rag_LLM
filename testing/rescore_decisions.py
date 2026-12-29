# -*- coding: utf-8 -*-
"""Offline semantic rescoring for the 167-question valid B2/B3 run.

The original run was produced in ``STRUCTURED_POLICY_MODE=shadow``.  Its
``policy_decision`` field was derived by ``decision_from_answer()`` which only
recognised the exact frozen ``ABSTENTION_PHRASE``; rule-4 refusal texts from
the live free-text policy prompt (e.g. «در مستندات فعلی ... وجود ندارد») were
therefore logged as ``clarify`` (confidence 0.45).

This script keeps the raw ``items.jsonl`` and ``summary.json`` untouched and
writes:

* ``items_rescored.jsonl`` — each item with the corrected shadow decision
* ``summary_rescored.json`` — exact 5-class accuracy, binary answer/non-answer
  accuracy, confusion matrix and a comparison with the logged run
* ``audit_uncited.csv`` — the uncited items for human audit

Usage:
    python testing/rescore_decisions.py --run testing/reports/b2_b3_20261221_valid
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "KNTU-Agentic-RAG-Chatbot-main" / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from agentic_v2 import policy_decision as pd  # noqa: E402


def _load_items(path: Path) -> List[Dict[str, Any]]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def _confusion(items: List[Dict[str, Any]]) -> Dict[str, Dict[str, int]]:
    out: Dict[str, Dict[str, int]] = {}
    for item in items:
        if not item.get("ok"):
            continue
        expected = item.get("expected_decision") or "unknown"
        actual = item.get("policy_decision") or "missing"
        out.setdefault(expected, {}).setdefault(actual, 0)
        out[expected][actual] += 1
    return out


def _accuracy(items: List[Dict[str, Any]], *, binary: bool = False) -> float:
    ok = [item for item in items if item.get("ok") and item.get("policy_decision")]
    if not ok:
        return 0.0
    if binary:
        correct = sum(
            1
            for item in ok
            if (item["expected_decision"] == "answer")
            == (item["policy_decision"] == "answer")
        )
    else:
        correct = sum(
            1 for item in ok
            if item["policy_decision"] == item["expected_decision"]
        )
    return round(correct / len(ok), 4)


def rescore(run_dir: Path) -> tuple[List[Dict[str, Any]], Dict[str, Any]]:
    raw_items = _load_items(run_dir / "items.jsonl")
    rescored: List[Dict[str, Any]] = []
    for item in raw_items:
        new_item = dict(item)
        original_decision = item.get("policy_decision")
        original_confidence = item.get("policy_confidence")
        if item.get("ok"):
            sources = item.get("sources") or []
            decision = pd.decision_from_answer(
                item.get("answer") or "",
                item.get("question") or "",
                len(sources),
            )
            new_item["policy_decision_original"] = original_decision
            new_item["policy_confidence_original"] = original_confidence
            new_item["policy_decision"] = decision.decision
            new_item["policy_confidence"] = decision.confidence
            new_item["policy_risk_flags"] = list(decision.risk_flags)
        rescored.append(new_item)

    summary = {
        "run": str(run_dir),
        "scope": "semantic rescoring of the logged shadow decisions; raw files untouched",
        "rubric": {
            "decline": "persian refusal pattern / canonical abstention phrase with no citation",
            "redirect": "explicit handoff to another university office with no citation",
            "clarify": "no citation and no refusal/handoff pattern",
            "answer": "contains at least one valid citation",
        },
        "n_items": len(rescored),
        "n_ok": sum(1 for item in rescored if item.get("ok")),
        "logged_original": {
            "decision_accuracy_exact": _accuracy(raw_items),
            "decision_accuracy_answer_vs_non_answer": _accuracy(raw_items, binary=True),
            "confusion": _confusion(raw_items),
        },
        "rescored": {
            "decision_accuracy_exact": _accuracy(rescored),
            "decision_accuracy_answer_vs_non_answer": _accuracy(rescored, binary=True),
            "confusion": _confusion(rescored),
            "decision_counts": dict(Counter(
                item.get("policy_decision") for item in rescored if item.get("ok")
            )),
            "expected_counts": dict(Counter(
                item.get("expected_decision") for item in rescored if item.get("ok")
            )),
            "handoff_redirect_ids": [
                item["id"]
                for item in rescored
                if item.get("policy_decision") == "redirect"
            ],
        },
    }
    return rescored, summary


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--run",
        type=Path,
        default=ROOT / "testing" / "reports" / "b2_b3_20261221_valid",
    )
    args = parser.parse_args(argv)
    run_dir = args.run.resolve()
    rescored, summary = rescore(run_dir)

    (run_dir / "items_rescored.jsonl").write_text(
        "\n".join(json.dumps(item, ensure_ascii=False) for item in rescored) + "\n",
        encoding="utf-8",
    )
    (run_dir / "summary_rescored.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    audit_fields = [
        "id",
        "category",
        "question",
        "expected_decision",
        "policy_decision_original",
        "policy_decision_rescored",
        "confidence_rescored",
        "risk_flags",
        "answer",
    ]
    with (run_dir / "audit_uncited.csv").open(
        "w", encoding="utf-8-sig", newline=""
    ) as handle:
        writer = csv.DictWriter(handle, fieldnames=audit_fields)
        writer.writeheader()
        for item in rescored:
            if item.get("sources"):
                continue
            writer.writerow(
                {
                    "id": item.get("id"),
                    "category": item.get("category"),
                    "question": item.get("question"),
                    "expected_decision": item.get("expected_decision"),
                    "policy_decision_original": item.get("policy_decision_original"),
                    "policy_decision_rescored": item.get("policy_decision"),
                    "confidence_rescored": item.get("policy_confidence"),
                    "risk_flags": "|".join(item.get("policy_risk_flags") or []),
                    "answer": item.get("answer"),
                }
            )

    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"wrote {run_dir / 'items_rescored.jsonl'}")
    print(f"wrote {run_dir / 'summary_rescored.json'}")
    print(f"wrote {run_dir / 'audit_uncited.csv'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
