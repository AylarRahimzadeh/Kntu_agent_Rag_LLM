# فاز ۱ — همزمانی DB و کنترل ورود چت

تاریخ: ۳۰ آبان ۱۴۰۵ (۲۰۲۶-۱۱-۲۱)

## تغییرات

| فایل | تغییر |
|---|---|
| `agentic_v2/pipeline.py` | `_load_history(..., db=...)` از همان Session درخواست استفاده می‌کند؛ دیگر `SessionLocal` دوم باز نمی‌شود |
| `services/rag_service.py` | `answer_events` و `get_answer` پارامتر `db` را به v2 پاس می‌دهند |
| `routers/chat.py` | dependency جدید `_chat_slot` قبل از `get_db`؛ هر چت یک اسلات می‌گیرد و در پایان (حتی SSE) آزاد می‌کند |
| `services/chat_guard.py` | سمافور سراسری + صف محدود + rate limit per-user؛ خطای کنترل‌شده 503/429 |
| `database.py` | `pool_size=10`، `max_overflow=20`، `pool_timeout=10` |
| `config.py` | `CHAT_MAX_CONCURRENCY=20`، `CHAT_QUEUE_TIMEOUT_SECONDS=30`، `CHAT_RATE_LIMIT_PER_MINUTE=120`، پارامترهای pool |
| `tests/test_chat_guard.py` | تست صف و rate limit |

## نتایج

### ۱/۲/۴/۸ همزمان (۶۰ ثانیه)

| همزمانی | موفق/کل | خطا | خالی | Throughput | p50 | p95 |
|---:|---:|---:|---:|---:|---:|---:|
| ۱ | ۶/۶ | ۰ | ۰ | ۰٫۰۸۹ | ۱۱٫۰s | ۱۲٫۲s |
| ۲ | ۹/۹ | ۰ | ۰ | ۰٫۱۱۷ | ۱۳٫۳s | ۲۸٫۳s |
| ۴ | ۱۶/۱۶ | ۰ | ۰ | ۰٫۲۱۳ | ۱۶٫۷s | ۲۲٫۱s |
| ۸ | ۲۴/۲۴ | ۰ | ۰ | ۰٫۳۰۰ | ۲۴٫۵s | ۲۹٫۱s |

گزارش: `capacity_20261121-164847/`

### ۲۰ و ۵۰ همزمان (۵ ثانیه، تست پذیرش)

| همزمانی | موفق/کل | خطا | خالی | Throughput | p50 | p95 |
|---:|---:|---:|---:|---:|---:|---:|
| ۲۰ | **۲۰/۲۰** | ۰ | ۰ | ۰٫۳۷۹ | ۳۲٫۶s | ۵۱٫۵s |
| ۵۰ | ۲۸/۵۰ | **۲۲×503 کنترل‌شده** | ۰ | ۰٫۳۱۵ | ۴۸٫۴s | ۸۶٫۲s |

- ۵۰ همزمان: هیچ 500، هیچ timeout ۳۰ ثانیه‌ای، هیچ `database is locked`، هیچ `QueuePool limit` و هیچ مرگ accept loop رخ نداد.
- ۲۲ درخواست مازاد با 503 و `Retry-After` کنترل شدند (سمافور ۲۰ + صف ۳۰ ثانیه).
- در چند درخواست، LLM اتصال را قطع کرد؛ fallback پاسخ جایگزین + منابع را برگرداند و پاسخ خالی به کاربر نرسید.

گزارش‌ها: `capacity_20261121-165627/` (۲۰) و `capacity_20261121-165356/` (۱۵/۵۰).

## تست واحد

```powershell
cd KNTU-Agentic-RAG-Chatbot-main\backend
.\.venv\Scripts\python.exe tests\test_chat_guard.py
# ok test_queue_limit
# ok test_rate_limit
```

## وضعیت پذیرش

| معیار | وضعیت |
|---|---|
| ۱۵ نویسندهٔ همزمان، ۰ timeout | ✅ ۱۵/۱۵ |
| ۵۰ نویسنده، بدون مرگ سرور و فقط 429/503 کنترل‌شده | ✅ ۲۸ موفق + ۲۲×503 |
| ۲۰ چت همزمان بدون 5xx | ✅ ۲۰/۲۰ |
| بدون `database is locked` / `QueuePool` / `WinError` | ✅ |

## باقی‌مانده

- health/readiness جدا برای DB/موتور/LLM هنوز اضافه نشده (در رودمپ باز است).
- p95 در همزمانی بالا زیاد است (۵۱s در ۲۰، ۸۶s در ۵۰) چون موتور/LLM سریال‌اند؛ برای کاهش آن به ظرفیت GPU/LLM بیشتر یا صف واقعی نیاز است.
- فاز ۲ (بودجه/رزرو توکن) هنوز شروع نشده.
