# فاز ۲ — طرح Migration و Backfill (قبل از اجرا)

**DB:** `KNTU-Agentic-RAG-Chatbot-main/backend/kntu_rag.db`  
**بکاپ:** `project-audit/phase0/backups/20261125T173548Z/kntu_rag.db` (سازگار با `sqlite3.backup`، integrity=ok)  
**Snapshot قبل:** `project-audit/phase2/results/db-snapshot-pre-migration.json`  
**وضعیت داده:** ۲۲ سند، ۱۳۲ رخداد ایندکس، ۱۰۱ session، ۲۲۴ پیام

## تغییرات Schema (همه افزودنی)

| # | تغییر | نوع | Backfill |
| ---: | :--- | :--- | :--- |
| ۱ | جدول `reindex_jobs` | جدول جدید | ندارد (خالی شروع می‌شود) |
| ۲ | جدول `reindex_items` | جدول جدید | ندارد (خالی شروع می‌شود) |
| ۳ | ستون `document_index_events.job_id` | `INTEGER NULL` + index | **ندارد**؛ ۱۳۲ رخداد قدیمی با `NULL` می‌مانند |
| ۴ | partial unique index `ux_reindex_jobs_running` روی `reindex_jobs(status) WHERE status='RUNNING'` | index جدید | ندارد |
| ۵ | unique index `ux_reindex_items_job_doc` روی `(job_id, document_id)` | index جدید | ندارد |
| ۶ | partial unique index روی `(job_id, document_id, action) WHERE job_id IS NOT NULL` | index جدید | ندارد؛ رخدادهای قدیمی `job_id=NULL` از قید خارج‌اند |

- جدول‌ها با `Base.metadata.create_all` و ستون/index با `ensure_schema()` ساخته می‌شوند (همان الگوی additive فعلی پروژه).
- هیچ ستون موجودی تغییر نوع/حذف نمی‌شود و هیچ ردیفی بازنویسی نمی‌شود.
- `job_id` برای داده‌های تاریخی `NULL` است؛ گزارش‌های قبلی دست‌نخورده می‌مانند.

## طرح Backfill

**لازم نیست.** دلیل:

1. دو جدول کاملاً جدیدند و از صفر شروع می‌کنند.
2. `job_id` nullable است و رخدادهای تاریخی بدون job معنادار هستند.
3. ایندکس‌های unique جدید با `WHERE job_id IS NOT NULL` فقط ردیف‌های jobهای جدید را کنترل می‌کنند.

تنها «backfill نمایشی» اختیاری: هیچ `ReindexItem` برای ۲۲ سند فعلی ساخته نمی‌شود. اولین job جدید همهٔ اسناد markdown را دوباره در صف می‌گذارد.

## ترتیب اجرا

1. بکاپ (انجام شد).
2. `Base.metadata.create_all(bind=engine)` روی DB زنده.
3. `ensure_schema()` برای افزودن `job_id` و indexها.
4. اعتبارسنجی: `PRAGMA integrity_check`، `foreign_key_check`، شمارش جداول قبلی (۲۲/۱۳۲/۱۰۱/۲۲۴) و وجود جداول/indexهای جدید.
5. در صورت خطا: توقف، restore از بکاپ، گزارش.

## Rollback

- مسیر ترجیحی: restore بکاپ (DB در حالت بسته).
- SQL دستی: `DROP INDEX`های جدید، `DROP TABLE reindex_items; DROP TABLE reindex_jobs;` و در صورت نیاز حذف ستون `job_id` (SQLite ≥3.35). داده‌های قبلی تحت تأثیر نیستند.

## خارج از دامنه

- تغییر `foreign_keys`، pool، WAL، busy_timeout، worker.
- تغییر مدل/embedding/reranker/GPU/LLM/RLock موتور.
- حذف یا بازنویسی رخدادهای تاریخی.
