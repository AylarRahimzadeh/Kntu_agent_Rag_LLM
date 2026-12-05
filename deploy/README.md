# Optional PostgreSQL deployment

The application defaults to a single-process SQLite database, which is sufficient for the offline
demo and thesis evaluation. For multi-worker deployments, use the compose file in this folder:

```powershell
cd deploy\postgres
docker compose up -d
```

Then set in `KNTU-Agentic-RAG-Chatbot-main/backend/.env`:

```ini
DATABASE_URL=postgresql+psycopg2://kntu:kntu@127.0.0.1:5432/kntu
TOKEN_QUOTA_BACKEND=db
```

Install the PostgreSQL driver in the backend virtualenv (`psycopg2-binary`). The migration and
verification scripts referenced by the thesis audit are in `project-audit/phase5/`; they are
historical reports and are not required for the default SQLite mode.
