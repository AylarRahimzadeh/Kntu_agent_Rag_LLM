# گزارش فاز ۱ — Context، مالکیت تراکنش و `/query` (+ چرخهٔ Session در `/stream`)

**تاریخ:** ۲۵ نوامبر ۲۰۲۶  
**دامنه:** فاز ۱ رودمپ `project-audit/plans/SQLITE_REFACTOR_ROADMAP.md`  
**وضعیت:** فاز ۱ کامل شد؛ **هیچ commit ای انجام نشد**؛ فاز ۲ شروع نشده است.  
**مبنا:** فاز ۰ (baseline و instrumentation) — گزارش: `project-audit/phase0/PHASE0_REPORT.md`

---

## ۰) خلاصهٔ پیش از اجرا (برنامه‌ای که اجرا شد)

| مورد | مقدار |
| :--- | :--- |
| هدف | هیچ Session/Connection در طول RAG/LLM باز نماند؛ مالکیت commit روشن شود |
| فایل‌های برنامه‌ریزی‌شده | `routers/chat.py`، `services/chat_turn_service.py` (جدید)، `services/rag_service.py`، `agentic_v2/pipeline.py`، `services/memory_service.py`، `services/token_budget.py`، `database.py`، `tests/test_token_budget.py` |
| migration/schema | **ندارد**؛ بنابراین backfill لازم نبود |
| بکاپ | بکاپ فاز ۰ (`project-audit/phase0/backups/20261125T171519Z/`) معتبر است؛ DB زنده فقط خوانده شد |
| تست‌ها | ۷ فایل موجود + harness جدید `project-audit/phase1/phase1_verify.py` برای اندازه‌گیری مستقیم معیار پذیرش |
| خارج از دامنه (دست‌نخورده) | مدل/embedding/reranker/GPU/LLM، RLock موتور RAG، pool_size/max_overflow/busy_timeout/WAL/worker، مدل‌ها و migration، فرانت‌اند |

---

## ۱) تغییرات (فایل، تابع، خط، مشکل، دلیل)

> شماره خطوط بر اساس working tree فعلی است.

| فایل | تابع / خط | مشکل قبلی | تغییر | دلیل |
| :--- | :--- | :--- | :--- | :--- |
| `services/chat_turn_service.py` (جدید) | `ChatTurnContext` ۳۷، `prepare_turn` ۱۰۴ | داده‌های چت به ORM/Session گره خورده بودند | Context immutable و ORM-free + آماده‌سازی در یک Session کوتاه | عبور امن از مرز Session و آزادسازی اتصال قبل از RAG |
| همان | `save_assistant_message` ۱۷۵، `update_assistant_message` ۲۰۶ | نوشتن پاسخ روی Session درخواست انجام می‌شد | هر نوشتن در Session کوتاه مستقل با commit/rollback خودش | عدم نگه‌داشتن اتصال در طول stream و تفکیک خطای ذخیره |
| `routers/chat.py` | `query` ۱۲۹ | `flush` در ۱۳۷ تا commit در ۱۹۱ تراکنش نوشتن را در طول RAG باز نگه می‌داشت؛ خطای LLM پیام کاربر را rollback می‌کرد | reserve → `prepare_turn` (commit کوتاه) → آزادسازی → RAG/LLM → `save_assistant_message` | F0-1 و F0-3؛ معیار «هیچ checkout/تراکنش در تولید» |
| همان | `query_stream` ۲۲۴ | `get_db` قبل از generator بسته می‌شد، `meta` همان Session را دوباره باز می‌کرد و اتصال تا GC leak می‌شد (F0-2) | حذف کامل `db` dependency؛ prepare کوتاه قبل از stream؛ هر نوشتن در Session کوتاه | حذف leak و نگه‌داشتن SSE بدون اتصال DB |
| همان | `ChatPersistenceError` ۴۵ | خطای ذخیره از خطای تولید تفکیک نمی‌شد | استثنای اختصاصی + شمارندهٔ `chat_persist_error` بدون افزایش `chat_error` | معیار «تفکیک خطای تولید از خطای ذخیره» |
| همان | `_capture_inferred_memory` ۴۹ | docstring می‌گفت commit انجام می‌شود | helper فقط flush؛ caller مالک commit | هم‌راستا با قرارداد جدید حافظه |
| `services/memory_service.py` | `save_inferred_facts` ۹۵ | commit پنهان در ۱۴۱ (تراکنش چت را می‌شکست) | فقط `add`/`flush`؛ بدون commit/refresh | قرارداد ۳.۲ رودمپ: caller مالک تراکنش |
| `services/token_budget.py` | `preload_committed_usage` ۵۶ | `_db_usage` همگام زیر `asyncio.Lock` در `reserve` صدا زده می‌شد | preload عمومی قبل از reserve؛ خطا با log صریح، نه صفر بی‌صدا | قرارداد ۳.۳؛ حذف DB از lock |
| همان | `reserve` ۱۱۱ | `reserve(db, ...)` وابسته به Session | `reserve(username, amount, committed_usage=0)` | حذف DB از مسیر quota |
| `services/rag_service.py` | `_agentic_v2_enabled` ۵۰۴ | تنظیمات در میانهٔ turn خوانده می‌شد | snapshot اختیاری turn | snapshot تنظیمات برای routing ثابت در یک turn |
| همان | `answer_events` ۵۲۷، `get_answer` ۵۸۸ | `db` در امضا و انتقال به pipeline | حذف `db`؛ `history` و `settings` ورودی‌اند | مرز Session پاس نمی‌شود |
| `agentic_v2/pipeline.py` | `answer_events` ۳۶۷ | `_load_history(..., db=db)` در میانهٔ مسیر DB می‌زد | history از caller؛ صفر DB در pipeline | معیار «history از snapshot» |
| همان | `_load_history` ۶۹ | تنها مصرف‌کنندهٔ `SessionLocal` دوم در chat | legacy علامت خورد و از مسیر زنده حذف شد | جلوگیری از checkout دوم |
| `database.py` | `get_db` ۶۰ | rollback صریح نداشت | `except: rollback(); raise` | گروه ۱ رودمپ؛ جلوگیری از `PendingRollbackError` |
| `tests/test_token_budget.py` | `test_estimate_and_reservation` | امضای قدیمی `reserve(db, ...)` | به امضای جدید به‌روزرسانی شد | تست موجود باید با API جدید هم‌خوان شود |

**تغییر ندادیم:** هیچ ستون/جدول/migration، هیچ تنظیم pool/WAL/busy_timeout/worker، هیچ مدل/embedding/reranker/GPU/LLM، هیچ RLock موتور، هیچ فایل فرانت‌اند.

---

## ۲) قرارداد جدید چت (خلاصه)

```text
POST /query
  reserve(username, amount, committed_usage)      ← بدون DB
  ↓
  prepare_turn()  [Session کوتاه]
     session (new/existing) + user message
     inferred facts  (SAVEPOINT، best-effort)
     history/facts/usage/settings → ChatTurnContext
     COMMIT + CLOSE
  ↓
  RAG/LLM   ← بدون Session/Connection
  ↓
  save_assistant_message()  [Session کوتاه] COMMIT + CLOSE
```

- تاریخچه **قبل** از افزودن پیام کاربر خوانده می‌شود؛ بنابراین سؤال جاری حذف نمی‌شود و مقایسهٔ متنی شکنندهٔ قبلی حذف شده است.
- حافظهٔ استنباطی داخل `SAVEPOINT` است: خطای حافظه پیام کاربر را از بین نمی‌برد.
- settings snapshot در Context نگه داشته می‌شود و برای routing `agentic_v2` استفاده می‌شود. پارامترهای تولید (temperature/max_tokens) عمداً دست‌نخورده ماندند تا تغییر رفتار LLM خارج از دامنه رخ ندهد.
- `/stream` هیچ `Depends(get_db)` ندارد؛ نوشتن `meta/final/error` هرکدام Session کوتاه خودشان را دارند.

---

## ۳) شواهد پذیرش (harness فاز ۱)

منبع: `project-audit/phase1/results/phase1-20261125T173258Z.json`  
روش: sandbox کامل (کپی DB و docs)، mock اجباری، LLM کند شبیه‌سازی‌شده با `asyncio.sleep`، instrumentation فاز ۰.

| معیار | نتیجه |
| :--- | :--- |
| هیچ Connection در تولید `/query` | `checkedout=0`، `open_tx=0` در لحظهٔ تولید؛ `checkedout_max=1` (فقط prep/write) |
| تراکنش طولانی حذف شد | `tx_ms_max=11.1ms` (قبلاً ۵۱۴ms با LLM کند) |
| history از snapshot | `history_len=2`، نقش‌ها `user,assistant`، همه dict، سؤال جاری داخلش نیست |
| facts از snapshot | `student_facts` از نوع `dict` |
| settings snapshot | `settings` از نوع `dict` |
| `/stream` بدون DB در تولید | `checkedout=0`، `open_tx=0` |
| leak حذف شد | سه stream متوالی: `0,0,0` checked-out؛ بدون نیاز به GC |
| خطای LLM در `/query` | HTTP 500، `user_messages=+1`، `assistant=0` (پیام کاربر حفظ شد) |
| خطای LLM در `/stream` | frame=`error`، `user_messages=+1`، `assistant=0` |
| حافظه با turn commit می‌شود | `{term: "ترم 7", units_passed: "30"}` در همان turn به generation رسید |
| 429 قبل از persist | HTTP 429، `row_delta=0` (هیچ پیام بی‌پاسخی ساخته نشد) |
| تفکیک خطای ذخیره | HTTP 500، `chat_persist_error +1`، `chat_error +0`، پیام کاربر +1 |
| فیلدهای پاسخ | `prompt_tokens=29`، `completion_tokens=248`، `token_model=gemma-4-e4b`، `mock=true` |
| سلامت sandbox | `integrity_check=ok`، FK violation=۰، `final_pool.checkedout=0` |

**نتیجه:** معیار پذیرش فاز ۱ («در بازهٔ RAG/LLM هیچ Connection checked-out و هیچ write transaction باز نباشد؛ history/facts از snapshot؛ خطای LLM پیام کاربر را حذف نکند؛ نشست جدید و موجود هر دو پاس شوند») برآورده شد.

---

## ۴) تست‌های اجراشده

همه در sandbox و با venv پروژه:

| تست | نتیجه |
| :--- | :---: |
| `tests/test_chat_guard.py` | ✅ 2/2 |
| `tests/test_token_budget.py` | ✅ 3/3 (با امضای جدید reserve) |
| `tests/test_memory.py` | ✅ 4/4 |
| `tests/test_memory_autocapture.py` | ✅ 7/7 |
| `tests/test_memory_injection.py` | ✅ 7/7 |
| `tests/test_documents_phase21.py` | ✅ 6/6 |
| `tests/test_observability.py` | ✅ همه |

لاگ‌ها: `project-audit/phase1/results/test-*.log`

**تست جدید:** `project-audit/phase1/phase1_verify.py` — چون هیچ تست موجودی چرخهٔ Session/SSE و pool را اندازه نمی‌گرفت؛ این harness معیارهای پذیرش را مستقیم با `db_metrics` بررسی می‌کند و روی sandbox اجرا می‌شود (نه DB زنده).

---

## ۵) حفظ داده و وضعیت Git

- DB زنده قبل/بعد: **۲۲ سند، ۱۰۱ session، ۲۲۴ پیام، ۱ assistant خالی** — بدون تغییر، `integrity_check=ok`.
- `uploaded_docs`: بدون تغییر (همهٔ نوشتن‌ها در sandbox).
- migration/schema تغییر نکرد؛ بکاپ جدید لازم نبود.
- فایل‌های tracked تغییرکرده در این فاز: `routers/chat.py`، `services/rag_service.py`، `agentic_v2/pipeline.py`، `services/memory_service.py`، `services/token_budget.py`، `database.py`، `tests/test_token_budget.py`.
- فایل جدید: `services/chat_turn_service.py`.
- تغییرات نامرتبط working tree (از قبل موجود) دست‌نخورده‌اند.
- **هیچ commit ای انجام نشد.**

---

## ۶) انحراف‌ها/نکات صریح

1. **ترتیب reserve → persist:** در `/query` و `/stream` اول quota رزرو می‌شود و بعد پیام کاربر ذخیره می‌شود. بنابراین 429 دیگر پیام بی‌پاسخ نمی‌سازد. این رفتار نسبت به baseline تغییر کرده و آگاهانه است (phase 3 وضعیت پیام را نهایی می‌کند).
2. **`_load_history` legacy:** برای سازگاری با تست‌ها/اسکریپت‌های موجود باقی مانده اما از مسیر زنده حذف شده است. `SessionLocal` دوم دیگر در چت باز نمی‌شود.
3. **snapshot تنظیمات:** فقط routing `agentic_v2` از snapshot می‌آید؛ temperature/max_tokens همچنان در لایهٔ generation خوانده می‌شوند تا رفتار LLM تغییر نکند (خارج از دامنه). در فازهای بعدی می‌توان کل تنظیمات تولید را snapshot کرد.
4. **`/stream` و CancelledError:** چون `CancelledError` از `BaseException` است، هنوز توسط `except Exception` گرفته نمی‌شود؛ در فاز ۳ وضعیت `cancelled/partial` اضافه می‌شود. در فاز ۱ هیچ Sessionای در طول stream باز نیست، پس قطع اتصال leak ایجاد نمی‌کند.
5. **خطای ذخیره در `/stream`:** اگر نوشتن `meta/final` شکست بخورد، در حال حاضر `chat_error` ثبت می‌شود و `chat_persist_error` فقط در مسیر error-persist increment می‌شود؛ تفکیک کامل SSE در فاز ۳.
6. **چند worker / قطع واقعی TCP:** هنوز تست نشده؛ همان محدودیت فاز ۰ پابرجاست (harness پیشنهادی در گزارش فاز ۰).

---

## ۷) آماده‌سازی فاز ۲ (اجرا نشده — نیازمند تأیید)

فاز ۲ طبق رودمپ: `ReindexJob`/`ReindexItem`، قفل بین‌پردازه‌ای/یکتای «یک job RUNNING»، 409 برای درخواست دوم، تراکنش کوتاه به‌ازای سند، نوشتن اتمیک فایل/`index_state.json`، startup recovery و reconciliation.

پیش‌نیاز این فاز بر اساس فاز ۰:

- نقطهٔ شروع تراکنش طولانی: `document_service.py:706` (`db.query(Document).all()`)، `167` (flush در `log_index_event`), commit `743`.
- endpoint بدون قفل: `routers/documents.py:233-244`.
- `reindex_status` فعلی فقط `doc_count > 0 and indexed == 0` را می‌بیند (`document_service.py:751-777`).
- شواهد baseline: ۲۲ سند، تراکنش ۱٬۴۶۴ms، هر ۲۲ تماس remote با `open_tx=1` و `checkedout=1`.

شروع فاز ۲ شامل migration جدید است؛ قبل از اجرا بکاپ تازهٔ DB + طرح backfill (job/item برای ۲۲ سند موجود) گزارش خواهد شد.

---

## پیوست — مسیر شواهد

```
project-audit/phase1/
  PHASE1_REPORT.md
  phase1_verify.py
  results/phase1-20261125T173258Z.json
  results/phase1-stdout.txt
  results/db-snapshot-after-phase1.json
  results/test-*.log
```

**پایان فاز ۱. بدون commit. منتظر تأیید صریح برای فاز ۲ هستم.**
