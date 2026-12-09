# -*- coding: utf-8 -*-
"""Dry-run-first CLI for the shared Jalali metadata editor.

Usage (from the repository root):
    python testing/metadata_edit.py --doc-id all-regulation-001 \
        --set approval_date=1402/07/01

    python testing/metadata_edit.py --doc-id all-regulation-001 \
        --set approval_date=1402/07/01 --write --yes

``--write`` requires ``--yes``.  A timestamped backup is created before any
manifest/knowledge write.  Use it on a copy until the dataset owner approves.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "KNTU-Agentic-RAG-Chatbot-main" / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from services import metadata_edit_service  # noqa: E402


def _parse_sets(values):
    patch = {}
    for item in values or []:
        if "=" not in item:
            raise SystemExit("--set must be field=value: {}".format(item))
        field, value = item.split("=", 1)
        field = field.strip()
        if not field:
            raise SystemExit("--set has an empty field")
        patch[field] = value
    return patch


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="Edit dataset metadata (Jalali, dry-run by default)"
    )
    parser.add_argument("--doc-id", required=True)
    parser.add_argument(
        "--set",
        action="append",
        default=[],
        metavar="FIELD=VALUE",
        help="metadata field to set; repeatable",
    )
    parser.add_argument("--manifest", type=Path, default=None)
    parser.add_argument("--knowledge-dir", type=Path, default=None)
    parser.add_argument("--backup-root", type=Path, default=None)
    parser.add_argument("--audit-log", type=Path, default=None)
    parser.add_argument("--actor", default="cli")
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--yes", action="store_true")
    parser.add_argument(
        "--no-reindex-flag",
        action="store_true",
        help="do not touch the backend reindex_pending state (copy tests)",
    )
    args = parser.parse_args(argv)

    if args.write and not args.yes:
        print("--write requires --yes; no files were changed", file=sys.stderr)
        return 2

    patch = _parse_sets(args.set)
    if not patch:
        print("nothing to change: pass at least one --set", file=sys.stderr)
        return 2

    try:
        result = metadata_edit_service.update_document_metadata(
            args.doc_id,
            patch,
            actor=args.actor,
            manifest_path=args.manifest,
            knowledge_dir=args.knowledge_dir,
            backup_root=args.backup_root,
            audit_log_path=args.audit_log,
            write=args.write,
            set_reindex=not args.no_reindex_flag,
        )
    except metadata_edit_service.MetadataValidationError as exc:
        print(
            json.dumps(
                {
                    "valid": False,
                    "errors": exc.errors,
                    "warnings": exc.warnings,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 1

    result["dry_run"] = not args.write
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
