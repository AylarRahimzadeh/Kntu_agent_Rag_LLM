# فاز ۵ — اجرای اختیاری Postgres و چند worker

پیش‌فرض پروژه همچنان **SQLite + یک worker** است. این سند مسیر اختیاری چند-worker/Postgres را توضیح می‌دهد.

## ۱) فعال‌سازی چند worker روی SQLite

```powershell
$env:TOKEN_QUOTA_BACKEND = "db"       # quota مشترک در جدول token_usage_daily
$env:CHAT_DAILY_TOKEN_QUOTA = "1000000"
$env:KNTU_DATA_DIR = "D:\data\kntu"   # اختیاری: مسیر DB و state
cd KNTU-Agentic-RAG-Chatbot-main\backend
.\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000 --workers 2
```

- `TOKEN_QUOTA_BACKEND=memory` (پیش‌فرض) برای تک‌worker است.
- `db` برای چند worker ضروری است؛ بدون آن هر worker سهمیهٔ جدا دارد.
- `chat_guard` (admission/rate-limit) و metrics هنوز per-process هستند؛ برای چند worker باید در آینده shared شوند یا آگاهانه پذیرفته شوند.
- `rag_settings.json` / `users_state.json` / `index_state.json` روی دیسک مشترک همان host هستند؛ برای چند host باید storage مشترک/NFS یا DB-backed settings داشته باشید.

## ۲) Postgres

```powershell
# ۱. دیتابیس
docker compose -f deploy/postgres/docker-compose.yml up -d

# ۲. درایور
pip install -r project-audit/phase5/requirements-postgres.txt

# ۳. متغیرها
$env:DATABASE_URL = "postgresql+psycopg2://kntu:change-me@127.0.0.1:5432/kntu"
$env:TOKEN_QUOTA_BACKEND = "db"
$env:KNTU_DATA_DIR = "D:\data\kntu"

# ۴. انتقال داده از SQLite
python project-audit/phase5/migrate_sqlite_to_postgres.py `
  --source "sqlite:///KNTU-Agentic-RAG-Chatbot-main/backend/kntu_rag.db" `
  --target "$env:DATABASE_URL"

# ۵. اجرا
python -m uvicorn main:app --workers 2 --port 8000
```

`DATABASE_URL` جای پیش‌فرض SQLite را می‌گیرد؛ SQLite-only PRAGMA/connect_args فقط برای dialect=`sqlite` اعمال می‌شوند. ایندکس یکتای «یک job RUNNING» برای Postgres هم با `postgresql_where` ساخته می‌شود.

### Health/Readiness

- `GET /healthz` → liveness (بدون DB/شبکه)
- `GET /readyz` → DB + schema؛ ۲۰۰ یا 503 (engine RAG عمداً چک نمی‌شود تا تونل کند، rollout را نشکند)

## ۳) محدودیت‌های تأییدشده در این محیط

- Docker daemon در این ماشین اجرا نبود؛ بنابراین Postgres **واقعی اجرا نشد**.
- DDL برای dialect Postgres کامپایل و بررسی شد (`postgres_ddl_check.py`).
- اسکریپت مهاجرت با target دوم SQLite تست شد (همهٔ ۱۵ جدول + counts).
- برای تأیید نهایی Postgres، Docker را روشن کنید و مراحل بالا را اجرا کنید؛ سپس `readyz` و یک smoke chat.

## ۴) بازگشت

- برای SQLite: `DATABASE_URL` و `TOKEN_QUOTA_BACKEND` را حذف/خالی کنید.
- برای حذف Postgres: compose را down کنید (volume را فقط در صورت نیاز پاک کنید).
- بکاپ قبل از مهاجرت: `project-audit/phase0/backups/20261126T185933Z/`.
