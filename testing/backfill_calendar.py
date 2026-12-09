# -*- coding: utf-8 -*-
"""Backfill the fixed ``calendar=jalali`` field into the manifest and JSONL.

Usage (from the repository root):
    python testing/backfill_calendar.py
    python testing/backfill_calendar.py --write --yes

Dry-run is the default.  ``--write`` requires ``--yes`` and creates a
timestamped backup before any file is replaced.  Only records with a
``doc_id`` are touched in ``knowledge/*.jsonl``; cross-ref/gold files are
left alone.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Tuple

ROOT = Path(__file__).resolve().parents[1]
DATASET = ROOT / "dataset-audit"
BACKEND = ROOT / "KNTU-Agentic-RAG-Chatbot-main" / "backend"
CALENDAR = "jalali"
BOM = b"\xef\xbb\xbf"


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _manifest_format(path: Path) -> Tuple[str, str]:
    raw = Path(path).read_bytes()
    encoding = "utf-8-sig" if raw.startswith(BOM) else "utf-8"
    crlf = raw.count(b"\r\n")
    lf = raw.count(b"\n") - crlf
    return encoding, ("\r\n" if crlf > lf else "\n")


def _read_manifest(path: Path) -> Tuple[List[str], List[Dict[str, str]]]:
    with Path(path).open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        return list(reader.fieldnames or []), [dict(row) for row in reader]


def _read_jsonl(path: Path) -> List[dict]:
    records = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if line.strip():
            value = json.loads(line)
            if isinstance(value, dict):
                records.append(value)
    return records


def _backup(manifest: Path, knowledge_dir: Path, backup_root: Path) -> Path:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_%f")
    backup_dir = Path(backup_root) / "calendar_{}".format(stamp)
    backup_dir.mkdir(parents=True, exist_ok=False)
    shutil.copy2(manifest, backup_dir / manifest.name)
    knowledge_backup = backup_dir / "knowledge"
    knowledge_backup.mkdir()
    for path in sorted(Path(knowledge_dir).glob("*.jsonl")):
        shutil.copy2(path, knowledge_backup / path.name)
    lines = []
    for path in sorted(backup_dir.rglob("*")):
        if path.is_file() and path.name != "SHA256SUMS.txt":
            lines.append(
                "{}  {}".format(
                    _sha256(path),
                    path.relative_to(backup_dir).as_posix(),
                )
            )
    (backup_dir / "SHA256SUMS.txt").write_text(
        "\n".join(lines) + "\n", encoding="utf-8", newline="\n"
    )
    return backup_dir


def _restore(backup_dir: Path, manifest: Path, knowledge_dir: Path) -> None:
    shutil.copy2(Path(backup_dir) / manifest.name, manifest)
    knowledge_backup = Path(backup_dir) / "knowledge"
    for path in sorted(knowledge_backup.glob("*.jsonl")):
        shutil.copy2(path, Path(knowledge_dir) / path.name)


def _set_reindex_pending() -> None:
    try:
        if str(BACKEND) not in sys.path:
            sys.path.insert(0, str(BACKEND))
        from services import settings_service

        settings_service.set_reindex_pending(True)
    except Exception:  # pragma: no cover - optional in tests
        pass


def _append_audit(path: Path, entry: dict) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry, ensure_ascii=False) + "\n")


def backfill(
    manifest_path: Path,
    knowledge_dir: Path,
    backup_root: Path,
    audit_log: Path,
    *,
    write: bool = False,
    actor: str = "calendar-backfill",
    set_reindex: bool = True,
) -> Dict[str, Any]:
    fieldnames, rows = _read_manifest(manifest_path)
    added_column = "calendar" not in fieldnames
    if added_column:
        fieldnames.append("calendar")

    invalid = [
        row.get("doc_id")
        for row in rows
        if row.get("calendar") not in (None, "", CALENDAR)
    ]
    if invalid:
        raise ValueError("non-jalali calendar values: {}".format(", ".join(invalid)))

    manifest_changed = sum(
        1 for row in rows if row.get("calendar") != CALENDAR
    )
    for row in rows:
        row["calendar"] = CALENDAR

    knowledge_changes: Dict[str, List[dict]] = {}
    knowledge_counts: Dict[str, int] = {}
    for path in sorted(Path(knowledge_dir).glob("*.jsonl")):
        records = _read_jsonl(path)
        touched = 0
        for record in records:
            if "doc_id" not in record:
                continue
            value = record.get("calendar")
            if value not in (None, "", CALENDAR):
                raise ValueError(
                    "non-jalali calendar in {}: {}".format(path.name, value)
                )
            if value != CALENDAR:
                record["calendar"] = CALENDAR
                touched += 1
        if touched:
            knowledge_changes[path.name] = records
            knowledge_counts[path.name] = touched

    changed = bool(manifest_changed or knowledge_changes)
    before = {
        "manifest": _sha256(manifest_path),
        **{
            "knowledge/{}".format(path.name): _sha256(path)
            for path in sorted(Path(knowledge_dir).glob("*.jsonl"))
        },
    }
    result: Dict[str, Any] = {
        "calendar": CALENDAR,
        "changed": changed,
        "dry_run": not write,
        "manifest": {
            "path": str(manifest_path),
            "rows": len(rows),
            "changed_rows": manifest_changed,
            "added_column": added_column,
        },
        "knowledge": knowledge_counts,
        "before": before,
        "reindex_pending": False,
    }
    if not changed:
        return result
    if not write:
        result["after"] = dict(before)
        return result

    backup_dir = _backup(manifest_path, knowledge_dir, backup_root)
    encoding, lineterminator = _manifest_format(manifest_path)
    staged: List[Tuple[Path, Path]] = []
    try:
        buffer = io.StringIO()
        writer = csv.DictWriter(
            buffer,
            fieldnames=fieldnames,
            lineterminator=lineterminator,
            extrasaction="ignore",
            restval="",
        )
        writer.writeheader()
        writer.writerows(rows)
        manifest_tmp = manifest_path.with_name(manifest_path.name + ".tmp")
        manifest_tmp.write_text(
            buffer.getvalue(), encoding=encoding, newline=""
        )
        staged.append((manifest_tmp, manifest_path))
        for name, records in knowledge_changes.items():
            path = Path(knowledge_dir) / name
            tmp = path.with_name(path.name + ".tmp")
            tmp.write_text(
                "".join(
                    json.dumps(record, ensure_ascii=False) + "\n"
                    for record in records
                ),
                encoding="utf-8",
                newline="\n",
            )
            staged.append((tmp, path))
        for tmp, path in staged:
            tmp.replace(path)
    except Exception:
        _restore(backup_dir, manifest_path, knowledge_dir)
        for tmp, _path in staged:
            try:
                tmp.unlink()
            except OSError:
                pass
        raise

    after = {
        "manifest": _sha256(manifest_path),
        **{
            "knowledge/{}".format(path.name): _sha256(path)
            for path in sorted(Path(knowledge_dir).glob("*.jsonl"))
        },
    }
    entry = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "actor": actor,
        "calendar": CALENDAR,
        "manifest_changed_rows": manifest_changed,
        "knowledge_changes": knowledge_counts,
        "backup_dir": str(backup_dir),
        "before": before,
        "after": after,
    }
    _append_audit(audit_log, entry)
    if set_reindex:
        _set_reindex_pending()
        result["reindex_pending"] = True
    result.update({"after": after, "backup_dir": str(backup_dir), "audit_log": str(audit_log)})
    return result


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Backfill calendar=jalali (dry-run by default)")
    parser.add_argument("--manifest", type=Path, default=DATASET / "manifest.csv")
    parser.add_argument("--knowledge-dir", type=Path, default=DATASET / "knowledge")
    parser.add_argument("--backup-root", type=Path, default=DATASET / "backups")
    parser.add_argument(
        "--audit-log",
        type=Path,
        default=DATASET / "audit" / "calendar_backfill.jsonl",
    )
    parser.add_argument("--actor", default="calendar-backfill")
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--yes", action="store_true")
    parser.add_argument("--no-reindex-flag", action="store_true")
    args = parser.parse_args(argv)

    if args.write and not args.yes:
        print("--write requires --yes; no files were changed", file=sys.stderr)
        return 2

    result = backfill(
        args.manifest,
        args.knowledge_dir,
        args.backup_root,
        args.audit_log,
        write=args.write,
        actor=args.actor,
        set_reindex=not args.no_reindex_flag,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
