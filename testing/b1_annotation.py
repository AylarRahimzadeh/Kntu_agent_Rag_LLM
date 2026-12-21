# -*- coding: utf-8 -*-
"""B1 annotation kit: prepare, validate, freeze and kappa for the test set.

Commands (from the repository root):
    python testing/b1_annotation.py prepare  --input <gold.jsonl> --out <worklist.csv>
    python testing/b1_annotation.py validate --input <gold.jsonl> --out <report.json>
    python testing/b1_annotation.py freeze   --input <gold.jsonl> --out <manifest.json> --version v2
    python testing/b1_annotation.py kappa    --a <annotator_a.csv> --b <annotator_b.csv> --column degree_final

No LLM or engine call is made.  Suggested labels are advisory; ``*_final``
columns are what the annotators fill.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "KNTU-Agentic-RAG-Chatbot-main" / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

CALENDAR = "jalali"
TARGETS = {
    "total_min": 100,
    "negative_min": 20,
    "multi_hop_min": 20,
    "time_sensitive_min": 20,
    "table_based_min": 20,
}
TIME_WORDS = (
    "سال", "تاریخ", "نیمسال", "مهلت", "اعتبار", "منسوخ", "معتبر",
    "ابلاغ", "تصویب", "۱۴۰", "۱۳۹", "140", "139", "deadline", "valid",
)


def _sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load_jsonl(path: Path) -> List[dict]:
    return [
        json.loads(line)
        for line in Path(path).read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def _as_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in ("1", "true", "yes", "y", "بله")


def _degree_from_question(question: str) -> Optional[str]:
    try:
        from services import rag_service

        return rag_service._degree_from_query(question)
    except Exception:
        return None


def _degree_text(value: Any) -> str:
    if isinstance(value, list):
        return "|".join(str(item) for item in value if str(item).strip())
    return str(value or "").strip()


def suggest_labels(question: str, row: Optional[dict] = None) -> Dict[str, Any]:
    """Advisory labels for the annotation worklist (never final).

    If the gold record already carries a normalized label (``degree``,
    ``time_sensitive``, ``multi_part``, ``table_based``), use it as the
    suggestion so the human sees the existing value instead of a blank cell.
    """
    text = str(question or "")
    qmarks = text.count("؟") + text.count("?")
    row = row or {}
    degree = _degree_text(row.get("degree"))
    return {
        "degree_suggested": degree or (_degree_from_question(text) or ""),
        "time_sensitive_suggested": int(_as_bool(row["time_sensitive"]))
        if "time_sensitive" in row
        else int(any(word in text for word in TIME_WORDS)),
        "multi_part_suggested": int(_as_bool(row["multi_part"]))
        if "multi_part" in row
        else int(qmarks >= 2 or (" و " in text and len(text) > 80)),
        "table_based_suggested": int(_as_bool(row["table_based"]))
        if "table_based" in row
        else "",
    }


def prepare(input_path: Path, out_path: Path) -> Dict[str, Any]:
    rows = load_jsonl(input_path)
    fields = [
        "id", "question", "category", "relevant_doc", "relevant_node",
        "ground_truth_answer", "source",
        "degree_suggested", "time_sensitive_suggested",
        "multi_part_suggested", "table_based_suggested",
        "degree_final", "time_sensitive_final", "multi_part_final",
        "table_based_final", "annotator_1", "annotator_2", "notes",
    ]
    with Path(out_path).open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            relevant = (row.get("relevant") or [{}])
            first = relevant[0] if relevant else {}
            suggestion = suggest_labels(row.get("question", ""), row)
            writer.writerow({
                "id": row.get("id", ""),
                "question": row.get("question", ""),
                "category": row.get("category", ""),
                "relevant_doc": first.get("doc", ""),
                "relevant_node": first.get("node", ""),
                "ground_truth_answer": row.get("ground_truth_answer", ""),
                "source": row.get("source", ""),
                **suggestion,
                "degree_final": "",
                "time_sensitive_final": "",
                "multi_part_final": "",
                "table_based_final": "",
                "annotator_1": "",
                "annotator_2": "",
                "notes": "",
            })
    return {
        "input": str(input_path),
        "output": str(out_path),
        "rows": len(rows),
        "sha256": _sha256(input_path),
    }


def _has_value(value: Any) -> bool:
    return value is not None and str(value).strip() != ""


def validate(input_path: Path, out_path: Optional[Path] = None) -> Dict[str, Any]:
    rows = load_jsonl(input_path)
    categories = Counter(row.get("category") for row in rows)
    degrees = Counter(row.get("degree") or "missing" for row in rows)
    counts = {
        "total": len(rows),
        "negative": categories.get("negative", 0),
        "multi_hop": categories.get("multi_hop", 0),
        "time_sensitive": sum(1 for row in rows if _as_bool(row.get("time_sensitive"))),
        "table_based": sum(1 for row in rows if _as_bool(row.get("table_based"))),
    }
    label_fields = ("degree", "time_sensitive", "table_based", "multi_part")
    missing_labels = [
        row.get("id")
        for row in rows
        if any(not _has_value(row.get(field)) for field in label_fields)
    ]
    gaps = {
        "total": max(0, TARGETS["total_min"] - counts["total"]),
        "negative": max(0, TARGETS["negative_min"] - counts["negative"]),
        "multi_hop": max(0, TARGETS["multi_hop_min"] - counts["multi_hop"]),
        "time_sensitive": max(0, TARGETS["time_sensitive_min"] - counts["time_sensitive"]),
        "table_based": max(0, TARGETS["table_based_min"] - counts["table_based"]),
    }
    report = {
        "input": str(input_path),
        "sha256": _sha256(input_path),
        "calendar": CALENDAR,
        "targets": TARGETS,
        "counts": counts,
        "categories": dict(Counter(categories)),
        "degrees": dict(degrees),
        "gaps": gaps,
        "missing_labels": len(missing_labels),
        "missing_label_ids": missing_labels[:20],
        "accepted": all(value == 0 for value in gaps.values()) and not missing_labels,
    }
    if out_path:
        Path(out_path).write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
            newline="\n",
        )
    return report


def freeze(input_path: Path, out_path: Path, version: str) -> Dict[str, Any]:
    report = validate(input_path)
    manifest = {
        "dataset_version": version,
        "frozen_at": datetime.now(timezone.utc).date().isoformat(),
        "calendar": CALENDAR,
        "sha256": report["sha256"],
        "counts": report["counts"],
        "categories": report["categories"],
        "degrees": report["degrees"],
        "gaps": report["gaps"],
        "missing_labels": report["missing_labels"],
        "accepted": report["accepted"],
        "source": str(input_path),
    }
    Path(out_path).write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return manifest


def cohen_kappa(labels_a: Sequence[Any], labels_b: Sequence[Any]) -> Dict[str, Any]:
    if len(labels_a) != len(labels_b):
        raise ValueError("annotator lists must have the same length")
    pairs = [
        (str(a), str(b))
        for a, b in zip(labels_a, labels_b)
        if str(a).strip() and str(b).strip()
    ]
    n = len(pairs)
    if n == 0:
        return {"n": 0, "observed_agreement": None, "expected_agreement": None, "kappa": None}
    observed = sum(1 for a, b in pairs if a == b) / n
    counts_a = Counter(a for a, _ in pairs)
    counts_b = Counter(b for _, b in pairs)
    expected = sum(
        (counts_a[label] / n) * (counts_b[label] / n)
        for label in set(counts_a) | set(counts_b)
    )
    kappa = None if expected >= 1 else (observed - expected) / (1 - expected)
    return {
        "n": n,
        "observed_agreement": round(observed, 4),
        "expected_agreement": round(expected, 4),
        "kappa": None if kappa is None else round(kappa, 4),
    }


def kappa_from_csv(a_path: Path, b_path: Path, column: str) -> Dict[str, Any]:
    def read(path: Path):
        with Path(path).open(encoding="utf-8-sig", newline="") as handle:
            return {row["id"]: row.get(column, "") for row in csv.DictReader(handle)}

    a = read(a_path)
    b = read(b_path)
    ids = sorted(set(a) & set(b))
    result = cohen_kappa([a[i] for i in ids], [b[i] for i in ids])
    result.update({"column": column, "ids": len(ids), "file_a": str(a_path), "file_b": str(b_path)})
    return result


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="B1 annotation kit (no LLM calls)")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("prepare")
    p.add_argument("--input", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)

    v = sub.add_parser("validate")
    v.add_argument("--input", type=Path, required=True)
    v.add_argument("--out", type=Path, default=None)

    f = sub.add_parser("freeze")
    f.add_argument("--input", type=Path, required=True)
    f.add_argument("--out", type=Path, required=True)
    f.add_argument("--version", required=True)

    k = sub.add_parser("kappa")
    k.add_argument("--a", type=Path, required=True)
    k.add_argument("--b", type=Path, required=True)
    k.add_argument("--column", required=True)

    args = parser.parse_args(argv)
    if args.command == "prepare":
        result = prepare(args.input, args.out)
    elif args.command == "validate":
        result = validate(args.input, args.out)
    elif args.command == "freeze":
        result = freeze(args.input, args.out, args.version)
    else:
        result = kappa_from_csv(args.a, args.b, args.column)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
