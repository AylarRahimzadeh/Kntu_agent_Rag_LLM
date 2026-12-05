# فاز ۳ — طرح Migration و Backfill (قبل از اجرا)

**DB:** `KNTU-Agentic-RAG-Chatbot-main/backend/kntu_rag.db`  
**بکاپ:** `project-audit/phase0/backups/20261125T174433Z/kntu_rag.db` (integrity=ok، ۱٬۱۰۵٬۹۲۰ بایت)  
**Snapshot قبل:** `project-audit/phase3/results/db-snapshot-pre-migration.json`  
**وضعیت داده:** ۱۰۱ session، ۲۲۴ پیام (۱۱۴ user، ۱۱۰ assistant)، ۱ assistant خالی، ۲۲ سند

## تغییرات Schema (افزودنی)

| # | تغییر | نوع | Backfill |
| ---: | :--- | :--- | :--- |
| ۱ | جدول `chat_turns` | جدول جدید | **دارد** (۱۱۰ turn از ۱۱۰ assistant موجود) |
| ۲ | ستون `chat_messages.turn_id` | `INTEGER NULL` + index | **دارد** (اتصال هر assistant به turn خودش) |
| ۳ | index `ix_chat_messages_turn_id` | index جدید | ندارد |
| ۴ | index `ix_chat_turns_session_status` | index جدید | ندارد |

ستون `turn_id` روی **assistant message** ست می‌شود؛ پیام کاربر از طریق `chat_turns.user_message_id` به turn وصل است. این انتخاب باعث می‌شود retry همان پیام کاربر را دوباره استفاده کند بدون بازنویسی مالکیت.

## طرح Backfill (قطعی و idempotent)

برای هر assistant با `turn_id IS NULL` (به ترتیب id):

1. نزدیک‌ترین پیام `user` قبلی در همان session (`id < assistant.id`) پیدا شود.
2. یک ردیف `chat_turns` ساخته شود:
   - `session_id` = session پیام
   - `user_message_id` = پیام کاربر پیدا‌شده (در دادهٔ فعلی برای هر ۱۱۰ ردیف موجود است)
   - `status` = `complete` اگر محتوای assistant غیرخالی باشد، وگرنه `unknown`
   - `attempt_no` = ۱
   - `retry_of_turn_id` = NULL
   - `started_at` = زمان پیام کاربر (یا assistant اگر پیدا نشد)
   - `finished_at` = زمان assistant
   - `model`, `prompt_tokens`, `completion_tokens` = مقادیر assistant
3. `chat_messages.turn_id` همان assistant = id turn جدید.

**آمار پیش‌بینی‌شده:**

| مورد | تعداد |
| :--- | ---: |
| turn ساخته‌شده | ۱۱۰ |
| status=`complete` | ۱۰۹ |
| status=`unknown` (ردیف خالی) | ۱ |
| assistant بدون user قبلی | ۰ (همه ۱۱۰ جفت پیدا شدند) |

- اجرای دوباره هیچ turn تکراری نمی‌سازد (شرط `turn_id IS NULL`).
- ردیف خالی قدیمی `unknown` می‌گیرد و در UI پنهان می‌شود؛ برای تحلیل «پاسخ کامل» شمرده نمی‌شود.

## ترتیب اجرا

1. بکاپ (انجام شد).
2. `Base.metadata.create_all` + `ensure_schema` (جدول/ستون/index).
3. اجرای `project-audit/phase3/backfill_chat_turns.py --db <target>` (اول sandbox، سپس live).
4. اعتبارسنجی: integrity، FK، تعداد turnها/statusها، شمارش پیام‌ها بدون تغییر، نمونه‌های empty → unknown.
5. در صورت خطا: توقف و restore از بکاپ.

## Rollback

- restore بکاپ؛ یا `DROP INDEX`ها، `ALTER TABLE chat_messages DROP COLUMN turn_id` (SQLite ≥3.35)، `DROP TABLE chat_turns`.
- هیچ پیام/سند/جلسه‌ای حذف یا بازنویسی نمی‌شود.

## خارج از دامنه

- مدل/embedding/reranker/GPU/LLM، RLock موتور، pool/WAL/busy_timeout/worker.
- تغییر زمان‌بندی/متن پیام‌های تاریخی.
