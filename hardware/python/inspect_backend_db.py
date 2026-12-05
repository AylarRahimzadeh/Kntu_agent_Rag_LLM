"""Read-only inspection of the backend SQLite database.

Prints the ingestion jobs (with their raw/approved Markdown paths) and the
Document rows (which files the product layer believes it owns).  Used to plan
safe de-duplication and corpus conversion.

Usage:
    uv run --python 3.11 python hardware/python/inspect_backend_db.py
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DB = ROOT / "KNTU-Agentic-RAG-Chatbot-main" / "backend" / "kntu_rag.db"


def main() -> int:
    if not DB.exists():
        raise SystemExit(f"missing {DB}")
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    try:
        print("== documents ==")
        for row in con.execute(
            "select id, filename, original_name, file_type, status, remote_doc_id "
            "from documents order by id"
        ):
            print(dict(row))
        print("\n== ingestion_jobs ==")
        for row in con.execute(
            "select id, original_filename, status, raw_md_path, approved_md_path, "
            "regulation_title from ingestion_jobs order by id"
        ):
            print(dict(row))
    finally:
        con.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
