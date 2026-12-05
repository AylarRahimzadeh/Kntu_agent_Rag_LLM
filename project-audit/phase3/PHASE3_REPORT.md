# گزارش فاز ۳ — ChatTurn، وضعیت پیام، لغو و retry

**تاریخ:** ۲۵ نوامبر ۲۰۲۶  
**دامنه:** فاز ۳ رودمپ `project-audit/plans/SQLITE_REFACTOR_ROADMAP.md`  
**وضعیت:** فاز ۳ کامل شد؛ **هیچ commit ای انجام نشد**؛ فاز ۴ شروع نشده است.  
**گزارش‌های قبلی:** `phase0/PHASE0_REPORT.md`، `phase1/PHASE1_REPORT.md`، `phase2/PHASE2_REPORT.md`

---

## ۰) خلاصهٔ پیش از اجرا

| مورد | مقدار |
| :--- | :--- |
| هدف | چرخهٔ عمر پیام: pending → streaming → complete/partial/failed/cancelled + retry |
| migration | **دارد**: جدول `chat_turns` + ستون `chat_messages.turn_id` + indexها |
| بکاپ قبل از migration | `project-audit/phase0/backups/20261125T174433Z/` |
| طرح backfill | `project-audit/phase3/MIGRATION_PLAN.md` |
| backfill | ۱۱۰ turn برای ۱۱۰ assistant (۱۰۹ complete + ۱ unknown)؛ idempotent |
| تست‌ها | ۷ فایل موجود + harness فاز ۳ + تست واقعی cancellation با uvicorn + build فرانت |
| خارج از دامنه | مدل/embedding/reranker/GPU/LLM، RLock موتور، pool/WAL/busy_timeout/worker |

---

## ۱) Migration و Backfill

| تغییر | جزئیات | Backfill |
| :--- | :--- | :--- |
| `chat_turns` | `id, session_id, user_message_id, status, attempt_no, retry_of_turn_id, error_code, started_at, finished_at, model, prompt_tokens, completion_tokens` | ۱۱۰ ردیف |
| `chat_messages.turn_id` | `INTEGER NULL` + index | برای assistantها ست شد |
| `ix_chat_turns_session_status` | index جدید | — |
| `ix_chat_messages_turn_id` | index جدید | — |

- **وضعیت‌ها:** `pending`, `streaming`, `complete`, `partial`, `failed`, `cancelled`, `unknown` (فقط legacy).
- **مالکیت لینک:** `turn_id` روی assistant ست می‌شود؛ پیام کاربر از طریق `chat_turns.user_message_id` وصل است. retry همان پیام کاربر را دوباره استفاده می‌کند (بدون حباب تکراری) و `attempt_no` افزایش می‌یابد.
- **backfill اتمیک/تکرارپذیر:** اجرای دوم ۰ turn ساخت.
- **اعتبارسنجی live:** `integrity_check=ok`، FK=۰، ۲۲ سند/۱۰۱ session/۲۲۴ پیام/۱ assistant خالی بدون تغییر؛ ۱۱۰ turn (۱۰۹ complete، ۱ unknown).
- Snapshotها: `results/db-snapshot-pre-migration.json` و `...-after-migration.json`.

---

## ۲) تغییرات کد (فایل، تابع، خط، مشکل، دلیل)

| فایل | تابع / خط | مشکل قبلی | تغییر | دلیل |
| :--- | :--- | :--- | :--- | :--- |
| `models.py` | `ChatTurn` ۱۹۲، `ChatMessage.turn_id` ۱۸۷ | وضعیت/تلاش قابل تشخیص نبود | مدل turn + لینک پیام | چرخهٔ عمر و retry |
| `database.py` | `ensure_schema` | index ستون جدید ساخته نمی‌شد | `ix_chat_messages_turn_id` | کارایی history |
| `services/chat_turn_service.py` | `prepare_turn` ۱۱۱ | پیام و پاسخ بدون turn | turn با status=pending + لینک retry + reuse پیام کاربر | ثبت اتمیک شروع |
| همان | `set_turn_status` ۳۱۰ | status وجود نداشت | transition کوتاه + finished_at/error_code/usage | lifecycle |
| همان | `save_assistant_message` ۲۳۳ | پیام بدون turn_id | turn_id اجباری | اتصال پاسخ به turn |
| همان | `delete_assistant_message` ۳۴۵ | حباب خالی باقی می‌ماند | حذف placeholder خالی در لغو/خطای قبل از توکن | معیار «بدون حباب خالی» |
| `routers/chat.py` | `query` ۱۳۰ | خطا/موفقیت وضعیت نداشت | complete/failed + `turn_id/status` در پاسخ | قرارداد API |
| همان | `query_stream` ۲۴۷ | `CancelledError` مدیریت نمی‌شد؛ ردیف خالی می‌ماند | `except (CancelledError, GeneratorExit)` + cancelled/partial/failed + حذف placeholder خالی | قطع اتصال و خطا |
| همان | meta/done | turn_id/status نداشت | `turn_id`, `status` در SSE | UI زنده |
| همان | `get_messages` ۴۶۱ | تاریخچه وضعیت نداشت | `turn_status` برای هر پیام | reload درست |
| همان | `set_feedback` ۵۲۱ | بازخورد برای پیام ناقص/کاربر | فقط assistant + turn complete + محتوای غیرخالی | معیار feedback |
| `schemas.py` | ۱۸۶/۱۹۶/۲۱۵ | فیلدهای turn نبود | `retry_of_turn_id`, `turn_id`, `status`, `turn_status` | API |
| `services/analytics_service.py` | ۲۶۶ | پاسخ‌های ناقص در «پاسخ داده‌شده» شمرده می‌شدند | فقط turnهای complete و محتوای غیرخالی | آمار درست |
| `frontend/src/services/chatService.js` | ۳، ۴۰ | retry ارسال نمی‌شد | `retry_of_turn_id` در query/stream | retry |
| `frontend/src/context/ChatContext.jsx` | ۳۷، ۵۳، ۱۰۱، ۲۳۸، ۲۵۹، ۲۸۱ | status/retry محلی نبود | status از سرور + stop=cancelled + retry از turn_id + feedback guard | UI |
| `frontend/src/components/chat/MessageBubble.jsx` | ۸۵–۸۷، ۱۱۳، ۲۴۱، ۲۸۳+ | حباب خالی و feedback ناقص | hide empty + بنر cancelled/partial/failed/unknown + feedback فقط complete | معیار UI |
| `frontend/src/components/chat/ConversationTranscript.jsx` | ۸ | چاپ پاسخ خالی | فیلتر assistant خالی | transcript |

---

## ۳) شواهد پذیرش

### ۳.۱ backend (sandbox)

منبع: `results/phase3-20261125T175...json` (آخرین اجرا) و `results/phase3-20261125T174830Z.json`

| سناریو | نتیجه |
| :--- | :--- |
| backfill | ۱۱۰ turn؛ ۱۰۹ complete + ۱ unknown؛ assistant بدون turn=۰ |
| `/query` موفق | turn=`complete`، response `turn_id/status`، assistant دارای token |
| `/stream` موفق | meta=`streaming`، done=`complete`، همان turn_id |
| خطای وسط stream (بعد از توکن) | turn=`partial`، `error_code=generation_error`، متن جزئی حفظ شد |
| خطای stream قبل از توکن | turn=`failed`، **بدون assistant row** |
| retry | turn جدید `attempt_no=2`، `retry_of_turn_id=<قبلی>`، قبلی `failed` حفظ شد، پیام کاربر reuse شد |
| history | `turn_status` برای complete=`complete` و legacy خالی=`unknown` |
| feedback | complete=۲۰۰؛ partial=۴۰۰؛ legacy empty=۴۰۰ |
| pool پایانی | ۰ |

### ۳.۲ لغو واقعی اتصال (uvicorn + httpx abort)

منبع: `results/cancel-20261125T175248Z.json`

| نقطهٔ قطع | نتیجه در DB |
| :--- | :--- |
| قبل از اولین frame | turn=`cancelled`، `client_disconnected`، هیچ پیامی |
| بعد از `meta` | turn=`cancelled`، placeholder خالی **حذف شد** |
| بعد از اولین `token` | turn=`cancelled`، متن جزئی (۴۶۸ کاراکتر) حفظ شد |

این تست با سرور واقعی و قطع TCP انجام شد، نه TestClient (محدودیت فاز ۰ برطرف شد).

### ۳.۳ فرانت‌اند

- `npm run build` موفق (فقط هشدار حجم chunk).
- حباب خالی رندر نمی‌شود؛ بنر وضعیت برای cancelled/partial/failed/unknown؛ دکمه‌های feedback فقط برای complete؛ retry با `turn_id`.

---

## ۴) تست‌ها

| تست | نتیجه |
| :--- | :---: |
| `test_chat_guard` | ✅ |
| `test_token_budget` | ✅ |
| `test_memory` | ✅ |
| `test_memory_autocapture` | ✅ |
| `test_memory_injection` | ✅ |
| `test_documents_phase21` | ✅ |
| `test_observability` | ✅ |
| `phase3_verify.py` | ✅ |
| `cancel_abort_test.py` | ✅ |
| `diag_analytics.py` | ✅ (agent_mode فقط complete: ۱۰۹) |
| `npm run build` | ✅ |

**تست‌های جدید (توضیح):** `phase3_verify.py` برای lifecycle/retry/feedback/backfill و `cancel_abort_test.py` برای قطع واقعی TCP لازم بودند، چون هیچ تست موجودی این مسیرها را پوشش نمی‌داد. هر دو sandbox-only هستند.

---

## ۵) داده و Git

- DB زنده: ۲۲ سند، ۱۰۱ session، ۲۲۴ پیام، ۱ assistant خالی (legacy، status=unknown)، ۱۱۰ turn — بدون حذف/بازنویسی داده.
- `index_state.json` بدون تغییر.
- فایل‌های tracked این فاز: `models.py`، `database.py`، `schemas.py`، `services/chat_turn_service.py`، `routers/chat.py`، `services/analytics_service.py`، سه فایل frontend.
- ابزارهای جدید: `project-audit/phase3/*`.
- **هیچ commit ای انجام نشد.**

---

## ۶) نکات و محدودیت‌ها

1. **legacy empty** با `unknown` در DB می‌ماند (برای audit) ولی در UI/print رندر نمی‌شود.
2. **turnهای pending/streaming بعد از crash** هنوز recovery خودکار ندارند (برخلاف ReindexJob). اگر سرور وسط stream کشته شود، turn در `streaming` می‌ماند و هیچ assistant ناقصی ثبت نمی‌شود. پیشنهاد برای فاز ۴: startup recovery برای turnهای قدیمی.
3. **retry همان سؤال** پیام کاربر را reuse می‌کند؛ retry با متن ویرایش‌شده پیام جدید می‌سازد.
4. **multi-worker واقعی** هنوز تست نشده؛ قفل/چندپردازه‌ای خارج از این فاز است.
5. **feedback** برای legacy complete مجاز است (turn backfilled complete)؛ برای unknown/partial/cancelled/failed خیر.
6. **analytics** فقط turnهای complete را در agent-mode count می‌آورد؛ شمارش سؤال‌های کاربر همچنان همه را شامل می‌شود.

---

## ۷) آماده‌سازی فاز ۴ (اجرا نشده — نیازمند تأیید)

فاز ۴: تست فشار/پایداری و تصمیم داده‌محور دربارهٔ pool/WAL/worker.

برنامهٔ پیشنهادی:

1. ۱۰–۲۰ درخواست هم‌زمان `/query` و `/stream` با LLM کند؛ اندازه‌گیری `pool.checkedout()`، صف، p95، خطا.
2. `database is locked` در بار نوشتن پیوسته (چند کاربر) و کنترل 429/503.
3. قطع اتصال هم‌زمان چند stream + بررسی status cancelled/partial.
4. دو Reindex هم‌زمان + restart وسط job (تأیید 409/INTERRUPTED).
5. restart وسط تولید: شناسایی turnهای streaming و پیشنهاد recovery.
6. فقط در صورت دادهٔ مثبت: تصمیم pool/WAL/worker (بدون تغییر در همین فاز).

---

## پیوست — شواهد

```
project-audit/phase3/
  PHASE3_REPORT.md
  MIGRATION_PLAN.md
  probe_backfill.py
  backfill_chat_turns.py
  phase3_verify.py
  cancel_abort_test.py
  run_sandbox_server.py
  diag_retry.py / diag_analytics.py
  results/phase3-*.json
  results/cancel-*.json
  results/db-snapshot-*.json
  results/test-*.log
```

**پایان فاز ۳. بدون commit. منتظر تأیید صریح برای فاز ۴ هستم.**
