# گزارش فاز ۵ — چند worker، quota مشترک، Postgres و health/readiness

**تاریخ:** ۲۶ نوامبر ۲۰۲۶  
**دامنه:** فاز ۵ (اختیاری) رودمپ `SQLITE_REFACTOR_ROADMAP.md`  
**وضعیت:** فاز ۵ به‌صورت **enablement اختیاری** اجرا شد؛ پیش‌فرض پروژه همچنان SQLite + یک worker است. **هیچ commit ای انجام نشد.**

---

## ۰) خلاصهٔ پیش از اجرا

| مورد | مقدار |
| :--- | :--- |
| هدف | مسیر چند worker/Postgres، quota مشترک، health/readiness، بدون شکستن SQLite |
| migration | فقط جدول جدید `token_usage_daily` (بدون backfill) |
| بکاپ | `project-audit/phase0/backups/20261126T185933Z/` |
| طرح | `project-audit/phase5/MIGRATION_PLAN.md` |
| خارج از دامنه | مدل/embedding/reranker/GPU/LLM/RLock؛ تغییر پیش‌فرض pool/WAL/worker |

---

## ۱) تغییرات (فایل، تابع، خط، مشکل، دلیل)

| فایل | تابع/خط | مشکل قبلی | تغییر | دلیل |
| :--- | :--- | :--- | :--- | :--- |
| `config.py` | ۱۵–۳۷ | DB/state سخت‌کد | `DATABASE_URL`/`KNTU_DATA_DIR`/مسیرهای state از env | deployment چند محیطی و Postgres |
| `database.py` | ۱۶–۲۴، ۴۸–۵۱ | connect_args/PRAGMA مخصوص SQLite | ساخت engine dialect-aware؛ PRAGMA فقط SQLite | Postgres بدون خطا |
| `models.py` | `TokenUsageDaily` ۲۲۱ | quota فقط حافظه | جدول `(username, day)` با used/reserved | quota مشترک بین workerها |
| همان | `ReindexJob` index ۱۱۵ | partial index فقط SQLite | `postgresql_where` هم اضافه شد | قفل «یک job RUNNING» روی Postgres |
| `services/token_budget.py` | `_reserve_db` ۱۲۴، `_settle_db` ۱۸۵، `reserve` ۲۳۶ | quota per-process | `TOKEN_QUOTA_BACKEND=db` با UPDATE اتمیک | جلوگیری از over-quota چند worker |
| `main.py` | `healthz` ۱۲۱، `readyz` ۱۲۷ | probe استاندارد نبود | liveness + readiness (DB/schema) | rollout/load balancer |
| `project-audit/phase5/migrate_sqlite_to_postgres.py` | جدید | ابزار مهاجرت نبود | کپی همهٔ جدول‌ها + sequence reset + verification | مسیر Postgres |
| `deploy/postgres/docker-compose.yml` | جدید | — | Postgres 16 اختیاری | deployment |
| `project-audit/phase5/POSTGRES.md` | جدید | — | دستورالعمل کامل | عملیاتی |

**پیش‌فرض‌ها تغییر نکردند:** `TOKEN_QUOTA_BACKEND=memory`، SQLite، یک worker، pool/WAL/busy_timeout فعلی.

---

## ۲) Migration

| تغییر | Backfill |
| :--- | :--- |
| جدول `token_usage_daily(username, day, used_tokens, reserved_tokens, updated_at)` | **ندارد**؛ اولین reserve ردیف را با `used_tokens = committed_usage` می‌سازد |
| index روی `day` | ندارد |

- روی DB زنده اعمال شد: جدول موجود، ۰ ردیف.
- داده‌های قبلی بدون تغییر: ۲۲ سند، ۱۰۱ session، ۲۲۴ پیام، ۱۱۰ turn، ۱۳۲ event؛ `integrity=ok`.

---

## ۳) شواهد

### ۳.۱ quota مشترک DB (sandbox)

`quota_verify.py`:

| بررسی | نتیجه |
| :--- | :--- |
| دو reserve هم‌زمان با سقف ۱۵۰۰۰ | **200 + 429** |
| settle | `used=300`، `reserved=0` |

### ۳.۲ دو worker واقعی (SQLite)

`phase5_verify.py` — uvicorn `--workers 2`:

| بررسی | نتیجه |
| :--- | :--- |
| `/healthz` | 200 |
| `/readyz` | 200؛ `database=true`، `schema=true`، `quota_backend=db`، `dialect=sqlite` |
| دو `/query` هم‌زمان کاربر student (quota=11024) | **200 + 429** (quota مشترک DB) |
| ردیف quota | `used_tokens=270`، `reserved=0` |
| stream کاربر دیگر | 200؛ `meta→token→done` |
| worker boot | `Started server process=2`، `Application startup complete=2` |
| `database is locked` | ۰ |

### ۳.۳ Postgres

| بررسی | نتیجه |
| :--- | :--- |
| کامپایل DDL برای dialect `postgresql` | ✅ ۱۵ جدول؛ `token_usage_daily`، `chat_turns`، partial index `WHERE status='RUNNING'` |
| اسکریپت مهاجرت با target دوم SQLite | ✅ همهٔ ۱۵ جدول؛ counts برابر (۲۲/۲۲۴/۱۱۰/۱۳۲…) |
| اجرای واقعی Postgres | ❌ **تست نشد** — Docker daemon در این ماشین در حال اجرا نبود و درایور `psycopg2` نصب نیست |

**دستورالعمل کامل:** `project-audit/phase5/POSTGRES.md`  
**درایور اختیاری:** `project-audit/phase5/requirements-postgres.txt`

### ۳.۴ Regression

| تست | نتیجه |
| :--- | :---: |
| ۷ فایل تست موجود | ✅ |
| `phase3_verify.py` | ✅ |
| `recovery_verify.py` | ✅ |
| `quota_verify.py` | ✅ |
| `postgres_ddl_check.py` | ✅ |
| migration (SQLite→SQLite) | ✅ |

---

## ۴) تصمیم نهایی

| موضوع | تصمیم |
| :--- | :--- |
| پیش‌فرض deployment | **SQLite + ۱ worker** (بدون تغییر) |
| چند worker روی SQLite | ممکن است با `TOKEN_QUOTA_BACKEND=db`؛ admission/rate-limit/metrics هنوز per-worker است |
| Postgres | مسیر آماده است ولی در این محیط runtime-test نشد؛ فقط با نیاز واقعی و پس از تست Docker |
| settings pool/WAL | بدون تغییر؛ فاز ۴ شاهدی برای تغییر نداد |

---

## ۵) محدودیت‌ها و نکات

1. **Postgres واقعی تست نشد** (Docker daemon off، بدون `psycopg2`). DDL و migration logic تست شده‌اند.
2. **state فایل‌ها** (`rag_settings.json`, `users_state.json`, `index_state.json`) بین hostها مشترک نیستند؛ برای چند host نیاز به storage مشترک یا DB-backed settings.
3. **chat_guard / observability / db_metrics** per-process هستند؛ در چند worker سقف admission و metrics ضرب می‌شوند (quota دیگر shared است).
4. **RLock موتور RAG** و مدل‌ها دست‌نخورده‌اند.
5. مهاجرت Postgres نیاز به driver و اجرای دستی دارد؛ هیچ اجرای خودکار در startup انجام نمی‌شود.

---

## ۶) داده و Git

- DB زنده: ۲۲ سند، ۱۰۱ session، ۲۲۴ پیام، ۱۱۰ turn؛ `token_usage_daily` خالی؛ `integrity=ok`.
- تمام تست‌های چند-worker روی sandbox اجرا شدند.
- فایل‌های tracked تغییرکرده: `config.py`، `database.py`، `models.py`، `services/token_budget.py`، `main.py`.
- فایل‌های جدید: `project-audit/phase5/*`، `deploy/postgres/docker-compose.yml`.
- **هیچ commit ای انجام نشد.**

---

## ۷) وضعیت رودمپ

| فاز | وضعیت |
| :--- | :--- |
| ۰ تا ۴ | ✅ کامل |
| ۵ (اختیاری) | ✅ enablement اجرا شد؛ Postgres runtime-test باقی مانده (محیط) |

**پایان فاز ۵. بدون commit.**
