# -*- coding: utf-8 -*-
"""Read-only metadata gap audit for dataset-audit.

Usage (from the repository root):
    python testing/metadata_audit.py
    python testing/metadata_audit.py --timestamp 20261208_120000

Writes only under testing/reports/metadata_gaps_<timestamp>/.
"""
from __future__ import annotations

import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path

try:
    from .metadata_tools import (
        audit_metadata,
        load_chunk_rows,
        load_csv_rows,
        write_audit_report,
    )
except ImportError:  # executed as a script: python testing/metadata_audit.py
    from metadata_tools import (
        audit_metadata,
        load_chunk_rows,
        load_csv_rows,
        write_audit_report,
    )

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MANIFEST = ROOT / "dataset-audit" / "manifest.csv"
DEFAULT_CHUNKS = ROOT / "dataset-audit" / "knowledge" / "chunks.jsonl"
DEFAULT_REPORTS = ROOT / "testing" / "reports"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Read-only dataset metadata audit")
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--chunks", type=Path, default=DEFAULT_CHUNKS)
    parser.add_argument("--out", type=Path, default=DEFAULT_REPORTS)
    parser.add_argument("--timestamp", default=None)
    args = parser.parse_args(argv)

    if not args.manifest.exists():
        print("manifest not found: {}".format(args.manifest), file=sys.stderr)
        return 2
    if not args.chunks.exists():
        print("chunks not found: {}".format(args.chunks), file=sys.stderr)
        return 2

    manifest_rows = load_csv_rows(args.manifest)
    chunk_rows = load_chunk_rows(args.chunks)
    audit = audit_metadata(manifest_rows, chunk_rows)
    stamp = args.timestamp or datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    output_dir = args.out / "metadata_gaps_{}".format(stamp)
    readme, csv_path, template_path = write_audit_report(
        audit,
        output_dir,
        manifest_path=args.manifest,
        chunks_path=args.chunks,
    )

    print("documents={}".format(audit["document_count"]))
    print("calendar={}".format(audit["calendar"]))
    print("status_not_current={}".format(audit["status_not_current"]))
    print("missing_approval_date={}".format(audit["missing_approval_date"]))
    print("missing_effective_date={}".format(audit["missing_effective_date"]))
    print("missing_valid_until={}".format(audit["missing_valid_until"]))
    print("missing_amends_or_supersedes={}".format(
        audit["missing_amends_or_supersedes"]
    ))
    print("documents_needing_review={}".format(audit["documents_needing_review"]))
    print("missing_from_chunks={}".format(",".join(audit["missing_from_chunks"])))
    print("readme={}".format(readme))
    print("csv={}".format(csv_path))
    print("template={}".format(template_path))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
