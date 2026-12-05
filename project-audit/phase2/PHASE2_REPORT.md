# گزارش فاز ۲ — ReindexJob، قفل، تراکنش کوتاه و بازیابی

**تاریخ:** ۲۵ نوامبر ۲۰۲۶  
**دامنه:** فاز ۲ رودمپ `project-audit/plans/SQLITE_REFACTOR_ROADMAP.md`  
**وضعیت:** فاز ۲ کامل شد؛ **هیچ commit ای انجام نشد**؛ فاز ۳ شروع نشده است.  
**گزارش‌های قبلی:** `project-audit/phase0/PHASE0_REPORT.md`، `project-audit/phase1/PHASE1_REPORT.md`

---

## ۰) خلاصهٔ پیش از اجرا (برنامه‌ای که اجرا شد)

| مورد | مقدار |
| :--- | :--- |
| هدف | job پایدار + قفل بین‌پردازه‌ای + تراکنش کوتاه به‌ازای سند + recovery |
| فایل‌های برنامه‌ریزی‌شده | `models.py`، `database.py`، `services/document_service.py`، `services/settings_service.py`، `routers/documents.py`، `main.py`، `config.py` |
| migration | **دارد** (جداول جدید + ستون nullable + indexها) |
| بکاپ قبل از migration | `project-audit/phase0/backups/20261125T173548Z/` |
| طرح backfill | `project-audit/phase2/MIGRATION_PLAN.md` — **backfill لازم نبود** (همه افزودنی) |
| تست‌ها | ۷ فایل موجود + harness جدید `project-audit/phase2/phase2_verify.py` |
| خارج از دامنه | مدل/embedding/reranker/GPU/LLM، RLock موتور، pool/WAL/busy_timeout/worker، فرانت‌اند |

---

## ۱) Migration و Backfill

### تغییرات schema (اعمال‌شده روی DB زنده)

| تغییر | جزئیات | Backfill |
| :--- | :--- | :--- |
| `reindex_jobs` | `id, status, actor, started_at, finished_at, heartbeat_at, total, processed, failed, error` | ندارد |
| `reindex_items` | `id, job_id, document_id, status, remote_doc_id, error, updated_at` + unique(job_id, document_id) | ندارد |
| `document_index_events.job_id` | `INTEGER NULL` + index | **ندارد**؛ ۱۳۲ رخداد قدیمی `NULL` ماندند |
| `ux_reindex_jobs_running` | partial unique index روی `status='RUNNING'` | ندارد |
| `ux_document_index_events_job_doc_action` | partial unique روی `(job_id, document_id, action) WHERE job_id IS NOT NULL` | ندارد |

- روش: `Base.metadata.create_all` + `ensure_schema()` (همان الگوی additive پروژه).
- ابزار: `project-audit/phase2/apply_schema.py` (قابل اجرا با `--db` برای sandbox).
- اعتبارسنجی پس از migration:

| مورد | نتیجه |
| :--- | :--- |
| `integrity_check` | `ok` |
| FK violations | ۰ |
| documents | ۲۲ (بدون تغییر) |
| chat_sessions | ۱۰۱ (بدون تغییر) |
| chat_messages | ۲۲۴ (بدون تغییر) |
| assistant_empty | ۱ (بدون تغییر) |
| document_index_events | ۱۳۲ (بدون تغییر) |
| `reindex_jobs` / `reindex_items` | ۰ / ۰ (خالی) |
| `events_with_job_id` | ۰ (همه legacy) |

Snapshotها: `results/db-snapshot-pre-migration.json` و `results/db-snapshot-after-migration.json`.

---

## ۲) تغییرات کد (فایل، تابع، خط، مشکل، دلیل)

| فایل | تابع / خط | مشکل قبلی | تغییر | دلیل |
| :--- | :--- | :--- | :--- | :--- |
| `models.py` | `ReindexJob` ۸۸، `ReindexItem` ۱۱۹، `DocumentIndexEvent.job_id` ۸۴ | job/item و اتصال event به job نبود | مدل‌های جدید + ستون nullable | چرخهٔ عمر پایدار و reconciliation |
| `database.py` | `ensure_schema` ۱۲۵ | event تکراری قابل تشخیص نبود | unique partial index روی `(job_id, document_id, action)` | جلوگیری از event تکراری برای jobهای جدید |
| `document_service.py` | `_write_text_atomic` ۷۰۳ | نوشتن مستقیم Markdown | temp + `os.replace` | نوشتن اتمیک فایل |
| همان | `_recover_stale_jobs` ۷۳۴، `recover_interrupted_jobs` ۷۶۳ | restart وسط reindex تشخیص داده نمی‌شد | jobهای RUNNING با heartbeat منقضی → INTERRUPTED و itemهای ناتمام → FAILED | startup recovery |
| همان | `_start_job` ۷۷۲ | شروع بدون قفل/چک | بررسی RUNNING + درج job/items در یک تراکنش کوتاه؛ IntegrityError → 409 | قفل بین‌پردازه‌ای با partial unique index |
| همان | `_claim_item` ۸۲۰، `_finish_item` ۸۷۳ | نوشتن همه در یک تراکنش طولانی | claim و نتیجهٔ هر سند در Sessionهای کوتاه مستقل | حذف تراکنش طولانی و باز نگه‌داشتن remote |
| همان | `_mark_item_failed_safe` ۹۵۵ | «remote موفق، DB ناموفق» ردپایی نداشت | fallback ثبت item FAILED + `remote_doc_id` | reconciliation و retry |
| همان | `_finish_job` ۱۰۰۲ | پایان job/آمار نبود | شمارش indexed/failed، وضعیت COMPLETED/FAILED، پاک‌سازی اتمیک flag فقط وقتی failed=0 | آمار دقیق و flag درست |
| همان | `reindex_all` ۱۰۵۴ | امضای `(db, actor)` و حلقه روی DB درخواست | بدون `db`؛ DTO کوتاه؛ remote بیرون از تراکنش؛ خطای هر سند ایزوله | معیار اصلی فاز ۲ |
| همان | `reindex_status` ۱۱۸۰ | flag را می‌نوشت و job را نشان نمی‌داد | read-only؛ `running_job` و `last_job` + pending مشتق‌شده | «pending فقط نمایش وضعیت» |
| `settings_service.py` | `set_reindex_pending` ۱۰۰ | نوشتن غیراتمیک | temp + `os.replace` | جلوگیری از فایل نیمه‌نوشته |
| `routers/documents.py` | `reindex_all` ۲۳۴ | `db` درخواست در کل عملیات | حذف dependency؛ سرویس مالک Sessionها؛ 409 از سرویس | عدم نگه‌داشتن Session درخواست |
| `main.py` | lifespan ۵۷–۶۳ | job ناتمام بعد از restart نمی‌شناخته می‌شد | `recover_interrupted_jobs()` در startup (با try/except) | بازیابی خودکار |
| `config.py` | `REINDEX_JOB_LEASE_SECONDS` ۲۴۳ | lease مشخص نبود | پیش‌فرض ۳۰۰s (env) | تشخیص job مرده |

**تغییر ندادیم:** هیچ مدل embedding/reranker/LLM/GPU، هیچ RLock موتور، هیچ pool/WAL/busy_timeout/worker، هیچ فایل فرانت‌اند.

---

## ۳) رفتار جدید

```text
POST /api/documents/reindex
  ├─ _start_job [Session کوتاه]
  │    recover stale RUNNING
  │    if RUNNING exists → 409
  │    insert job + items for .md docs
  │    COMMIT + CLOSE
  ├─ for each document
  │    _claim_item [Session کوتاه]  → INDEXING + heartbeat
  │    read Markdown / frontmatter  (filesystem atomically)
  │    rag_remote.index_document    ← بدون DB
  │    _finish_item [Session کوتاه] → item/doc/event/job counters
  └─ _finish_job [Session کوتاه] → COMPLETED/FAILED، flag فقط اگر failed=0
```

- درخواست دوم هم‌زمان: **HTTP 409**؛ تضمین واقعی با partial unique index است، نه فقط چک نرم.
- خطای یک سند (remote/filesystem/DB): فقط همان item FAILED می‌شود و حلقه ادامه می‌یابد.
- خطای DB بعد از remote موفق: item با `remote_doc_id` و خطای `db_error_after_remote` ثبت می‌شود.
- restart: job با heartbeat قدیمی → `INTERRUPTED`؛ itemهای `PENDING/INDEXING` → `FAILED` با `job interrupted`.
- `index_state.json` فقط در پایان job بدون خطا و به‌صورت اتمیک پاک می‌شود.

---

## ۴) شواهد پذیرش (harness فاز ۲)

منبع: `project-audit/phase2/results/phase2-20261125T173913Z.json` (sandbox، remote جعلی، بدون شبکه).

| سناریو | نتیجه |
| :--- | :--- |
| job عادی با یک خطای remote | `total=22`، `indexed=21`، `failed=1`، status=`COMPLETED` |
| DB در طول remote | در هر ۲۲ فراخوانی: `checkedout=0`، `open_tx=0` |
| eventها | ۲۲ event با `job_id` برای job اول |
| index_state با خطا | `pending_reindex=true` باقی ماند (پاک نشد) |
| دو reindex هم‌زمان | اولی RUNNING؛ دومی **409**؛ فقط **یک** job جدید |
| خطای DB بعد از remote موفق | ۲۲ item FAILED، هر ۲۲ با `remote_doc_id`؛ job `COMPLETED` با `failed=22` |
| restart/recovery | job → `INTERRUPTED`، item → `FAILED` (`job interrupted`) |
| `reindex_status` | read-only؛ فایل flag قبل/بعد یکسان |
| pool پایانی | `checkedout=0`، `open_tx=0` |
| سلامت sandbox | `integrity_check=ok` |

**معیار پذیرش فاز ۲:** دو Reindex هم‌زمان دو حلقه نمی‌سازند (409)؛ هیچ write transaction در طول remote باز نیست؛ خطای یک سند کل عملیات را متوقف نمی‌کند؛ job ناتمام پس از restart شناسایی می‌شود؛ نتیجهٔ remote و DB قابل تطبیق است (item + remote_doc_id). ✅

---

## ۵) تست‌های اجراشده

| تست | نتیجه |
| :--- | :---: |
| `tests/test_chat_guard.py` | ✅ 2/2 |
| `tests/test_token_budget.py` | ✅ 3/3 |
| `tests/test_memory.py` | ✅ 4/4 |
| `tests/test_memory_autocapture.py` | ✅ 7/7 |
| `tests/test_memory_injection.py` | ✅ 7/7 |
| `tests/test_documents_phase21.py` | ✅ 6/6 |
| `tests/test_observability.py` | ✅ همه |
| boot اپ روی schema جدید (`diag_startup.py`) | ✅ `GET /` = 200 |

لاگ‌ها: `project-audit/phase2/results/test-*.log`

**تست جدید:** `project-audit/phase2/phase2_verify.py` — چون هیچ تست موجودی job/قفل/409/تراکنش/restart را پوشش نمی‌داد. روی sandbox اجرا می‌شود و remote جعلی دارد؛ بنابراین نه DB زنده را تغییر می‌دهد نه شبکه.

---

## ۶) حفظ داده و Git

- migration روی DB زنده اعمال شد؛ ۲۲ سند/۱۳۲ event/۱۰۱ session/۲۲۴ پیام بدون تغییر.
- `reindex_jobs` و `reindex_items` روی DB زنده خالی‌اند.
- `index_state.json` زنده: `{"pending_reindex": false}`.
- فایل‌های tracked تغییرکرده در این فاز: `models.py`، `database.py`، `services/document_service.py`، `services/settings_service.py`، `routers/documents.py`، `main.py`، `config.py`.
- فایل‌های جدید: `project-audit/phase2/*` (طرح migration، apply_schema، harness).
- تغییرات نامرتبط working tree دست‌نخورده‌اند.
- **هیچ commit ای انجام نشد.**

---

## ۷) محدودیت‌ها و نکات باقی‌مانده

1. **recovery فقط jobهای stale را می‌گیرد** (lease پیش‌فرض ۳۰۰s). اگر restart سریع‌تر از lease باشد، job تا انقضای lease در وضعیت RUNNING می‌ماند و درخواست جدید 409 می‌گیرد. برای deployment تک‌process می‌توان lease را پایین آورد؛ برای چند worker، lease امن‌تر است.
2. **resume خودکار وجود ندارد:** job ناتمام فقط INTERRUPTED می‌شود. retry با اجرای یک job جدید انجام می‌شود (idempotent).
3. **reconciliation کامل** نیاز به manifest موتور (`GET /documents`) دارد که خارج از دامنهٔ این فاز/موتور است؛ در سطح DB، `ReindexItem.remote_doc_id` و `DocumentIndexEvent` ثبت می‌شوند.
4. **دو reindex هم‌زمان در دو process واقعی** هنوز با uvicorn چند worker تست نشده؛ قفل در سطح DB طراحی شده و harness دو thread/یک process را پوشش داده است. harness پیشنهادی: دو process مستقل روی همان DB.
5. **فرانت‌اند** برای 409 پیام خطای عمومی نشان می‌دهد؛ تغییر UX خارج از دامنهٔ این فاز است.
6. `reindex_status` عمداً read-only است؛ بنابراین اگر موتور بیرون از اپ دستی reindex شود، flag persisted ممکن است تا job موفق بعدی `true` بماند (banner تنظیمات). این انتخاب آگاهانه برای جلوگیری از race با job در حال اجراست.

---

## ۸) آماده‌سازی فاز ۳ (اجرا نشده — نیازمند تأیید)

فاز ۳: `ChatTurn` + `turn_id` + status، مدیریت `CancelledError`، partial/cancelled، UI بدون حباب خالی، feedback فقط `complete`، retry با `retry_of_turn_id`.

پیش‌نیازها بر اساس فاز ۰/۱:

- migration جدید: `chat_turns` + ستون nullable `chat_messages.turn_id` + index؛ **backfill لازم است** (برای هر assistant موجود یک turn `complete/unknown`) و قبل از اجرا بکاپ + طرح backfill گزارش خواهد شد.
- نقاط فعلی: `routers/chat.py:129` و `:224`، `ChatQueryResponse.message_id` (Optional)، `set_feedback` در `chat.py`، `frontend/src/context/ChatContext.jsx` و `ConversationTranscript.jsx`.
- شواهد baseline: ۱ assistant خالی از قبل در DB؛ early-close با TestClient قابل اثبات نبود → harness واقعی uvicorn + aborted httpx لازم است.

---

## پیوست — مسیر شواهد

```
project-audit/phase2/
  PHASE2_REPORT.md
  MIGRATION_PLAN.md
  apply_schema.py
  phase2_verify.py
  diag_startup.py
  results/phase2-20261125T173913Z.json
  results/phase2-stdout.txt
  results/db-snapshot-pre-migration.json
  results/db-snapshot-after-migration.json
  results/test-*.log
  runs/... (sandbox DB)
```

**پایان فاز ۲. بدون commit. منتظر تأیید صریح برای فاز ۳ هستم.**
