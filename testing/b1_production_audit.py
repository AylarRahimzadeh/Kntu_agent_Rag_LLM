# -*- coding: utf-8 -*-
"""B1 option B audit: keep only questions answerable from the 183-doc corpus.

B1 was built on the 23-document eval corpus.  Only 8 of its 9 original docs map
to production doc_ids (``production_doc_map.json``); 14 ``project_only`` docs
have no production equivalent.  Option B makes B1 valid on the real corpus by
dropping (and later replacing) any question whose evidence lives outside it.

Outputs (next to the B1 report unless ``--out-dir`` is given):
    b1_production_audit.json   counts, quota impact, invalid ids, per-doc drops
    b1_production_kept.jsonl   questions whose evidence is production-only
    b1_production_drop.jsonl   questions that must be rebuilt

Usage:
    python testing/b1_production_audit.py
"""
from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parents[1]
B1_DIR = ROOT / "testing" / "reports" / "b1_frozen_test_set_20261209"
GOLD = B1_DIR / "gold_qa_b1_v2_candidate.jsonl"
DOC_MAP = B1_DIR / "production_doc_map.json"

MIN_TOTAL = 100


def load_jsonl(path: Path) -> List[dict]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def relevant_items(record: dict) -> List[dict]:
    rel = record.get("relevant")
    if isinstance(rel, str):
        try:
            rel = json.loads(rel.replace("'", '"'))
        except Exception:
            rel = []
    return [item for item in (rel or []) if isinstance(item, dict)]


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gold", type=Path, default=GOLD)
    parser.add_argument("--doc-map", type=Path, default=DOC_MAP)
    parser.add_argument("--out-dir", type=Path, default=B1_DIR)
    args = parser.parse_args(argv)

    records = load_jsonl(args.gold)
    mapping = json.loads(args.doc_map.read_text(encoding="utf-8"))
    eval_to_prod = {
        item["eval_doc"]: item["production_doc_id"]
        for item in mapping.get("mappings", [])
    }

    kept: List[dict] = []
    dropped: List[dict] = []
    verify_absence: List[str] = []
    drop_docs: Counter = Counter()
    drop_by_category: Counter = Counter()
    kept_by_category: Counter = Counter()

    for record in records:
        items = relevant_items(record)
        docs = [item.get("doc", "") for item in items if item.get("doc")]
        unmapped = sorted({doc for doc in docs if doc not in eval_to_prod})
        # A negative question carries no evidence doc by design (the answer is
        # supposed to be absent). It does not depend on an unmapped doc, so it
        # stays — but it still needs a production "is it really unanswerable?"
        # check before the set is frozen.
        if not docs and record.get("category") == "negative":
            kept.append(record)
            kept_by_category[record.get("category") or "unknown"] += 1
            verify_absence.append(record["id"])
            continue
        if unmapped or not docs:
            dropped.append(
                {
                    "id": record["id"],
                    "category": record.get("category"),
                    "source": record.get("source"),
                    "question": record["question"],
                    "unmapped_docs": unmapped or ["<no-evidence-doc>"],
                }
            )
            drop_by_category[record.get("category") or "unknown"] += 1
            for doc in unmapped or ["<no-evidence-doc>"]:
                drop_docs[doc] += 1
        else:
            kept.append(record)
            kept_by_category[record.get("category") or "unknown"] += 1

    def _count(rows: List[dict], key: str) -> int:
        return sum(1 for row in rows if row.get(key))

    quotas = {
        "total": {"required": MIN_TOTAL, "kept": len(kept)},
        "negative": {"required": 20, "kept": sum(1 for r in kept if r.get("category") == "negative")},
        "multi_hop": {"required": 20, "kept": _count(kept, "multi_part")},
        "time_sensitive": {"required": 20, "kept": _count(kept, "time_sensitive")},
        "table_based": {"required": 20, "kept": _count(kept, "table_based")},
    }
    for name, quota in quotas.items():
        quota["gap"] = max(0, quota["required"] - quota["kept"])

    negative_no_doc = verify_absence

    audit: Dict[str, Any] = {
        "task": "B1 option B — production-only audit",
        "dataset": str(args.gold),
        "production_manifest_rows": mapping.get("production_manifest_rows"),
        "total": len(records),
        "kept": len(kept),
        "dropped": len(dropped),
        "kept_by_category": dict(kept_by_category),
        "dropped_by_category": dict(drop_by_category),
        "dropped_by_doc": dict(drop_docs.most_common()),
        "quotas": quotas,
        "negative_without_evidence_doc": negative_no_doc,
        "verify_absence_in_production": negative_no_doc,
        "needs_replacement": {name: quota["gap"] for name, quota in quotas.items() if quota["gap"]},
        "dropped_ids": [item["id"] for item in dropped],
    }

    args.out_dir.mkdir(parents=True, exist_ok=True)
    (args.out_dir / "b1_production_audit.json").write_text(
        json.dumps(audit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    with (args.out_dir / "b1_production_kept.jsonl").open("w", encoding="utf-8") as handle:
        for record in kept:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
    with (args.out_dir / "b1_production_drop.jsonl").open("w", encoding="utf-8") as handle:
        for record in dropped:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")

    print(json.dumps(audit, ensure_ascii=False, indent=2))
    print(f"\nwrote: {args.out_dir / 'b1_production_audit.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
