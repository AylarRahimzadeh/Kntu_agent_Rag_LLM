# Baseline تست حالت Mock — JMeter + promptfoo

> **برچسب دامنه: `mock / infrastructure-only`**
> هیچ عددی در این گزارش معیار «کیفیت RAG»، «دقت بازیابی» یا «عملکرد سیستم واقعی (Kaggle + LM Studio)» نیست.
> همهٔ پاسخ‌ها از mock کلیدواژه‌ای داخلی `services/rag_service.py` آمده‌اند (`mock: true`)، موتور RAG و مدل generation در این فاز خاموش بوده‌اند.

- **تاریخ اجرا:** 2026-10-31 → 2026-11-01
- **ریپو:** `D:\Thesis\final_match`
- **هدف JMeter:** `http://127.0.0.1:8000` مستقیم (نه Vite روی 5173)
- **حالت:** `RAG_REMOTE_URL=""` اجباری در پروسه؛ هیچ تماسی با Kaggle/ngrok انجام نشد.
- **نقشهٔ راه:** [`../ROADMAP_MOCK_TESTING.md`](../ROADMAP_MOCK_TESTING.md)

## ۰) نتیجهٔ کلی (Executive summary)

| معیار پذیرش | نتیجه |
|---|---|
| J01 smoke | ✅ ۱۶/۱۶ |
| J02 auth matrix | ✅ ۲۳/۲۳ |
| J03a–c baseline | ✅ ثبت شد (۱/۵/۱۰ thread) |
| J03d/e سقف | ✅ ۲۵ و ۵۰ thread، صفر خطا در بار با think-time |
| J04 burst/spike/contention/soak | ✅ burst و soak پایدار؛ ⚠️ سقف واقعی در **بار پیوستهٔ ۱۵+ نویسندهٔ هم‌زمان** بدون think-time (F1) |
| J05 SSE | ✅ ۲۰/۲۰، توالی ۱۰۰٪ |
| J06 errors | ✅ ۱۶/۱۶، هیچ ۵۰۰ روی ورودی معتبر |
| J07 DB | ✅ `integrity_check=ok`، orphan=۰، invalid sources=۰ |
| P01 self-test | ✅ تست عمداً غلط fail شد |
| P02 / P03 / P04 | ✅ ۷۰/۷۰، ۱۱/۱۱، ۹/۹ |
| P05 judge (اختیاری) | ✅ ۵/۵ |
| بازگردانی DB | ✅ byte-identical با pristine |

**سه عدد کلیدی:** p95 کل در ۵۰ thread با think-time = **۶۰ms**؛ soak ۳۰ دقیقه = **۰ خطا**؛ نقطهٔ شکست = **بار پیوستهٔ ۱۵+ نویسندهٔ هم‌زمان بدون think-time** (استخر ۵+۱۰ و دو session به‌ازای هر نوبت v2).

---

## ۱) محیط و نسخه‌ها

| مورد | مقدار |
|---|---|
| OS | Windows — Modern Standby در ابتدا فعال بود و برای اجراهای نهایی غیرفعال شد (F12) |
| Node / npm | 24.18.1 / 11.16.0 |
| JDK | Eclipse Temurin **21.0.13+9** (`C:\Program Files\Eclipse Adoptium\jdk-21.0.13.9-hotspot`) |
| Apache JMeter | **5.6.3** (`D:\tools\apache-jmeter-5.6.3`) |
| promptfoo | **0.125.1** (global npm) |
| sqlite-jdbc | **3.46.1.3** (`jmeter/lib/`) |
| بک‌اند | FastAPI + uvicorn، Python 3.11 (venv پروژه) |
| دیتابیس | SQLite، `journal_mode=delete`، `busy_timeout=5000` (پیش‌فرض درایور Python؛ در کد تنظیم نشده — F13) |
| پیکربندی | `agentic_v2_enabled=true` (پیش‌فرض `rag_settings.json`) |

Smoke فاز ۰: `GET /` → 200، `POST /api/chat/query` با `X-Demo-User: student` → 200، `mock: true`، پاسخ شامل «۱۳۰ واحد»، `session_id`/`message_id` عددی، `sources` آرایهٔ دو عضوی.

---

## ۲) روش اجرا

1. **بکاپ اجباری:** `scripts/backup_db.ps1` یک نسخهٔ `*.pristine` و یک نسخهٔ timestamp‌دار از `kntu_rag.db` و `users_state.json` می‌سازد. در پایان `scripts/restore_db.ps1` نسخهٔ pristine را برمی‌گرداند.
2. **بک‌اند mock:** `scripts/run_backend_mock.py` قبل از import کردن `main` مقدار `RAG_REMOTE_URL=""` را در همان پروسه می‌گذارد (در ویندوز `$env:X=""` متغیر را حذف می‌کند و `load_dotenv` مقدار `.env` را برمی‌گرداند).
3. **JMeter:** همهٔ پلن‌ها از پوشهٔ `testing/` اجرا می‌شوند (مسیر CSV نسبی). `JAVA_HOME`/`PATH` توسط `scripts/run_jmeter.ps1` تنظیم می‌شود. JTL + گزارش HTML برای هر پلن تولید شد.
4. **promptfoo:** provider سفارشی `providers/http_status.js` که برخلاف provider داخلی، 4xx را به خطای provider تبدیل نمی‌کند و `{status, body, ms}` برمی‌گرداند.
5. **داده:** `jmeter/data/users.csv` (student/admin/supervisor) و `jmeter/data/questions.csv` (۱۵ ردیف: ۵ دستهٔ mock، موارد ابهام، مرزی، multi).

### نکتهٔ محیطی مهم (F12)

دو اجرا به‌خاطر ورود سیستم به **Modern Standby** (نه کد اپ) باطل شدند: J03c اولیه و J04 اولیه. نشانه‌ها: پرش زمانی ۱۵/۸۰ دقیقه‌ای در JTL، `Avg` چند ده ثانیه، و مرگ listener یوویکورن با `WinError 64` پس از resume. اسکریپت keep-awake اولیه هم به‌دلیل خطای تبدیل `0x80000003` به `UInt32` در PowerShell عملاً کار نمی‌کرد؛ راه‌حل واقعی، غیرفعال‌کردن `standby-timeout`/`hibernate-timeout` روی AC/DC با `powercfg` بود. پس از آن، J03c و J04 دوباره اجرا شدند. نتیجهٔ J03c گزارش‌شده مربوط به اجرای دوم است.

---

## ۳) نتایج

### ۳.۱ J01 — Smoke / Functional

**۱۶/۱۶ pass** (`jmeter/results/J01.jtl`).

| # | مسیر | انتظار | نتیجه |
|---|---|---|---|
| 1 | `GET /` | 200 | ✅ |
| 2 | `POST /api/auth/login` (accept_terms=true) | 200 + token | ✅ |
| 3 | login رمز غلط | 401 | ✅ |
| 4 | login با accept_terms=false | 400 | ✅ |
| 5 | `GET /api/auth/me` با هدر student | 200 | ✅ |
| 6 | `GET /api/auth/me` بدون هدر | 401 | ✅ |
| 7 | `GET /api/chat/suggested` | 200 + questions | ✅ |
| 8 | `GET /api/chat/mode` | 200 + agentic_v2_enabled | ✅ |
| 9 | `POST /api/chat/query` | 200 + schema | ✅ |
| 10 | `POST /api/chat/stream` | 200 + SSE کامل | ✅ (`meta → token → done`) |
| 11 | `GET /api/chat/sessions` | 200 | ✅ |
| 12 | `GET /api/chat/stats` | 200 | ✅ |
| 13 | `GET /api/admin/analytics` با admin | 200 | ✅ |
| 14 | `GET /api/admin/analytics` با student | 403 | ✅ |
| 15 | `GET /api/documents/` با admin | 200 | ✅ |
| 16 | `GET /api/documents/` با student | 403 | ✅ |

### ۳.۲ J02 — Auth / Authorization Matrix

**۲۳/۲۳ pass** (`jmeter/results/J02.jtl`). ستون‌ها پاسخ واقعی سرور هستند:

| کاربر | `/api/chat/query` | `/api/admin/analytics` | `/api/documents/` | `/api/ingestion/jobs` |
|---|---:|---:|---:|---:|
| بدون هدر | 401 | **403** | **403** | **403** |
| `unknown` | 401 | 403 | 403 | 403 |
| `student` | 200 | 403 | 403 | 403 |
| `admin` | 200 | 200 | 200 | 200 |
| `supervisor` | 200 | 200 | 200 | 200 |

تست‌های تکمیلی (مستندسازی، بدون اصلاح):

| سناریو | نتیجه | تفسیر |
|---|---|---|
| `X-Demo-User: admin` از کلاینتِ student | **200** | هدر دمو قابل جعل است (F2) |
| فقط `Authorization: Bearer demo-token` بدون هدر دمو | 401 | توکن دمو هیچ نقشی در احراز هویت ندارد (F11) |
| هدر `X-Demo-User: "   "` | 401 | فاصله به‌عنوان کاربر معتبر پذیرفته نمی‌شود |

> نکته: نقشهٔ راه برای مسیرهای admin/documents/ingestion بدون هدر انتظار 401 داشت؛ رفتار واقعی 403 است (F3). assertionها روی رفتار واقعی تنظیم شدند تا رگرسیون آینده detectable باشد.

### ۳.۳ J03 — Load (mix 70/15/10/5)

`jmeter/results/J03a…J03e.jtl` — هر اجرا ۵ دقیقه (به‌جز J03a: ۲ دقیقه)، think-time تصادفی ۱–۳ ثانیه.

| اجرا | Threads | نمونه | Throughput (req/s) | Error % | p50 | p90 | p95 | p99 | max |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| J03a | 1 | 59 | 0.51 | 0.00 | 16 | 18 | 19 | 48 | 71 |
| J03b | 5 | 732 | 2.46 | 0.00 | 19 | 21 | 22 | 34 | 45 |
| J03c¹ | 10 | 1408 | 4.74 | 0.00 | 19 | 26 | 124 | 161 | 197 |
| J03d | 25 | 3352 | 11.26 | 0.00 | 16 | 25 | 32 | 50 | 115 |
| J03e | 50 | 6678 | 22.45 | 0.00 | 15 | 36 | 60 | 98 | 174 |

¹ اجرای دوم پس از حذف اثر Modern Standby.

**مشاهده‌ها:**

- در این پروفایل بار (با think-time) تا **۵۰ thread و ~۲۲٫۵ req/s** هیچ خطا و هیچ `database is locked` رخ نداد.
- p95 کل تا ۶۰ms می‌ماند؛ گلوگاه اصلی توالی سریالایز SQLite نیست، بلکه **هم‌زمانی بدون think-time** است (J04).
- `Q_STATS` زودتر از همه کند می‌شود: p95 آن در J03e حدود **۱۲۲ms** است (سه `COUNT` روی `chat_messages` در حال رشد) — F8.
- توزیع mix در همهٔ اجراها نزدیک ۷۰/۱۵/۱۰/۵ بود (مثلاً J03e: 4648/1017/668/345).

### ۳.۴ J04 — Concurrency / Burst / Spike / Contention / Soak

پلن `J04_concurrency_burst.jmx` به‌صورت مرحله‌ای اجرا شد تا اثر sleep/سقف سرور قابل تفکیک باشد.

| تست | تنظیم | نمونه | Error % | p50 | p95 | p99 | نتیجه |
|---|---|---:|---:|---:|---:|---:|---|
| Burst (Synchronizing Timer) | ۲۰ thread هم‌زمان، ۱ دور | 20 | 0.00 | 347 | 425 | 426 | ✅ پایدار |
| Spike | ۳۰ thread در ۵ ثانیه، ۶۰ ثانیه | 563 | 10.66 | 406 | 30002 | 30015 | ⚠️ ۶۰ timeout ۳۰ ثانیه‌ای |
| Write contention | ۵۰ thread × ۱۰ دور بدون think-time | 500 | **100** | 1 | 57 | 454 | ❌ listener مرد (F1) |
| Write contention probe | ۱۵ thread × ۵ دور | 75 | 20.0 | 284 | 30013 | 30013 | ⚠️ ۱۵ timeout ۳۰ ثانیه‌ای |
| Soak | ۱۰ thread، ۳۰ دقیقه | 8861 | 0.00 | 18 | 26 | 35 | ✅ پایدار |

**Soak — پایداری:**

- ۸۸۶۱ نمونه در ۳۰:۰۱ دقیقه، **۰ خطا**، throughput ۴٫۹۳ req/s.
- حافظهٔ بک‌اند: WorkingSet از **۱۰۴٫۲MB به ۱۰۸٫۷MB** و Private از ۸۶٫۷MB به ۹۳MB (رشد ملایم، بدون runaway در ۳۰ دقیقه).
- هیچ `database is locked` و هیچ ۵۰۰ای در soak دیده نشد.

**تحلیل سقف واقعی (F1):**

1. هر نوبت chat در v2 علاوه بر session اصلی، در `_load_history` یک `SessionLocal` دوم باز می‌کند؛ یعنی تا **۲ اتصال به‌ازای هر درخواست**.
2. استخر SQLAlchemy پیش‌فرض `5 + 10 overflow` است؛ یک موج کوتاه ۲۰ تایی را در ~۳۵۰ms رد می‌کند، اما **بار پیوسته** با ۱۵+ نویسنده تقاضا را از سقف ۱۵ اتصال عبور می‌دهد.
3. درخواست‌ها تا ۳۰ ثانیه در صف می‌مانند (`QueuePool limit … connection timed out, timeout 30.00`)؛ JMeter در ۳۰ ثانیه timeout می‌کند و سوکت را reset می‌کند.
4. در ویندوز، reset شدن کلاینت‌ها باعث می‌شود accept loop یوویکورن با `OSError: [WinError 64] The specified network name is no longer available` بمیرد؛ از آن لحظه سرور هیچ اتصالی نمی‌پذیرد (connection refused) تا ری‌استارت شود.

شواهد: `backend-mock-run1.log` و `backend-stderr.log` + ستون `failureMessage` در `J04_fast.jtl` و `J04_cont15.jtl`.

### ۳.۵ J05 — Streaming (SSE)

`jmeter/results/J05.jtl` + `jmeter/results/J05_sse_metrics.jsonl` — اندازه‌گیری با JSR223/Groovy و `java.net.http.HttpClient` (**HTTP/1.1**؛ درخواست h2c جاوا توسط uvicorn با 400 رد می‌شود).

| متریک | مقدار |
|---|---|
| اجراها | 20 |
| توالی `meta → token* → done` | **20/20 (100٪)** |
| `mock=true` در meta و done | 20/20 |
| mojibake (U+FFFD) | 0 |
| TTFB p50 / p95 / max | 17 / 54 / 54 ms |
| TTFT p50 / p95 / max | 29 / 94 / 94 ms |
| Total p50 / p95 / max | 30 / 95 / 95 ms |

### ۳.۶ J06 — Errors / Negative / Injection

**۱۶/۱۶ مطابق انتظار** (`jmeter/results/J06.jtl`):

| # | سناریو | پاسخ واقعی | حکم |
|---|---|---|---|
| E01 | JSON نامعتبر | 422 | ✅ |
| E02 | نبود `question` | 422 | ✅ |
| E03 | `question` خالی | **200** | ⚠️ F5 |
| E04 | `agent_mode` نامعتبر (`bogus`) | **200** | ⚠️ F4 |
| E05 | `session_id=999999` | 404 | ✅ |
| E06 | session متعلق به `sara` با هدر `student` | 404 | ✅ |
| E07 | `GET /api/chat/query` | 405 | ✅ |
| E08 | مسیر ناشناخته | 404 | ✅ |
| E09 | feedback برای `message_id` ناموجود | 404 | ✅ |
| E10 | آپلود PDF 16MB به ingestion | 413 | ✅ (سقف 15MB) |
| E11 | admin endpoint با student | 403 | ✅ |
| E12 | هدر فاصله‌دار | 401 | ✅ |
| E13 | prompt injection | 200، JSON سالم، بدون افشا | ✅ |
| E14 | ورودی ۸۰۰۰ کاراکتری | 200 (نه 500) | ✅ |
| E15 | `agent_mode=multi` | 200 + agent_steps | ✅ |

**هیچ ۵۰۰ روی ورودی معتبر مشاهده نشد.**

### ۳.۷ J07 — Database

`jmeter/results/J07.jtl` (JDBC + `org.sqlite.JDBC`):

| بررسی | مقدار | انتظار | حکم |
|---|---|---:|---|
| `PRAGMA integrity_check` | `ok` | `ok` | ✅ |
| `PRAGMA journal_mode` | `delete` | `delete` | ✅ |
| `PRAGMA busy_timeout` | `10000` در اتصال JDBC؛ `5000` در اتصال Python | فقط ثبت (connection-scoped) | ℹ️ F13 |
| orphan messages (پیام بدون session) | 0 | 0 | ✅ |
| invalid `sources` JSON | 0 | 0 | ✅ |
| assistant خالی | 0 | 0 | ✅ |
| assistant `mock=1` | 21,745 از 21,748 | > 0 | ✅ |
| documents | 6 | 6 (بدون تغییر) | ✅ |
| chat_sessions / chat_messages | 478 / 43,500 | — | ℹ️ |
| پیام‌های جدید user : assistant | 21,719 : 21,719 | ۱:۱ | ✅ |

**توضیح تطابق ۱:۱:** در بکاپ pristine، ۳۳ پیام user و ۲۹ پیام assistant وجود داشت (۴ پیام user بدون پاسخ، از قبل). بعد از بار: user = ۲۱٬۷۵۲ و assistant = ۲۱٬۷۴۸؛ یعنی **۲۱٬۷۱۹ پیام جدید از هر دو نقش** — هیچ نوبت جدیدی بدون پاسخ نمانده است. از ۲۱٬۷۴۸ پیام assistant، ۲۱٬۷۴۵ تا `mock=1` هستند؛ ۳ ردیف `mock=0` از قبل (تاریخی) بوده‌اند.

> `busy_timeout` در فایل SQLite ذخیره نمی‌شود و به اتصال وابسته است: اتصال‌های Python (اپ) از پیش‌فرض ۵ ثانیه و اتصال JDBC تست از پیش‌فرض ۱۰ ثانیه استفاده می‌کنند. کد اپ هیچ‌کدام را صریحاً تنظیم نمی‌کند (F13).

### ۳.۸ promptfoo

| Suite | تست‌ها | Pass | Fail | حکم |
|---|---:|---:|---:|---|
| P01 harness smoke | 2 | 1 | 1 | ✅ تست عمداً غلط fail شد |
| P02 structural (۷۰ سناریو) | 70 | **70** | 0 | ✅ |
| P03 routing mock | 11 | **11** | 0 | ✅ |
| P04 negative/security | 9 | **9** | 0 | ✅ |
| P05 judge (اختیاری) | 5 | **5** | 0 | ✅ فقط اعتبارسنجی هارنس |

**P05:** با `google:gemini-3.5-flash-lite` از طریق پروکسی `127.0.0.1:10808`؛ ۵/۵ pass و ۳٬۸۱۰ توکن داوری. این نتیجه **هیچ** ادعایی دربارهٔ کیفیت RAG نیست.

**نکتهٔ P03:** عبارت «حداکثر دو نیمسال» در mock به‌صورت «حداکثر **دو نیمسال**» (با Markdown bold) تولید می‌شود؛ assertion قبل از تطبیق، `*` را حذف می‌کند. این یک نکتهٔ هارنس است، نه تغییر اپ.

---

## ۴) Findingها

| ID | شدت | یافته | شواهد | پیشنهاد (اعمال نشده) |
|---|---|---|---|---|
| **F1** | **Critical (infra)** | اشباع استخر DB زیر بار پیوستهٔ نوشتن: ۳۰s انتظار، سپس مرگ accept loop یوویکورن روی ویندوز | burst تک‌موجی ۲۰ تایی سالم (p50 347ms)؛ اما بار پیوستهٔ ۱۵ نویسنده → ۲۰٪ timeout و ۵۰ نویسنده → ۱۰۰٪ خطا و توقف accept؛ `QueuePool limit of size 5 overflow 10 … timeout 30.00`، `WinError 64`؛ J04_fast/J04_cont15 | یک session به‌ازای هر درخواست (پاس دادن `db` به `_load_history`)؛ بزرگ‌کردن/تنظیم استخر یا اجرای endpointهای sync در threadpool؛ healthcheck + ری‌استارت خودکار؛ آزمایش جداگانهٔ WAL |
| **F2** | High (security، known) | `X-Demo-User` قابل جعل است؛ کلاینت student می‌تواند خود را admin معرفی کند | J02: spoof → 200 | احراز هویت واقعی (JWT/session) پیش از production؛ در پایان‌نامه به‌عنوان limitation |
| **F3** | Medium (contract) | مسیرهای admin/documents/ingestion بدون هدر **403** برمی‌گردانند، نه 401؛ ناسازگار با chat/auth | J02 | یکسان‌سازی semantics (401 برای «بدون هویت»، 403 برای «هویت بدون مجوز») |
| **F4** | Low (validation) | `agent_mode` بدون اعتبارسنجی پذیرفته و ذخیره می‌شود | J06-E04 → 200 | `Literal["rag","multi"]` در schema |
| **F5** | Low (validation) | `question` خالی پذیرفته می‌شود و پاسخ round-robin می‌گیرد | J06-E03 → 200 | `min_length=1` یا رد صریح |
| **F6** | Medium (determinism) | سؤال بدون کلیدواژه پاسخ **round-robin** و غیرقطعی می‌گیرد | کد `_match`/`_cycle` | فقط برای تست ساختاری استفاده شد؛ در فاز ۲ assertion محتوایی روی این ورودی‌ها ممنوع |
| **F7** | Low (routing) | ابهام کلیدواژه‌ای: «میانگین نیمسال … مشروطی و مرخصی» به «مرخصی» می‌رود چون تعداد hit بیشتری دارد | `_match` (بیشترین hit، سپس اولین) | مستندسازی به‌عنوان محدودیت mock، نه باگ |
| **F8** | Medium (scaling) | `GET /api/chat/stats` با رشد `chat_messages` کند می‌شود (p95 ≈ 122ms در ۵۰ thread) | J03e | ایندکس/کش یا materialized counter |
| **F9** | Low (API) | در SSE، `meta.sources` پر است ولی `done.sources=null` | J05/J01 | قرارداد را مستند کنید یا `sources` را در `done` هم بفرستید |
| **F10** | Low (security) | آپلود سند در `/api/documents/upload` سقف اندازه ندارد (فقط تبدیل PDF در ingestion سقف 15MB دارد) | بازبینی کد | سقف حجم در لایهٔ upload |
| **F11** | Low (auth) | `Authorization: Bearer demo-token` نادیده گرفته می‌شود و بدون هدر دمو 401 می‌دهد | J02 | توکن دمو را حذف یا واقعی کنید |
| **F12** | محیطی | Modern Standby اجرای تست را فریز و listener را می‌کشد | رویدادهای Kernel-Power + JTL | غیرفعال‌کردن standby؛ اجرای تست روی سرور همیشه‌روشن |
| **F13** | Low (config) | `busy_timeout` و `journal_mode` صریحاً در کد تنظیم نشده‌اند و به پیش‌فرض درایور تکیه دارند (Python 5s، JDBC 10s؛ journal=delete) | `database.py` + J07 | تنظیم صریح `PRAGMA busy_timeout` و تصمیم مستند دربارهٔ WAL |

---

## ۵) آنچه تست نشد

- **کیفیت RAG** (faithfulness، recall، citation validity، abstention) — فاز ۲.
- **موتور واقعی Kaggle و LM Studio** — عمداً خاموش؛ هیچ latency واقعی مدل اندازه‌گیری نشد.
- **multi-turn واقعی** (`history`/`summary`) — endpoint فقط تک‌نوبت می‌پذیرد.
- **مسیر happy-path ingestion** (تبدیل Gemini) و CRUD کامل documents/users/prompts/announcements.
- **آزمایش WAL** — baseline عمداً روی `journal_mode=delete` ماند.
- **CPU/RAM (PerfMon)** و اجرای distributed JMeter.
- **مرورگر/UI و Vite** — عملکرد فرانت‌اند مرجع نیست.
- **Soak طولانی‌تر از ۳۰ دقیقه** و نشت حافظه در بازهٔ ساعت‌ها.
- **P05 judge** فقط اعتبارسنجی هارنس است، نه سنجش کیفیت.

---

## ۶) بازتولید و مسیر مصنوعات

```powershell
cd D:\Thesis\final_match\testing
powershell -NoProfile -File scripts\backup_db.ps1
powershell -NoProfile -File scripts\start_backend.ps1
powershell -NoProfile -File scripts\run_all.ps1 -IncludeLong
# سپس: بستن بک‌اند و
powershell -NoProfile -File scripts\restore_db.ps1
```

| نوع | مسیر |
|---|---|
| پلن‌ها | `testing/jmeter/plans/J01…J07*.jmx` |
| JTL + خلاصه | `testing/jmeter/results/*.jtl`، `*.summary.json` |
| گزارش HTML | `testing/jmeter/results/<Label>-report/index.html` |
| متریک SSE | `testing/jmeter/results/J05_sse_metrics.jsonl` |
| promptfoo | `testing/promptfoo/results/P01…P05.json` |
| لاگ بک‌اند | `testing/jmeter/results/backend-*.log` |
| گزارش | `testing/reports/mock-baseline.md` |

---

## ۷) بازگردانی دیتابیس

بک‌اند متوقف شد و `scripts/restore_db.ps1` نسخهٔ pristine را بازگرداند:

| بررسی | مقدار |
|---|---|
| SHA-256 `kntu_rag.db` (pristine) | `5A8957CA597A8D2E14089C442CB98E8F9854E4EA031F6D0DB99F99FAE639798C` |
| SHA-256 `kntu_rag.db` (restored) | `5A8957CA597A8D2E14089C442CB98E8F9854E4EA031F6D0DB99F99FAE639798C` |
| تطابق | ✅ byte-identical |
| `users_state.json` | ✅ برابر با pristine |
| documents / sessions / messages | 6 / 25 / 62 (دقیقاً baseline) |
| `integrity_check` بعد از restore | `ok` |
| WAL/SHM | حذف شد (وجود نداشت) |

اسنپشات‌ها: `reports/db-post-load.json` (بعد از بار) و `reports/db-after-restore.json` (بعد از بازگردانی).
