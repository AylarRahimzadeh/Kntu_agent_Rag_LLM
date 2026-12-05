# گزارش فاز ۰ — Baseline، قراردادها و Instrumentation

**تاریخ:** ۲۵ نوامبر ۲۰۲۶  
**دامنه:** فقط فاز ۰ رودمپ `project-audit/plans/SQLITE_REFACTOR_ROADMAP.md`  
**وضعیت:** فاز ۰ کامل شد؛ **هیچ commit ای انجام نشد**؛ فاز ۱ شروع نشده است.  
**Git HEAD:** `12ed8f5416e2cc5c8d941b6d26414a9ecafee7cd` (branch: `master`)

---

## ۰) خلاصهٔ پیش از اجرا (برنامه‌ای که اجرا شد)

| مورد | مقدار |
| :--- | :--- |
| فایل‌های برنامه‌ریزی‌شده برای تغییر | `backend/database.py` (فقط اتصال instrumentation)، فایل جدید `backend/services/db_metrics.py` |
| فایل‌های عمداً دست‌نخورده | مدل‌ها، migration، `models.py`/`schemas.py`، `rag_service.py`، `agentic_v2/pipeline.py`، `memory_service.py`، `token_budget.py`، `document_service.py`، frontend، تنظیمات pool/WAL/worker |
| تست‌های برنامه‌ریزی‌شده | ۷ فایل تست موجود مرتبط + harness baseline جدید برای `/query`، `/stream`، memory و `reindex_all` |
| روش محافظت از داده | اجرای همهٔ تست‌ها و baseline روی **کپی sandbox** از DB و `uploaded_docs`؛ DB زنده فقط خوانده شد |
| سیاست commit | بدون تأیید شما هیچ commit ای انجام نشد |

---

## ۱) بکاپ و وضعیت Git

بکاپ در `project-audit/phase0/backups/20261125T171519Z/` ساخته شد:

| فایل | توضیح |
| :--- | :--- |
| `kntu_rag.db` | کپی سازگار با `sqlite3.backup()`؛ `integrity_check=ok`، ۲۲ سند، ۱۰۱ session، ۲۲۴ پیام |
| `index_state.json` | `{"pending_reindex": false}` |
| `rag_settings.json` | تنظیمات فعلی RAG |
| `users_state.json` | وضعیت کاربران |
| `tracked-worktree.diff` | snapshot کامل تغییرات tracked قبل از فاز ۰ (۱٬۳۸۲٬۵۳۷ بایت) |
| `git-status.txt` | وضعیت working tree قبل از تغییر |
| `backup_meta.json` | HEAD، مسیرها، زمان، اندازه |

**وضعیت working tree:** پیش از فاز ۰، ۱۶ فایل tracked و ده‌ها فایل untracked تغییر داشتند (طبق `git status`). هیچ‌کدام پاک/بازنویسی نشدند. تنها فایل tracked که در این فاز تغییر کرد `backend/database.py` است (+۲۰ خط) و دو فایل جدید app-side اضافه شد.

---

## ۲) تغییرات این فاز (بدون تغییر رفتار)

| فایل | تابع / خط | مشکل فعلی | تغییر | دلیل |
| :--- | :--- | :--- | :--- | :--- |
| `backend/services/db_metrics.py` (جدید) | `attach` ۱۱۸، `snapshot` ۲۳۷، `reset` ۲۹۰ | هیچ اندازه‌گیری pool/تراکنش وجود نداشت؛ «Session باز در RAG» قابل اثبات نبود | listenerهای فقط‌خواندنی روی `checkout`/`checkin`/`begin`/`commit`/`rollback`/`close`/`before_cursor_execute`/`after_cursor_execute` | سنجش `pool.checkedout()`، عمر تراکنش و SQL کند بدون تغییر SQL/PRAGMA/pool |
| `backend/database.py` | `_attach_db_metrics` خط ۲۳–۳۶، فراخوانی ۳۶ | — | import تنبل + `try/except` | اگر ماژول metrics خراب باشد، boot اپ و DB سالم می‌ماند |
| `backend/database.py` | خط ۱۴–۲۰ | — | **دست‌نخورده** | طبق دستور، `pool_size`/`max_overflow`/`busy_timeout`/WAL/URL تغییر نکرد |

**تغییرات خارج از app (فقط ابزار اندازه‌گیری، untracked):**

- `project-audit/phase0/sandbox_env.py` — کپی DB/docs/state و patch مسیرها قبل از import.
- `project-audit/phase0/phase0_baseline.py` — harness سناریوهای فاز ۰.
- `project-audit/phase0/run_test_in_sandbox.py` — اجرای تست‌های موجود روی sandbox.
- `project-audit/phase0/scan_db_access.py` — اسکن AST برای نقشهٔ DB.
- `project-audit/phase0/diag_stream_session.py`، `diag_stream_leak.py` — تشخیص چرخهٔ Session در `/stream`.
- `project-audit/phase0/make_backup.py` — بکاپ.

**تغییر ندادیم:** هیچ migration، ستون، جدول، مدل، embedding/reranker، GPU/LLM، RLock موتور RAG، pool/WAL/busy_timeout/worker.

---

## ۳) نقشهٔ دسترسی DB در call graph

### ۳.۱. `/query` — `routers/chat.py:123-208`

| مرحله | تابع | فایل:خط | نوع دسترسی | تراکنش |
| :--- | :--- | ---: | :--- | :--- |
| Dependency | `get_db` | `database.py:60-65` | Session per request | فقط `close`؛ **rollback صریح ندارد** |
| مالکیت نشست | `_owned_session` | `chat.py:94-98` | SELECT | autobegin (خواندن) |
| ساخت نشست | `query` | `chat.py:135-137` | INSERT + **flush** | تراکنش نوشتن باز می‌شود |
| پیام کاربر | `query` | `chat.py:141-142` | INSERT (pending) | همان تراکنش |
| حافظهٔ استنباطی | `_capture_inferred_memory` → `save_inferred_facts` | `chat.py:45-64`، `memory_service.py:95-144` (commit در ۱۴۱) | SELECT + INSERT/UPDATE + **commit پنهان** | تراکنش را نصف می‌کند |
| فکت‌ها | `get_student_facts` | `chat.py:148`، `memory_service.py:54-60` | SELECT | autobegin |
| سهمیه | `reserve` → `_db_usage` | `chat.py:151`، `token_budget.py:94-117` و `53-75` | SELECT **زیر asyncio.Lock** | همان تراکنش |
| تاریخچه (v2) | `_load_history` | `pipeline.py:69-103`، فراخوانی `387` | SELECT با همان Session درخواست | همان تراکنش |
| RAG/LLM | `get_answer` → `answer_events` | `chat.py:158-161`، `rag_service.py:565`/`522`، `pipeline.py:367` | **بدون DB** ولی Session باز است | تراکنش نوشتن باز می‌ماند |
| ثبت پاسخ | `query` | `chat.py:178-191` | INSERT + **commit** | پایان تراکنش |
| refresh | `query` | `chat.py:192` | SELECT/refresh | پس از commit |
| settle | `settle` | `token_budget.py:120-125` | فقط حافظه | — |

### ۳.۲. `/stream` — `routers/chat.py:212-363` (یافتهٔ مهم)

| مرحله | تابع | فایل:خط | اندازه‌گیری |
| :--- | :--- | ---: | :--- |
| ساخت نشست | `query_stream` | `chat.py:242` | flush |
| پیام کاربر | `query_stream` | `chat.py:245-246` | **commit** (پیام کاربر durable) |
| حافظه | `_capture_inferred_memory` | `chat.py:249` | commit پنهان |
| فکت | `get_student_facts` | `chat.py:256` | SELECT |
| سهمیه | `reserve` | `chat.py:259` | SELECT |
| **مرز Dependency** | `get_db` finalizer | `database.py:60-65` | **قبل از شروع `event_gen` اجرا می‌شود**؛ اندازه‌گیری: در لحظهٔ تولید `in_transaction=False`، `identity_map=0`، `checkedout=0` |
| `meta` | `event_gen` | `chat.py:275-285` | INSERT ردیف خالی + commit + **refresh**؛ Sessionِ بسته‌شده دوباره باز می‌شود |
| `final` | `event_gen` | `chat.py:326` | UPDATE + commit |
| خطا | `event_gen` | `chat.py:338-345` | متن خطا/partial + commit |
| پایان stream | — | — | **Session دوباره‌بازشده بسته نمی‌شود** → اتصال تا GC آزاد نمی‌شود |

### ۳.۳. Memory / token

| تابع | فایل:خط | نکته |
| :--- | ---: | :--- |
| `get_student_facts` | `memory_service.py:54-60` | ORM برمی‌گرداند، نه DTO |
| `save_inferred_facts` | `memory_service.py:95-144` | commit در ۱۴۱؛ caller مالک نیست |
| `upsert_student_fact` | `memory_service.py:63-92` | commit در ۷۸/۹۰ |
| `_db_usage` | `token_budget.py:53-75` | query همگام؛ خطا → صفر خاموش |
| `reserve` | `token_budget.py:94-117` | `asyncio.Lock` در سطح process |
| `settle` | `token_budget.py:120-125` | فقط حافظه |
| `_load_history` | `pipeline.py:69-103` | `SessionLocal()` دوم فقط وقتی `db=None` |

### ۳.۴. Reindex

| مرحله | فایل:خط | نکته |
| :--- | ---: | :--- |
| endpoint | `routers/documents.py:233-244` | `def` (threadpool)، فقط ادمین؛ بدون قفل/409 |
| endpoint دیگر | `routers/documents.py:153-...` (`/bulk-reindex`)، `211` (`reprocess`) | مسیرهای موازی ایندکس |
| شروع تراکنش | `document_service.py:706` (`db.query(Document).all()`) + `167` (`flush` در `log_index_event(commit=False)`) | تراکنش از اولین خواندن تا انتها |
| حلقهٔ remote | `689-742` | `rag_remote.index_document` داخل تراکنش |
| commit | `743` | یک commit برای ۲۲ سند |
| پرچم | `746-747` → `settings_service.py:99-105` | فقط اگر `failed==0` |
| تشخیص pending | `751-777` | فقط `doc_count>0 and indexed==0` |

### ۳.۵. کل backend (اسکن AST)

- ۷۷ فایل Python اسکن شد.
- ۱۸۷ تابع با `db` یا `SessionLocal` یا تراکنش صریح.
- در کد app (بدون tests/scripts): **۳۸ تابع** دارای تراکنش صریح.
- فراخوانی‌های صریح app: **commit=49، refresh=32، flush=3، rollback=0**.
- تنها `SessionLocal()` های app: `database.py:61` (`get_db`) و `pipeline.py:83` (`_load_history` وقتی `db=None`).
- جدول کامل: `project-audit/phase0/results/db-access-map.md` و JSON متناظر.

---

## ۴) فهرست commit / rollback / flush / refresh

خلاصهٔ app (بدون tests/scripts):

| فایل | توابع کلیدی | commit | refresh | flush | rollback |
| :--- | :--- | ---: | ---: | ---: | ---: |
| `routers/chat.py` | `query`، `query_stream`، `event_gen`، rename/delete/feedback | ۷ | ۴ | ۲ | ۰ |
| `services/memory_service.py` | facts/saved answers/summary | ۹ | ۴ | ۰ | ۰ |
| `services/document_service.py` | upload/delete/reprocess/reindex/metadata/status | ۹ | ۵ | ۱ | ۰ |
| `services/ingestion_service.py` | job lifecycle/publish | ۱۳ | ۹ | ۰ | ۰ |
| `services/prompt_service.py` | CRUD/reorder | ۴ | ۲ | ۰ | ۰ |
| `services/calendar_service.py` | events/notes | ۴ | ۴ | ۰ | ۰ |
| `services/announcement_service.py` | CRUD | ۳ | ۲ | ۰ | ۰ |
| `database.py` | `get_db` | ۰ | ۰ | ۰ | **۰** |

نکات:

1. `get_db` هیچ `rollback` صریحی ندارد؛ اتکا به `close()` است. ریسک `PendingRollbackError` در مسیر exception باقی است (فاز ۱/گروه ۱).
2. `save_inferred_facts` commit پنهان دارد و تراکنش چت را می‌شکند.
3. `event_gen` چهار commit جدا دارد (۲۸۴، ۳۲۶، ۳۴۴) و refresh در ۲۸۵.
4. `reindex_all` فقط یک commit در ۷۴۳ دارد.
5. `log_index_event(commit=False)` در ۱۶۷ فقط `flush` می‌کند و مالکیت commit را به caller می‌دهد (الگوی درست).

---

## ۵) وضعیت deployment و مسیرها

| مورد | مقدار |
| :--- | :--- |
| worker وب‌اپ | **۱**؛ `uvicorn.run("main:app", host, port)` بدون `workers` در `testing/scripts/run_backend_mock.py` و runbook |
| نوع process | FastAPI/uvicorn تک‌process؛ SQLite WAL |
| مسیر DB | `D:\Thesis\final_match\KNTU-Agentic-RAG-Chatbot-main\backend\kntu_rag.db` (`config.py:13`) |
| upload dir | `backend/uploaded_docs` (`config.py:15`) |
| settings | `backend/rag_settings.json` (`config.py:18`) |
| users | `backend/users_state.json` (`config.py:23`) |
| index state | `backend/index_state.json` (`config.py:27`) — محتوا: `{"pending_reindex": false}` |
| pool | `QueuePool`، size=10، max_overflow=20، timeout=10 (`config.py:219-221`) |
| admission | حداکثر ۲۰ چت هم‌زمان، صف ۳۰s → 503، rate 120/min → 429 (`config.py:223-226`) |
| quota | ۱٬۰۰۰٬۰۰۰ توکن/روز، حافظه‌ای (`config.py:234-239`) |
| PRAGMA واقعی app (اندازه‌گیری‌شده) | `journal_mode=wal`، `busy_timeout=10000`، `synchronous=1 (NORMAL)`، `foreign_keys=0`، `cache_size=-2000` |
| DB فعلی | ۲۲ سند، ۱۰۱ session، ۲۲۴ پیام (۱۱۰ assistant، ۳۰ mock، **۱ assistant خالی از قبل**) |
| چند worker/instance | هیچ هماهنگی shared برای quota/DB/قفل وجود ندارد |

توضیح: `busy_timeout=5000` که در snapshot خام دیده می‌شود مقدار پیش‌فرض اتصال خارج از app است؛ app روی هر اتصال `10000` ست می‌کند.

---

## ۶) Baseline رفتار فعلی

### روش

- sandbox کامل: کپی DB + کپی `uploaded_docs` + کپی سه فایل JSON.
- حالت mock اجباری (`RAG_REMOTE_URL=""`، `LMSTUDIO_BASE_URL` غیرقابل‌دسترس) تا هیچ تماس شبکه‌ای نباشد.
- `TestClient` با lifespan واقعی.
- برای دیدن پنجرهٔ تراکنش، فقط در harness، `get_answer`/`answer_events` با `asyncio.sleep(0.5)` پوشانده شد (شبیه‌سازی LLM کند). کد app تغییر نکرد.
- `reindex_all` با remote جعلی (۵۰ms تأخیر) روی ۲۲ سند sandbox اجرا شد؛ هیچ درخواست واقعی ارسال نشد.

فایل نتیجه: `project-audit/phase0/results/baseline-20261125T172228Z.json` (خروجی کامل + `baseline-stdout.txt`).

### نتایج

| سناریو | status | wall | tx بیشینه | یافتهٔ کلیدی |
| :--- | ---: | ---: | ---: | :--- |
| `GET /` | 200 | — | — | سالم |
| `/query` mock | 200 | ۱۹ms | ۱۰.۹ms | ۱ session + ۲ پیام؛ بدون پاسخ خالی |
| `/query` روی session موجود | 200 | ۶ms | ۲ms | تاریخچه حفظ می‌شود |
| `/stream` mock | 200 | ۷ms | ۱.۳ms | `meta→token→done`؛ ۲ پیام |
| memory auto-capture (`sara`) | 200 | — | — | `term` و `units_passed` با source=`inferred` ذخیره شد (commit پنهان) |
| memory API facts | 200/200/200 | — | — | GET/POST/DELETE سالم |
| **`/query` + LLM کند** | 200 | ۵۲۱ms | **۵۱۴ms** | در لحظهٔ تولید: `checkedout=1`، `in_transaction=True`، `open_tx=1` |
| **`/stream` + LLM کند** | 200 | ۵۱۸ms | ۴.۲ms | در لحظهٔ تولید: `checkedout=0`، `in_transaction=False` (Session قبلاً بسته شده) |
| **خطای LLM در `/query`** | 500 | — | — | `row_delta=0`: پیام کاربر و session **از دست رفت** |
| early-close کلاینت | 200 | — | — | TestClient قطع واقعی ایجاد نکرد؛ محدودیت محیط |
| **leak سه `/stream` متوالی** | 200×3 | — | — | `checkedout: 1 → 2 → 3`؛ فقط با `gc.collect()` به ۰ برگشت |
| **`reindex_all` (۲۲ سند)** | موفق | ۱۴۶۶ms | **۱۴۶۴ms** | هر ۲۲ فراخوانی remote با `open_tx=1` و `checkedout=1`؛ ۲۲ event؛ `index_state=false` |
| سلامت DB سندباکس | — | — | — | `integrity_check=ok`، FK violation=۰ |

### یافته‌های قطعی فاز ۰

1. **F0-1 — `/query` تراکنش نوشتن را در طول RAG/LLM باز نگه می‌دارد.** اندازه‌گیری: `checkedout=1`، `in_transaction=True`، `open_tx=1` در لحظهٔ شروع تولید؛ tx ۵۱۴ms. علت: `flush` در `chat.py:137` و commit در `191`.
2. **F0-2 — `/stream` بدتر از فرض رودمپ است: `get_db` قبل از شروع generator بسته می‌شود.** در لحظهٔ تولید `in_transaction=False` و `identity_map=0` است؛ سپس نوشتن `meta` در `chat.py:284` همان Session بسته‌شده را دوباره باز می‌کند. چون `get_db` دیگر اجرا نمی‌شود، اتصال باز می‌ماند: ۳ stream → ۳ اتصال checked-out، آزادسازی فقط با GC. این دقیقاً همان الگویی است که در F1 بار واقعی به اشباع pool کمک می‌کند.
3. **F0-3 — خطای تولید در `/query` پیام کاربر را حذف می‌کند.** `row_delta` صفر برای session/user/assistant؛ برخلاف `/stream` که پیام کاربر را در `chat.py:246` commit می‌کند.
4. **F0-4 — `reindex_all` یک تراکنش نوشتن ۱.۴۶ ثانیه‌ای برای ۲۲ سند نگه می‌دارد** و در تمام ۲۲ تماس remote، `open_tx=1` و `checkedout=1` است. هیچ قفل/409/checkpoint وجود ندارد.
5. **F0-5 — `save_inferred_facts` تراکنش چت را می‌شکند و commit پنهان دارد** (`memory_service.py:141`). اگر بعداً تولید fail شود، فکت‌ها باقی می‌مانند در حالی که پیام چت rollback می‌شود.
6. **F0-6 — یک ردیف assistant خالی از قبل در DB زنده وجود دارد** (۱ ردیف). این baseline برای فاز ۳ ثبت شد.
7. **F0-7 — `foreign_keys=0` است** (roadmap گروه ۱)؛ هیچ FK enforcement فعال نیست.

---

## ۷) Instrumentation اضافه‌شده

`backend/services/db_metrics.py`:

- `attach(engine)`: listenerهای SQLAlchemy؛ idempotent؛ همهٔ callbackها `try/except` دارند.
- `snapshot(engine)`: خروجی JSON-like شامل:
  - `statements`، `statement_ms_avg/max`، `slow_statements`، `slow_sql` (SQL prefix، بدون پارامترها)
  - `transactions`، `tx_ms_avg/max/p95`، `slow_transactions`
  - `open_transactions` و `open_transaction_ages_ms`
  - `checkouts`، `checkins`، `checkedout_max`، `pool {class,size,overflow,checkedout,timeout}`
- `reset()`: صفر کردن شمارنده‌ها بین سناریوها.
- کنترل: `DB_METRICS_ENABLED=0` غیرفعال می‌کند؛ `DB_METRICS_SLOW_MS` آستانهٔ لاگ (پیش‌فرض ۲۰۰ms).
- **هیچ endpoint جدیدی اضافه نشد** (تغییر رفتار API نمی‌خواستیم).
- اتصال در `database.py` تنبل و محافظت‌شده است.
- هزینه: یک `perf_counter` + قفل کوتاه به‌ازای هر statement؛ در فاز ۴ قابل اندازه‌گیری/حذف است.

نمونهٔ استفاده در تست آینده:

```python
from services import db_metrics
db_metrics.reset()
# ... یک turn ...
snap = db_metrics.snapshot(engine)
assert snap["open_transactions"] == 0
```

> نکتهٔ مهم: متریک `open_transactions` در checkin هم پاک می‌شود تا Sessionهای GC‌شده باعث stale counter نشوند. بدون این اصلاح، پس از GC عدد ۳ باقی می‌ماند.

---

## ۸) تست‌های اجراشده

همه روی sandbox، با venv پروژه (`KNTU-Agentic-RAG-Chatbot-main/backend/.venv/Scripts/python.exe`):

| تست | نتیجه | لاگ |
| :--- | :---: | :--- |
| `tests/test_chat_guard.py` | ✅ 2/2 | `results/test-test_chat_guard.log` |
| `tests/test_token_budget.py` | ✅ 3/3 | `results/test-test_token_budget.log` |
| `tests/test_memory.py` | ✅ 4/4 | `results/test-test_memory.log` |
| `tests/test_memory_autocapture.py` | ✅ 7/7 | `results/test-test_memory_autocapture.log` |
| `tests/test_memory_injection.py` | ✅ 7/7 | `results/test-test_memory_injection.log` |
| `tests/test_documents_phase21.py` | ✅ 6/6 | `results/test-test_documents_phase21.log` |
| `tests/test_observability.py` | ✅ همه | `results/test-test_observability.log` |

**نکته:** این تست‌ها به‌صورت standalone طراحی شده‌اند (pytest لازم نیست) و در حالت عادی روی DB زنده می‌نویسند؛ runner جدید مسیرها را قبل از import به sandbox منتقل می‌کند. تست‌های جدیدی برای `/query`، `/stream` و `reindex_all` در repo وجود نداشت؛ به همین دلیل harness `phase0_baseline.py` نوشته شد (نه تست رسمی، چون به lifecycle واقعی HTTP و مشاهدهٔ pool نیاز دارد).

---

## ۹) محدودیت‌های محیط و harness پیشنهادی

| موضوع | وضعیت در فاز ۰ | harness پیشنهادی |
| :--- | :--- | :--- |
| چند worker واقعی | تست نشد؛ اجرای فعلی تک‌process است | `uvicorn main:app --workers 2` + quota کوچک + دو کاربر؛ انتظار over-quota (شکست مستند) |
| قطع واقعی اتصال `/stream` | TestClient قطع TCP واقعی نمی‌سازد | subprocess uvicorn + `httpx.stream`، بستن اتصال بعد از اولین token، سپس بررسی `status`/partial و `pool.checkedout` از log |
| خطای عمدی DB | فقط خطای LLM تزریق شد | trigger SQLite (`BEFORE INSERT ... RAISE(ABORT)`) روی `chat_messages` در sandbox، یا monkeypatch `Session.commit` |
| Reindex هم‌زمان | دو درخواست هم‌زمان تست نشد | دو thread روی endpoint با remote جعلی کند؛ انتظار فعلی: هر دو اجرا می‌شوند (baseline برای فاز ۲: 409) |
| restart وسط Reindex | تست نشد | kill پروسه در میانهٔ remote جعلی + بازخوانی job/events |
| health/search در Reindex | تست نشد | health/search موازی با reindex کند و اندازه‌گیری latency/503 |
| LLM/RAG واقعی | عمداً mock؛ شبکه صفر | اجرای اختیاری با Kaggle/LM Studio پس از فاز ۴ |

هیچ‌کدام از این‌ها ادعای pass نمی‌شود؛ فقط روش تست پیشنهاد شده است.

---

## ۱۰) حفظ داده و دیتاست

- DB زنده قبل و بعد از فاز ۰: `22 documents / 101 sessions / 224 messages / 1 empty assistant` — بدون تغییر؛ `integrity_check=ok`.
- `uploaded_docs`: ۲۳ فایل، ۱٬۰۷۱٬۲۴۸ بایت — بدون تغییر (همهٔ نوشتن‌ها روی کپی sandbox).
- در اثر snapshot خواندنی، `kntu_rag.db-wal` (۰ بایت) و `kntu_rag.db-shm` ایجاد شد؛ داده‌ای در آن‌ها نیست و DB اصلی دست‌نخورده است. در صورت نبود پروسهٔ متصل، حذف این دو فایل بی‌خطر است.
- بکاپ سازگار در `project-audit/phase0/backups/20261125T171519Z/kntu_rag.db` (۲۲ سند، ۲۲۴ پیام، integrity ok).

---

## ۱۱) آماده‌سازی فاز ۱ (پیشنهاد؛ اجرا نشده)

فایل‌های پیشنهادی برای فاز ۱:

1. فایل جدید `backend/services/chat_turn.py` یا `chat_context.py` — `ChatTurnContext` immutable + DTO تاریخچه/فکت/usage.
2. `routers/chat.py` — `query` و `query_stream`: Session کوتاه برای نشست/پیام کاربر، آزادسازی قبل از RAG، Session کوتاه جدید برای پاسخ؛ حذف commit پنهان.
3. `services/memory_service.py` — `save_inferred_facts` بدون commit (add/flush) و `get_student_facts` → DTO.
4. `services/token_budget.py` — `reserve` بدون `db` با `committed_usage` از preload.
5. `services/rag_service.py` + `agentic_v2/pipeline.py` — حذف `db` از مسیر، دریافت `history` از Context؛ حذف `_load_history` از میانهٔ مسیر.
6. `database.py` — `get_db` با `try/except: rollback` (گروه ۱).
7. تست جدید فاز ۱: در بازهٔ LLM کند، `snapshot()["open_transactions"]==0` و `pool.checkedout()==0`؛ خطای LLM پیام کاربر را حفظ کند؛ memory commit را caller انجام دهد.

معیار پذیرش فاز ۱ مستقیماً با instrumentation فعلی قابل سنجش است: در `slow_get_answer`/`slow_answer_events` باید `checkedout=0` و `open_tx=0` باشد و `row_delta` پس از خطا شامل `user_messages=+1` بماند.

---

## پیوست — مسیر شواهد

```
project-audit/phase0/
  PHASE0_REPORT.md                     ← همین گزارش
  make_backup.py
  sandbox_env.py
  phase0_baseline.py
  run_test_in_sandbox.py
  scan_db_access.py
  diag_stream_session.py
  diag_stream_leak.py
  backups/20261125T171519Z/
  results/baseline-20261125T172228Z.json
  results/baseline-stdout.txt
  results/db-snapshot-baseline.json
  results/db-snapshot-after-phase0.json
  results/db-access-map.json|.md
  results/test-*.log
  runs/… (sandbox DB/docs per run)
```

**پایان فاز ۰. بدون commit. منتظر تأیید صریح برای فاز ۱ هستم.**
