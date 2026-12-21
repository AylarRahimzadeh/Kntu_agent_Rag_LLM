# -*- coding: utf-8 -*-
"""Build the sidecar form registry from the frozen dataset.

This script does NOT modify ``manifest.csv`` or ``chunks.jsonl``.  It reads
the manifest/chunks, validates the curated form aliases/degree overrides
approved for the chat attachment feature, verifies that every original file
exists under ``final_database/``, and writes::

    dataset-audit/knowledge/forms_registry.json

Run from the repository root::

    python dataset-audit/build_forms_registry.py
    python dataset-audit/build_forms_registry.py --check   # verify, no write
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import mimetypes
import sys
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parents[1]
DATASET_DIR = ROOT / "dataset-audit"
MANIFEST_PATH = DATASET_DIR / "manifest.csv"
CHUNKS_PATH = DATASET_DIR / "knowledge" / "chunks.jsonl"
OUTPUT_PATH = DATASET_DIR / "knowledge" / "forms_registry.json"
FINAL_DATABASE_DIR = ROOT / "final_database"

DEGREE_LABELS = {
    "bachelor": "کارشناسی",
    "master": "کارشناسی ارشد",
    "doctorate": "دکتری",
}
ALL_DEGREES = ["bachelor", "master", "doctorate"]

# Curated metadata approved for the form attachment feature (sidecar only).
# Keys mirror the 27 form rows in manifest.csv.
FORMS: Dict[str, Dict[str, Any]] = {
    "bachelor-form-001": {
        "aliases": [
            "فرم دفاع پروژه",
            "فرم دفاع از پروژه کارشناسی",
            "فرم ارزیابی/جلسه دفاع پروژه",
            "فرم تحویل دفاع پروژه",
            "فرم دفاع از پروژه",
        ],
    },
    "master-form-001": {
        "aliases": [
            "فرم پیشنهاد عنوان پایان‌نامه",
            "فرم پروپوزال ارشد",
            "پیشنهاد موضوع پایان‌نامه",
            "فرم اولیه عنوان پایان‌نامه",
        ],
    },
    "master-form-002": {
        "aliases": [
            "فرم خروج از کشور ارشد",
            "فرم خروج از کشور",
            "درخواست خروج از کشور کارشناسی ارشد",
            "فرم بلامانع خروج از کشور ارشد",
            "فرم خروج از کشور کارشناسی ارشد",
        ],
    },
    "master-form-003": {
        "available_degrees": ALL_DEGREES,
        "aliases": [
            "راهنمای درخواست گواهی معدل",
            "روندنمای گواهی معدل",
            "آموزش تصویری گواهی معدل",
            "فرم گواهی معدل سال آخر",
            "گواهی معدل دانشجویان سال آخر",
        ],
    },
    "master-form-004": {
        "aliases": [
            "فرم سمینار کارشناسی ارشد",
            "فرم تأیید موضوع سمینار",
            "فرم تعیین موضوع سمینار ارشد",
            "فرم تایید موضوع سمینار",
        ],
    },
    "master-form-005": {
        "aliases": [
            "فرم مهمانی تک‌درس",
            "فرم مهمان تک‌درس ارشد",
            "فرم اخذ درس مهمان از دانشگاه دیگر",
            "فرم مهمانی یک/دو درس",
            "فرم مهمانی تک درس",
            "مهمان تک‌درس",
        ],
    },
    "master-form-006": {
        "aliases": [
            "فرم تغییر عنوان پایان‌نامه ارشد",
            "درخواست تغییر موضوع پایان‌نامه",
            "فرم تغییر عنوان پایان‌نامه",
        ],
    },
    "master-form-007": {
        "aliases": [
            "قالب پایان‌نامه ارشد",
            "تمپلیت پایان‌نامه",
            "فرمت نگارش پایان‌نامه",
            "الگوی تدوین پایان‌نامه",
            "قالب Word پایان‌نامه",
            "قالب نگارش پایان‌نامه",
        ],
    },
    "master-form-008": {
        "available_degrees": ALL_DEGREES,
        "aliases": [
            "فرمت صفحه اول پایان‌نامه",
            "فرم صفحه عنوان پایان‌نامه/رساله",
            "قالب صفحه اول پروژه",
            "تمپلیت صفحه اول",
            "فرمت صفحه اول پروژه",
        ],
    },
    "master-form-009": {
        "aliases": [
            "بازبینه پیشنهاد عنوان پایان‌نامه",
            "چک‌لیست بازبینی پروپوزال ارشد",
            "فرم بازبینی پیشنهاد عنوان",
            "بازبینه پروپوزال",
        ],
    },
    "doctorate-form-001": {
        "aliases": [
            "اطلاعیه دفاع رساله",
            "فرم اطلاعیه دفاع دکتری",
            "اطلاعیه جلسه دفاع از رساله",
            "اطلاعیه برگزاری جلسه دفاع از رساله",
        ],
    },
    "doctorate-form-002": {
        "aliases": [
            "اطلاعیه دفاع پیشنهادیه",
            "اطلاعیه جلسه دفاع پروپوزال دکتری",
            "اطلاعیه دفاع پیشنهادیه رساله",
            "اطلاعیه برگزاری جلسه دفاع از پیشنهادیه",
        ],
    },
    "doctorate-form-003": {
        "version_group": "doctorate_seminar_request",
        "version_rank": 2,
        "version_label": "نسخه ۱۳۹۳",
        "aliases": [
            "فرم سمینار دکتری",
            "فرم سمینار دکتری (نسخه جدید)",
            "درخواست برگزاری سمینار دکتری",
            "فرم جلسه سمینار دکتری",
            "فرم درخواست برگزاری سمینار دکتری (نسخه ۱۳۹۳)",
            "فرم درخواست برگزاری سمینار دکتری نسخه جدید",
        ],
    },
    "doctorate-form-004": {
        "version_group": "doctorate_seminar_request",
        "version_rank": 1,
        "version_label": "نسخه ۱۳۸۸",
        "aliases": [
            "فرم سمینار دکتری",
            "فرم سمینار دکتری (نسخه قدیمی/۱۳۸۸)",
            "درخواست برگزاری سمینار دکتری",
            "فرم درخواست برگزاری سمینار دکتری",
            "فرم سمینار دکتری نسخه قدیمی",
        ],
    },
    "doctorate-form-005": {
        "aliases": [
            "فرم تکمیل مدارک فارغ‌التحصیلی دکتری",
            "درخواست تکمیل مدارک دانش‌آموختگی",
            "فرم تسویه/پرونده تحصیلی دکتری",
            "فرم درخواست تکمیل مدارک دانش‌آموختگی دکتری",
        ],
    },
    "doctorate-form-006": {
        "aliases": [
            "فرم خلاصه فعالیت‌های دکتری",
            "دفترچه فعالیت‌های دوره دکتری",
            "فرم عملکرد علمی دانشجوی دکتری",
            "دفترچه خلاصه فعالیت‌های دوره دکتری",
        ],
    },
    "doctorate-form-007": {
        "aliases": [
            "صورتجلسه سمینار دکتری",
            "فرم صورتجلسه ارائه سمینار",
            "صورتجلسه جلسه سمینار",
            "فرم نمره سمینار",
            "صورتجلسه ارائه سمینار",
        ],
    },
    "doctorate-form-008": {
        "aliases": [
            "فرم خروج از کشور دکتری",
            "فرم خروج از کشور",
            "درخواست خروج از کشور دانشجوی دکتری",
            "فرم بلامانع خروج از کشور دکتری",
            "فرم خروج از کشور دانشجویان دکتری",
        ],
    },
    "doctorate-form-009": {
        "aliases": [
            "فرم درخواست دفاع از رساله",
            "فرم برگزاری جلسه دفاع دکتری",
            "فرم دفاع دکتری (فرم شماره ۹)",
            "فرم دفاع دکتری",
            "درخواست برگزاری جلسه دفاع از رساله دکتری",
        ],
    },
    "doctorate-form-010": {
        "aliases": [
            "فرم تغییر عنوان رساله",
            "درخواست تغییر موضوع رساله دکتری",
            "فرم تغییر عنوان پایان‌نامه دکتری",
            "فرم درخواست تغییر عنوان رساله دکتری",
        ],
    },
    "doctorate-form-011": {
        "available_degrees": ALL_DEGREES,
        "aliases": [
            "درخواست کمیسیون موارد خاص",
            "فرم کمیسیون موارد خاص دانشگاه",
            "فرم موارد خاص",
            "کمیسیون بررسی موارد خاص دانشگاه",
        ],
    },
    "doctorate-form-012": {
        "aliases": [
            "فرم امتحان جامع دکتری",
            "تقاضانامه شرکت در امتحان جامع",
            "فرم درخواست آزمون جامع",
            "فرم تقاضای شرکت در امتحان جامع دکتری",
        ],
    },
    "doctorate-form-013": {
        "available_degrees": ALL_DEGREES,
        "aliases": [
            "فرم عودت شهریه",
            "فرم بستانکاری و عودت وجه",
            "درخواست بازگشت وجه شهریه",
            "فرم تسویه شهریه",
            "فرم شهریه و عودت وجه",
            "فرم شهریه",
        ],
    },
    "doctorate-form-014": {
        "aliases": [
            "فرم گزارش پیشرفت کار دانشجو",
            "گزارش کتبی پیشرفت به استاد راهنما",
            "فرم شماره ۸ پیشرفت دانشجو",
            "فرم گزارش کتبی پیشرفت کار دانشجو",
        ],
    },
    "doctorate-form-015": {
        "aliases": [
            "فرم هماهنگی جلسه دفاع رساله",
            "فرم هماهنگی دفاع دکتری",
            "فرم زمان‌بندی جلسه دفاع از رساله",
            "فرم هماهنگی جهت برگزاری جلسه دفاع از رساله دکتری",
        ],
    },
    "doctorate-form-016": {
        "aliases": [
            "فرم هماهنگی دفاع پیشنهادیه",
            "فرم هماهنگی جلسه دفاع پروپوزال دکتری",
            "فرم هماهنگی جهت برگزاری جلسه دفاع از پیشنهادیه رساله",
        ],
    },
    "doctorate-form-017": {
        "available_degrees": ALL_DEGREES,
        "aliases": [
            "کاربرگ همکاری استاد راهنما/مشاور خارجی",
            "فرم همکاری اساتید خارج از دانشگاه",
            "فرم استاد راهنمای خارجی",
            "کاربرگ شماره ۱",
            "کاربرگ همکاری اساتید خارج از دانشگاه",
        ],
    },
}


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def build_registry() -> Dict[str, Any]:
    with MANIFEST_PATH.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    manifest_forms = {
        row["doc_id"]: row for row in rows if row.get("doc_type") == "form"
    }

    missing_curated = sorted(set(manifest_forms) - set(FORMS))
    unknown_curated = sorted(set(FORMS) - set(manifest_forms))
    if missing_curated or unknown_curated:
        raise SystemExit(
            "curated form metadata disagrees with manifest: "
            f"missing={missing_curated} unknown={unknown_curated}"
        )

    # Form chunks must already exist in the frozen knowledge file.
    chunk_kinds: Dict[str, List[str]] = {}
    with CHUNKS_PATH.open(encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            chunk = json.loads(line)
            doc_id = chunk.get("doc_id")
            if doc_id in manifest_forms:
                chunk_kinds.setdefault(doc_id, []).append(
                    str(chunk.get("chunk_kind") or "")
                )

    forms: List[Dict[str, Any]] = []
    for doc_id in sorted(manifest_forms):
        row = manifest_forms[doc_id]
        curated = FORMS[doc_id]
        source_path = row["source_path"]
        file_path = FINAL_DATABASE_DIR / source_path
        if not file_path.exists():
            raise SystemExit(f"missing original form file for {doc_id}: {file_path}")
        kinds = chunk_kinds.get(doc_id) or []
        if "form" not in kinds:
            raise SystemExit(f"form chunk missing for {doc_id}: kinds={kinds}")
        ext = (row.get("ext") or file_path.suffix or "").lower()
        if not ext.startswith("."):
            ext = "." + ext
        mime_type = mimetypes.guess_type(str(file_path))[0] or "application/octet-stream"
        degree = (row.get("degree") or "").strip()
        available = list(curated.get("available_degrees") or [degree])
        if degree and degree not in available:
            available.insert(0, degree)
        aliases = list(curated["aliases"])
        title = row["title"]
        forms.append(
            {
                "doc_id": doc_id,
                "title": title,
                "degree": degree,
                "available_degrees": available,
                "aliases": aliases,
                "file_ext": ext,
                "mime_type": mime_type,
                "source_path": source_path,
                "file_size_bytes": file_path.stat().st_size,
                "source_sha256": _sha256(file_path),
                "status": row.get("status") or "current",
                "year": row.get("year") or "",
                "version_group": curated.get("version_group"),
                "version_rank": curated.get("version_rank"),
                "version_label": curated.get("version_label"),
                "chunk_kinds": sorted(set(kinds)),
            }
        )

    return {
        "schema_version": 1,
        "description": (
            "Sidecar registry for university form attachments in chat. "
            "Generated by dataset-audit/build_forms_registry.py; manifest.csv "
            "and chunks.jsonl are not modified by this file."
        ),
        "form_count": len(forms),
        "forms": forms,
    }


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check",
        action="store_true",
        help="verify the existing registry is up to date instead of writing it",
    )
    args = parser.parse_args(argv)

    registry = build_registry()
    rendered = json.dumps(registry, ensure_ascii=False, indent=2) + "\n"
    if args.check:
        if not OUTPUT_PATH.exists():
            print(f"missing registry: {OUTPUT_PATH}")
            return 1
        if OUTPUT_PATH.read_text(encoding="utf-8") != rendered:
            print(f"registry is stale: {OUTPUT_PATH}")
            return 1
        print(f"forms registry OK: {registry['form_count']} forms ({OUTPUT_PATH})")
        return 0

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(rendered, encoding="utf-8")
    print(f"wrote {registry['form_count']} forms to {OUTPUT_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
