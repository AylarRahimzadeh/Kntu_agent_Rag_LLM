# -*- coding: utf-8 -*-
"""Promote the verified forms sidecar metadata into the main dataset files.

Precondition: ``dataset-audit/verify_forms_retrieval.py`` passed against the
live engine and the form-attachment tests passed (the sidecar was validated
separately first).

Additive only — existing columns/keys are preserved:

* ``manifest.csv`` gains optional columns for form rows (``available_degrees``,
  ``form_aliases``, ``version_group``, ``version_rank``, ``version_label``);
  non-form rows get ``-`` like other optional manifest columns.
* form chunks in ``knowledge/chunks.jsonl`` gain the same fields as typed JSON
  values (lists for degrees/aliases, null for missing version metadata).

Usage (from the repository root)::

    python dataset-audit/promote_forms_metadata.py --check
    python dataset-audit/promote_forms_metadata.py --write
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import sys
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parents[1]
DATASET_DIR = ROOT / "dataset-audit"
MANIFEST_PATH = DATASET_DIR / "manifest.csv"
CHUNKS_PATH = DATASET_DIR / "knowledge" / "chunks.jsonl"
REGISTRY_PATH = DATASET_DIR / "knowledge" / "forms_registry.json"

NEW_COLUMNS = [
    "available_degrees",
    "form_aliases",
    "version_group",
    "version_rank",
    "version_label",
]


def _load_registry() -> Dict[str, Dict[str, Any]]:
    data = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
    return {str(item["doc_id"]): item for item in data.get("forms") or []}


def _manifest_text(rows: List[Dict[str, Any]], fieldnames: List[str]) -> str:
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(
        buffer,
        fieldnames=fieldnames,
        extrasaction="ignore",
        restval="-",
        lineterminator="\r\n",
    )
    writer.writeheader()
    for row in rows:
        writer.writerow(row)
    return buffer.getvalue()


def _chunks_text(forms: Dict[str, Dict[str, Any]]) -> str:
    out: List[str] = []
    for line in CHUNKS_PATH.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        chunk = json.loads(line)
        form = forms.get(str(chunk.get("doc_id") or ""))
        if form and str(chunk.get("doc_type") or "").lower() == "form":
            chunk["available_degrees"] = list(
                form.get("available_degrees") or []
            )
            chunk["form_aliases"] = list(form.get("aliases") or [])
            chunk["version_group"] = form.get("version_group")
            chunk["version_rank"] = form.get("version_rank")
            chunk["version_label"] = form.get("version_label")
        out.append(json.dumps(chunk, ensure_ascii=False))
    return "\n".join(out) + "\n"


def _build() -> tuple[str, str, int]:
    forms = _load_registry()
    raw_manifest = MANIFEST_PATH.read_bytes()
    has_bom = raw_manifest.startswith(b"\xef\xbb\xbf")
    with MANIFEST_PATH.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        fieldnames = list(reader.fieldnames or [])
        rows = [dict(row) for row in reader]
    for column in NEW_COLUMNS:
        if column not in fieldnames:
            fieldnames.append(column)
    updated_forms = 0
    for row in rows:
        form = forms.get(str(row.get("doc_id") or ""))
        if not form:
            for column in NEW_COLUMNS:
                row[column] = "-"
            continue
        updated_forms += 1
        row["available_degrees"] = "|".join(
            form.get("available_degrees") or []
        )
        row["form_aliases"] = "|".join(form.get("aliases") or [])
        row["version_group"] = form.get("version_group") or "-"
        row["version_rank"] = (
            str(form.get("version_rank"))
            if form.get("version_rank") is not None
            else "-"
        )
        row["version_label"] = form.get("version_label") or "-"
    manifest_text = _manifest_text(rows, fieldnames)
    if has_bom:
        # utf-8-sig is written at write time; keep the text BOM-free here.
        pass
    chunks_text = _chunks_text(forms)
    return manifest_text, chunks_text, updated_forms, has_bom


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--check", action="store_true")
    group.add_argument("--write", action="store_true")
    args = parser.parse_args(argv)

    manifest_text, chunks_text, updated_forms, has_bom = _build()
    current_manifest = MANIFEST_PATH.read_text(encoding="utf-8-sig")
    current_chunks = CHUNKS_PATH.read_text(encoding="utf-8")
    same = (
        current_manifest.replace("\r\n", "\n") == manifest_text.replace("\r\n", "\n")
        and current_chunks == chunks_text
    )
    if args.check:
        if not same:
            print("dataset main files are not yet promoted / up to date")
            return 1
        print(f"forms metadata promoted for {updated_forms} manifest rows; OK")
        return 0

    if not same:
        encoding = "utf-8-sig" if has_bom else "utf-8"
        with MANIFEST_PATH.open("w", encoding=encoding, newline="") as handle:
            handle.write(manifest_text)
        CHUNKS_PATH.write_text(chunks_text, encoding="utf-8", newline="\n")
    print(f"promoted forms metadata for {updated_forms} form rows")
    return 0


if __name__ == "__main__":
    sys.exit(main())
