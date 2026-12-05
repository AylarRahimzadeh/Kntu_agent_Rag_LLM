from config import (
    DATABASE_URL,
    DB_MAX_OVERFLOW,
    DB_POOL_SIZE,
    DB_POOL_TIMEOUT,
)
from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker

# SQLite defaults (rollback journal + no wait) turn two concurrent chat turns
# into "database is locked" -> HTTP 500. Real-mode tests (promptfoo/JMeter with
# >1 worker) hit this immediately. WAL lets readers proceed while one writer
# commits, and busy_timeout makes the writer wait instead of failing.
# Phase 5: the same engine works for Postgres via DATABASE_URL; SQLite-only
# connect arguments/PRAGMAs are applied conditionally.
_IS_SQLITE = DATABASE_URL.startswith("sqlite")
_engine_kwargs = {
    "pool_size": DB_POOL_SIZE,
    "max_overflow": DB_MAX_OVERFLOW,
    "pool_timeout": DB_POOL_TIMEOUT,
}
if _IS_SQLITE:
    _engine_kwargs["connect_args"] = {"check_same_thread": False, "timeout": 30}
engine = create_engine(DATABASE_URL, **_engine_kwargs)


def _attach_db_metrics() -> None:
    """Phase 0: read-only pool/transaction instrumentation.

    Listener-only; it does not alter SQL, PRAGMAs, pool sizing or session
    behaviour. Imported lazily so a broken metrics module can never prevent the
    app (or the shipped DB) from starting.
    """
    try:
        from services import db_metrics

        db_metrics.attach(engine)
    except Exception:  # noqa: BLE001 — instrumentation must never break boot
        import logging

        logging.getLogger(__name__).warning("DB metrics disabled", exc_info=True)


_attach_db_metrics()


@event.listens_for(engine, "connect")
def _sqlite_pragmas(dbapi_connection, _connection_record) -> None:
    if not _IS_SQLITE:
        return
    cursor = dbapi_connection.cursor()
    try:
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA busy_timeout=10000")
        cursor.execute("PRAGMA synchronous=NORMAL")
    finally:
        cursor.close()

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    except Exception:
        # Phase 1: never leave a failed transaction for the pool reset to
        # discover implicitly; a caller's exception must roll back first.
        db.rollback()
        raise
    finally:
        db.close()


def ensure_schema() -> None:
    """Lightweight additive migration for the SQLite demo DB.

    `Base.metadata.create_all` only creates *missing tables* — it never alters
    existing ones. As the models gain columns (e.g. agent_mode, feedback,
    is_deleted), this adds any columns declared on the models that are absent
    from the current tables, so an existing kntu_rag.db keeps working without
    a wipe.

    Newly-added columns are backfilled with the model's Python-side default so
    rows created before the migration don't appear NULL to queries that filter
    on the new column (which would silently exclude them).
    """
    inspector = inspect(engine)
    existing_tables = set(inspector.get_table_names())
    with engine.begin() as conn:
        for table in Base.metadata.sorted_tables:
            if table.name not in existing_tables:
                continue  # handled by create_all
            existing_cols = {c["name"] for c in inspector.get_columns(table.name)}
            for column in table.columns:
                if column.name in existing_cols:
                    continue
                coltype = column.type.compile(engine.dialect)
                conn.execute(
                    text(f'ALTER TABLE {table.name} ADD COLUMN "{column.name}" {coltype}')
                )
                # Backfill scalar defaults so an existing row isn't invisible to
                # any new "WHERE col = X" filter (NULL doesn't match X).
                default = column.default
                if default is not None and getattr(default, "is_scalar", False):
                    value = default.arg
                    if isinstance(value, bool):
                        value = 1 if value else 0
                    conn.execute(
                        text(f'UPDATE {table.name} SET "{column.name}" = :v WHERE "{column.name}" IS NULL'),
                        {"v": value},
                    )

        # Compound indexes for the student stats + history queries (F8).
        try:
            conn.execute(text(
                "CREATE INDEX IF NOT EXISTS ix_chat_messages_session_role "
                "ON chat_messages (session_id, role)"
            ))
            conn.execute(text(
                "CREATE INDEX IF NOT EXISTS ix_chat_sessions_user_deleted_created "
                "ON chat_sessions (username, is_deleted, created_at)"
            ))
            conn.execute(text(
                "CREATE INDEX IF NOT EXISTS ix_chat_messages_turn_id "
                "ON chat_messages (turn_id)"
            ))
            # Phase 2: one event per (job, document, action). Legacy/manual
            # events have job_id NULL and are outside the partial index.
            conn.execute(text(
                "CREATE UNIQUE INDEX IF NOT EXISTS ux_document_index_events_job_doc_action "
                "ON document_index_events (job_id, document_id, action) "
                "WHERE job_id IS NOT NULL"
            ))
        except Exception:  # noqa: BLE001 — older SQLite may not support IF NOT EXISTS
            pass

        # Seed initial frequent_prompts if the table is empty
        try:
            count = conn.execute(text("SELECT COUNT(*) FROM frequent_prompts")).scalar()
            if count == 0:
                from config import SUGGESTED_QUESTIONS
                from datetime import datetime, timezone
                now_str = datetime.now(timezone.utc).isoformat()
                for idx, q in enumerate(SUGGESTED_QUESTIONS, start=1):
                    conn.execute(
                        text(
                            'INSERT INTO frequent_prompts (prompt_text, category, display_order, is_active, created_at, updated_at) '
                            'VALUES (:p, :c, :o, 1, :now, :now)'
                        ),
                        {"p": q, "c": "آیین‌نامه آموزشی", "o": idx, "now": now_str},
                    )
        except Exception:
            pass

