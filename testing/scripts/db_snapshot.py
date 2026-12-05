"""Read-only SQLite snapshot for the mock baseline.

Usage:
    python scripts/db_snapshot.py [out.json]

Opens the DB with ``mode=ro`` so it can run while the backend is up and never
writes to the file under test.
"""

from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path

DB = (
    Path(__file__).resolve().parents[2]
    / "KNTU-Agentic-RAG-Chatbot-main"
    / "backend"
    / "kntu_rag.db"
)

QUERIES = {
    "journal_mode": "PRAGMA journal_mode;",
    "busy_timeout": "PRAGMA busy_timeout;",
    "integrity_check": "PRAGMA integrity_check;",
    "foreign_key_check": "PRAGMA foreign_key_check;",
    "documents": "SELECT count(*) FROM documents;",
    "chat_sessions": "SELECT count(*) FROM chat_sessions;",
    "chat_messages": "SELECT count(*) FROM chat_messages;",
    "user_messages": "SELECT count(*) FROM chat_messages WHERE role='user';",
    "assistant_messages": "SELECT count(*) FROM chat_messages WHERE role='assistant';",
    "assistant_mock": "SELECT count(*) FROM chat_messages WHERE role='assistant' AND mock=1;",
    "assistant_empty": "SELECT count(*) FROM chat_messages WHERE role='assistant' AND (content IS NULL OR trim(content)='');",
    "orphan_messages": (
        "SELECT count(*) FROM chat_messages m "
        "LEFT JOIN chat_sessions s ON s.id=m.session_id WHERE s.id IS NULL;"
    ),
    "invalid_sources_json": (
        "SELECT count(*) FROM chat_messages WHERE sources IS NOT NULL AND json_valid(sources)=0;"
    ),
    "sessions_by_user": "SELECT username, count(*) FROM chat_sessions GROUP BY username ORDER BY 2 DESC;",
    "messages_by_agent_mode": (
        "SELECT coalesce(agent_mode,'(null)'), count(*) FROM chat_messages "
        "WHERE role='assistant' GROUP BY 1 ORDER BY 2 DESC;"
    ),
}


def main(argv: list[str]) -> int:
    uri = "file:{}?mode=ro".format(DB.as_posix())
    conn = sqlite3.connect(uri, uri=True, timeout=10)
    try:
        conn.execute("PRAGMA busy_timeout=5000;")
        out = {}
        for name, sql in QUERIES.items():
            rows = conn.execute(sql).fetchall()
            if name in ("sessions_by_user", "messages_by_agent_mode"):
                out[name] = rows
            else:
                out[name] = rows[0][0] if rows else None
        out["db_path"] = str(DB)
        out["db_bytes"] = DB.stat().st_size

        text = json.dumps(out, ensure_ascii=False, indent=2)
        print(text)
        if len(argv) > 1:
            Path(argv[1]).write_text(text, encoding="utf-8")
            print("wrote", argv[1], file=sys.stderr)
        return 0
    finally:
        conn.close()


if __name__ == "__main__":
    sys.exit(main(sys.argv))
