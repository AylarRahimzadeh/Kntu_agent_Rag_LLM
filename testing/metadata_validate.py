# -*- coding: utf-8 -*-
"""Validate a manually filled metadata CSV (dry-run by default).

Usage (from the repository root):
    python testing/metadata_validate.py --input my_metadata.csv
    python testing/metadata_validate.py --input my_metadata.csv --write --yes

All dates are Jalali; canonical storage is ``YYYY/MM/DD``.  ``--write``
requires ``--yes`` and creates a timestamped backup before rewriting the input.
Use it on a copy until the dataset owner approves the filled values.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

try:
    from .metadata_tools import (
        CANONICAL_DATE_FORMAT,
        CALENDAR,
        load_csv_rows,
        normalize_rows,
        validate_rows_detailed,
        write_validated_csv,
    )
except ImportError:  # executed as a script: python testing/metadata_validate.py
    from metadata_tools import (
        CANONICAL_DATE_FORMAT,
        CALENDAR,
        load_csv_rows,
        normalize_rows,
        validate_rows_detailed,
        write_validated_csv,
    )

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MANIFEST = ROOT / "dataset-audit" / "manifest.csv"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Validate filled metadata CSV")
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--yes", action="store_true")
    args = parser.parse_args(argv)

    if not args.input.exists():
        print("input not found: {}".format(args.input), file=sys.stderr)
        return 2
    if not args.manifest.exists():
        print("manifest not found: {}".format(args.manifest), file=sys.stderr)
        return 2
    if args.write and not args.yes:
        print("--write requires --yes; no files were changed", file=sys.stderr)
        return 2

    rows = load_csv_rows(args.input)
    manifest_rows = load_csv_rows(args.manifest)
    manifest_ids = [row.get("doc_id", "") for row in manifest_rows]
    result = validate_rows_detailed(rows, manifest_ids)
    errors = result["errors"]
    warnings = result["warnings"]
    report = {
        "dry_run": not args.write,
        "calendar": CALENDAR,
        "canonical_date_format": CANONICAL_DATE_FORMAT,
        "input": str(args.input),
        "rows": len(rows),
        "errors": errors,
        "warnings": warnings,
        "valid": not errors,
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))

    if errors:
        return 1
    if args.write:
        backup = write_validated_csv(args.input, normalize_rows(rows))
        print("backup={}".format(backup))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
