"""Tests for testing/b1_annotation.py (no LLM/engine calls)."""
from __future__ import annotations

import csv
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "testing" / "b1_annotation.py"
SPEC = importlib.util.spec_from_file_location("b1_annotation", SCRIPT)
b1 = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(b1)


def _write_jsonl(path: Path, rows) -> None:
    path.write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows),
        encoding="utf-8",
    )


ROWS = [
    {
        "id": "q1",
        "question": "حداقل واحد کارشناسی ارشد چقدر است؟",
        "category": "numeric",
        "relevant": [{"doc": "x.md", "node": "ماده ۱"}],
        "ground_truth_answer": "۳۲",
        "source": "human_verified",
    },
    {
        "id": "q2",
        "question": "آیا در سال ۱۴۰۶ ظرفیت دکتری تغییر می‌کند؟ آیا اعلام شده است؟",
        "category": "negative",
        "relevant": [],
        "ground_truth_answer": "در اسناد نیست.",
        "source": "human_verified",
    },
]


def test_cohen_kappa_known_value():
    result = b1.cohen_kappa(["a", "a", "b", "b"], ["a", "b", "b", "b"])
    assert result["n"] == 4
    assert result["observed_agreement"] == 0.75
    assert result["kappa"] == 0.5


def test_cohen_kappa_perfect_and_empty():
    perfect = b1.cohen_kappa(["x", "y"], ["x", "y"])
    assert perfect["kappa"] == 1.0
    empty = b1.cohen_kappa(["", ""], ["x", "y"])
    assert empty["n"] == 0
    assert empty["kappa"] is None


def test_prepare_adds_advisory_labels(tmp_path):
    source = tmp_path / "gold.jsonl"
    out = tmp_path / "worklist.csv"
    _write_jsonl(source, ROWS)

    result = b1.prepare(source, out)

    assert result["rows"] == 2
    with out.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    by_id = {row["id"]: row for row in rows}
    assert by_id["q1"]["degree_suggested"] == "master"
    assert by_id["q2"]["degree_suggested"] == "doctorate"
    assert by_id["q1"]["time_sensitive_suggested"] == "0"
    assert by_id["q2"]["time_sensitive_suggested"] == "1"
    assert by_id["q2"]["multi_part_suggested"] == "1"
    assert by_id["q1"]["degree_final"] == ""


def test_validate_reports_gaps_and_missing_labels(tmp_path):
    source = tmp_path / "gold.jsonl"
    rows = [
        {**ROWS[0], "degree": "master", "time_sensitive": "no", "table_based": "no", "multi_part": "no"},
        {**ROWS[1], "degree": "doctorate"},
    ]
    _write_jsonl(source, rows)

    report = b1.validate(source)

    assert report["counts"]["total"] == 2
    assert report["counts"]["negative"] == 1
    assert report["gaps"]["total"] == 98
    assert report["gaps"]["negative"] == 19
    assert report["missing_labels"] == 1
    assert report["accepted"] is False


def test_false_boolean_labels_count_as_present(tmp_path):
    source = tmp_path / "gold.jsonl"
    _write_jsonl(source, [{
        **ROWS[0],
        "degree": "master",
        "time_sensitive": False,
        "table_based": False,
        "multi_part": False,
    }])
    report = b1.validate(source)
    assert report["missing_labels"] == 0


def test_freeze_writes_hash(tmp_path):
    source = tmp_path / "gold.jsonl"
    out = tmp_path / "freeze.json"
    rows = [
        {**ROWS[0], "degree": "master", "time_sensitive": "no", "table_based": "no", "multi_part": "no"},
    ]
    _write_jsonl(source, rows)

    manifest = b1.freeze(source, out, "v2-test")

    assert out.exists()
    saved = json.loads(out.read_text(encoding="utf-8"))
    assert saved["dataset_version"] == "v2-test"
    assert saved["sha256"] == manifest["sha256"]
    assert saved["accepted"] is False
