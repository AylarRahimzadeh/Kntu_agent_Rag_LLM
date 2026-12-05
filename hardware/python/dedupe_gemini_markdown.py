"""De-duplicate the Gemini Markdown conversions stored by the backend.

The web app writes several copies of the same document:

* ``ingestion/job_<id>/raw.md``      - first Gemini output
* ``ingestion/job_<id>/approved.md`` - officer-reviewed copy
* ``<uuid>.md``                      - direct Markdown upload / document row

This script maps every Markdown file to the PDF it came from (by the SHA-256
of the uploaded ``original.pdf``), chooses one canonical copy per PDF, and
either reports the plan (default) or applies it:

    uv run python hardware/python/dedupe_gemini_markdown.py
    uv run python hardware/python/dedupe_gemini_markdown.py --apply

Apply mode:
  1. backs up the DB and all Markdown files to a timestamped zip,
  2. moves the winner to ``uploaded_docs/corpus/<pdf_stem>.md``,
  3. moves the losing copies to ``uploaded_docs/_dedup_backup/<stamp>/``,
  4. updates ``ingestion_jobs`` and ``documents`` paths to the canonical copy.

Ranking policy: reviewed ``approved.md`` wins over ``raw.md``; within the same
kind, the newest file wins; the longest file is the final tie-breaker.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sqlite3
import zipfile
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "KNTU-Agentic-RAG-Chatbot-main" / "backend"
UPLOADS = BACKEND / "uploaded_docs"
DB = BACKEND / "kntu_rag.db"
CORPUS = UPLOADS / "corpus"
REPORT = ROOT / "hardware" / "data" / "dedupe_report.json"

FRONTMATTER = re.compile(r"\A---\s*\n.*?\n---\s*\n", re.DOTALL)
SPACE = re.compile(r"\s+")


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def body(text: str) -> str:
    return FRONTMATTER.sub("", text).strip()


def norm(text: str) -> str:
    return SPACE.sub(" ", body(text)).strip()


@dataclass
class Candidate:
    path: Path
    kind: str                 # approved | raw | uuid | unmapped
    job_id: int | None = None
    doc_id: int | None = None
    pdf_stem: str | None = None
    chars: int = 0
    mtime: float = 0.0
    content_sha: str = ""

    def rank(self) -> tuple:
        kind_rank = {"approved": 0, "raw": 1, "uuid": 2, "unmapped": 3}[self.kind]
        return (kind_rank, -self.mtime, -self.chars)


@dataclass
class Group:
    key: str
    pdf_stem: str
    candidates: list[Candidate] = field(default_factory=list)
    winner: Candidate | None = None

    def choose(self) -> Candidate | None:
        usable = [c for c in self.candidates if c.chars > 200]
        if not usable:
            return None
        return sorted(usable, key=lambda c: c.rank())[0]


def read_candidate(path: Path, kind: str, **kwargs) -> Candidate | None:
    if not path.exists() or not path.is_file():
        return None
    text = path.read_text(encoding="utf-8", errors="replace")
    n = norm(text)
    if not n:
        return None
    return Candidate(
        path=path,
        kind=kind,
        chars=len(n),
        mtime=path.stat().st_mtime,
        content_sha=hashlib.sha256(n.encode("utf-8")).hexdigest()[:12],
        **kwargs,
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true", help="move files and update the DB")
    parser.add_argument("--keep-backup", action="store_true", help="keep the backup zip after success")
    args = parser.parse_args()

    if not DB.exists():
        raise SystemExit(f"missing {DB}")

    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row

    final_by_hash: dict[str, str] = {}
    for pdf in sorted((ROOT / "final_database").rglob("*.pdf")):
        final_by_hash.setdefault(sha256(pdf), pdf.stem)

    groups: dict[str, Group] = {}
    candidates: list[Candidate] = []

    # 1) Ingestion jobs.
    for row in con.execute(
        "select id, original_filename, pdf_path, raw_md_path, approved_md_path from ingestion_jobs"
    ):
        job_id = row["id"]
        pdf_path = Path(row["pdf_path"]) if row["pdf_path"] else None
        pdf_stem = None
        key = f"job:{job_id}"
        if pdf_path and pdf_path.exists():
            h = sha256(pdf_path)
            pdf_stem = final_by_hash.get(h)
            if pdf_stem:
                key = f"pdf:{h}"
        for kind, raw_path in (("approved", row["approved_md_path"]), ("raw", row["raw_md_path"])):
            if not raw_path:
                continue
            cand = read_candidate(Path(raw_path), kind, job_id=job_id, pdf_stem=pdf_stem)
            if cand:
                candidates.append(cand)
                groups.setdefault(key, Group(key=key, pdf_stem=pdf_stem or "")).candidates.append(cand)

    # 2) Direct Markdown document rows.
    for row in con.execute("select id, filename, original_name, file_type, status from documents"):
        if row["file_type"] not in ("markdown", "md"):
            continue
        path = UPLOADS / row["filename"]
        original = Path(row["original_name"] or "").stem
        pdf_stem = original if original else None
        key = f"doc:{row['id']}"
        if pdf_stem:
            for h, stem in final_by_hash.items():
                if stem == pdf_stem:
                    key = f"pdf:{h}"
                    pdf_stem = stem
                    break
        cand = read_candidate(path, "uuid", doc_id=row["id"], pdf_stem=pdf_stem)
        if cand:
            candidates.append(cand)
            groups.setdefault(key, Group(key=key, pdf_stem=pdf_stem or "")).candidates.append(cand)

    # 3) Markdown files not referenced by the DB.
    referenced = {str(c.path.resolve()).lower() for c in candidates}
    for path in sorted(UPLOADS.rglob("*.md")):
        if str(path.resolve()).lower() in referenced:
            continue
        if "_dedup_backup" in path.parts or "corpus" in path.parts:
            continue
        cand = read_candidate(path, "unmapped")
        if not cand:
            continue
        key = f"content:{cand.content_sha}"
        candidates.append(cand)
        groups.setdefault(key, Group(key=key, pdf_stem="")).candidates.append(cand)

    plan = []
    for key, group in sorted(groups.items()):
        winner = group.choose()
        group.winner = winner
        losers = [c for c in group.candidates if winner and c.path != winner.path]
        plan.append(
            {
                "key": key,
                "pdf_stem": group.pdf_stem,
                "canonical": f"corpus/{group.pdf_stem}.md" if group.pdf_stem else None,
                "winner": None if winner is None else {
                    "path": str(winner.path.relative_to(UPLOADS)),
                    "kind": winner.kind,
                    "chars": winner.chars,
                    "mtime": datetime.fromtimestamp(winner.mtime).isoformat(timespec="seconds"),
                },
                "losers": [
                    {
                        "path": str(c.path.relative_to(UPLOADS)),
                        "kind": c.kind,
                        "chars": c.chars,
                        "mtime": datetime.fromtimestamp(c.mtime).isoformat(timespec="seconds"),
                    }
                    for c in losers
                ],
            }
        )

    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps({"groups": plan, "applied": False}, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"groups={len(plan)}")
    for item in plan:
        w = item["winner"]
        if not w:
            print(f"  EMPTY {item['key']} ({len(item['losers'])} files)")
            continue
        print(f"  {item['key']} -> {w['path']} [{w['kind']}, {w['chars']} chars]")
        print(f"      canonical: {item['canonical'] or '(not a PDF)'}")
        for loser in item["losers"]:
            print(f"      drop {loser['path']} [{loser['kind']}, {loser['chars']}]")

    if not args.apply:
        print(f"report written to {REPORT} (dry-run; pass --apply to execute)")
        con.close()
        return 0

    # ---- Apply ----
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup_dir = UPLOADS / "_dedup_backup" / stamp
    backup_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(DB, backup_dir / "kntu_rag.db.bak")

    zip_path = UPLOADS / "_dedup_backup" / f"markdown-backup-{stamp}.zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for path in sorted(UPLOADS.rglob("*.md")):
            if "_dedup_backup" in path.parts:
                continue
            zf.write(path, path.relative_to(UPLOADS).as_posix())

    CORPUS.mkdir(parents=True, exist_ok=True)

    # old absolute path -> canonical absolute path, for DB updates.
    old_to_canonical: dict[str, Path] = {}
    canonical_by_group: dict[str, Path] = {}
    for key, group in groups.items():
        if not group.pdf_stem or group.winner is None:
            continue
        canonical = (CORPUS / f"{group.pdf_stem}.md").resolve()
        canonical_by_group[key] = canonical
        for cand in group.candidates:
            old_to_canonical[str(cand.path.resolve()).lower()] = canonical

    moved = 0
    for key, group in groups.items():
        winner = group.winner
        if winner is None:
            continue
        if group.pdf_stem:
            canonical = canonical_by_group[key]
            canonical.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(winner.path), str(canonical))
        # Losers always go to the backup, preserving their relative path.
        for cand in group.candidates:
            if cand.path == winner.path:
                continue
            dst = backup_dir / cand.path.relative_to(UPLOADS)
            dst.parent.mkdir(parents=True, exist_ok=True)
            if cand.path.exists():
                shutil.move(str(cand.path), str(dst))
                moved += 1

    # Update DB paths that now point at a moved file (winner or loser).
    with con:
        for row in con.execute("select id, raw_md_path, approved_md_path from ingestion_jobs"):
            updates = {}
            for column in ("raw_md_path", "approved_md_path"):
                value = row[column]
                if not value:
                    continue
                canonical = old_to_canonical.get(str(Path(value).resolve()).lower())
                if canonical is not None:
                    updates[column] = str(canonical)
            if updates:
                sets = ", ".join(f"{k}=?" for k in updates)
                con.execute(f"update ingestion_jobs set {sets} where id=?", (*updates.values(), row["id"]))
        for row in con.execute("select id, filename from documents"):
            value = row["filename"]
            if not value:
                continue
            canonical = old_to_canonical.get(str((UPLOADS / value).resolve()).lower())
            if canonical is not None:
                rel = canonical.relative_to(UPLOADS.resolve()).as_posix()
                con.execute("update documents set filename=? where id=?", (rel, row["id"]))
    con.close()

    if not args.keep_backup:
        shutil.rmtree(backup_dir, ignore_errors=True)
        zip_path.unlink(missing_ok=True)

    REPORT.write_text(
        json.dumps(
            {
                "groups": plan,
                "applied": True,
                "stamp": stamp,
                "moved": moved,
                "backup_zip": str(zip_path) if args.keep_backup else None,
                "backup_dir": str(backup_dir) if args.keep_backup else None,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"applied: moved={moved} canonical={len(canonical_by_group)} backup={'kept' if args.keep_backup else 'deleted'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
