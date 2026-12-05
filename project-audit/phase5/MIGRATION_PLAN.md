# فاز ۵ — طرح Migration (قبل از اجرا)

**DB:** `KNTU-Agentic-RAG-Chatbot-main/backend/kntu_rag.db`  
**بکاپ:** `project-audit/phase0/backups/20261126T185933Z/kntu_rag.db`  
**Snapshot:** `project-audit/phase5/results/db-snapshot-pre-migration.json`  
**وضعیت:** ۲۲ سند، ۱۰۱ session، ۲۲۴ پیام، ۱۱۰ turn، ۱۳۲ event

## تغییر Schema

| # | تغییر | نوع | Backfill |
| ---: | :--- | :--- | :--- |
| ۱ | جدول `token_usage_daily` | جدول جدید (quota مشترک، opt-in) | **ندارد** |
| ۲ | index `ix_...` روی `day` | index جدید | ندارد |

- `token_usage_daily(username, day)` کلید مرکب؛ `used_tokens`, `reserved_tokens`, `updated_at`.
- تنها وقتی `TOKEN_QUOTA_BACKEND=db` استفاده می‌شود؛ پیش‌فرض `memory` بدون تغییر رفتار.
- هیچ ستون/جدول موجودی تغییر نمی‌کند؛ هیچ ردیفی بازنویسی نمی‌شود.
- ستون‌های تاریخچه/چت/اسناد دست‌نخورده.

## Backfill

**لازم نیست.** اولین `reserve` برای هر کاربر/روز، ردیف را با `used_tokens = committed_usage` (از پیام‌های assistant همان روز) می‌سازد. مهاجرت از backend حافظه به db در میانهٔ روز، مصرف قبلی را از DB بازسازی می‌کند.

## اجرا

1. بکاپ (انجام شد).
2. `Base.metadata.create_all` + `ensure_schema` (با `project-audit/phase2/apply_schema.py` روی live).
3. اعتبارسنجی: integrity، counts قبلی، وجود جدول.
4. برای Postgres: `migrate_sqlite_to_postgres.py` + راهنمای `POSTGRES.md` (خارج از اجرای پیش‌فرض).

## Rollback

- restore بکاپ؛ یا `DROP TABLE token_usage_daily`.
- هیچ داده‌ای از دست نمی‌رود.

## خارج از دامنه

- مهاجرت اجباری به Postgres، تغییر پیش‌فرض pool/WAL/worker.
- تغییر مدل/embedding/reranker/GPU/LLM/RLock.
