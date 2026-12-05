# گزارش فاز ۴ — تست فشار، پایداری و تصمیم تنظیمات

**تاریخ:** ۲۵ نوامبر ۲۰۲۶  
**دامنه:** فاز ۴ رودمپ `project-audit/plans/SQLITE_REFACTOR_ROADMAP.md`  
**وضعیت:** فاز ۴ کامل شد؛ **هیچ commit ای انجام نشد**؛ فاز ۵ شروع نشده است.  
**گزارش‌های قبلی:** `phase0/`، `phase1/`، `phase2/`، `phase3/`

---

## ۰) روش اجرا

- سرور واقعی `uvicorn` در subprocess، با **sandbox** مستقل برای هر سناریو (کپی DB + docs + state).
- حالت mock اجباری؛ هیچ تماس Kaggle/ngrok/LM Studio.
- تأخیر مصنوعی RAG/LLM فقط در **harness** (بدون تغییر کد اپ): `/query` = ۲۰۰ms، `/stream` = ۳۰ms بین رویدادها.
- metrics از `db_metrics` فاز ۰ + routeهای تستی `/__phase4/*` روی همان سرور sandbox.
- کد اپ در این فاز تغییر نکرد.

فایل‌ها: `project-audit/phase4/run_load_server.py`، `load_test.py`  
شواهد: `project-audit/phase4/results/phase4-20261125T185015Z.json`، `server-*.log`

---

## ۱) نتایج

### ۱.۱ بار مختلط — ۲۰ `/query` + ۱۰ `/stream` هم‌زمان

| معیار | نتیجه |
| :--- | :--- |
| وضعیت‌ها | ۲۰×200 query + ۱۰×200 stream |
| خطا | ۰ |
| p50 / p95 query | ۴۲۸ / ۴۴۰ms (شامل تأخیر مصنوعی ۲۰۰ms + صف admission) |
| p50 / p95 stream | ۲۱۷ / ۲۷۶ms |
| `checkedout` نمونه‌برداری‌شده | حداکثر **۱** |
| `checkedout_max` (instrumentation) | **۱** |
| `open_transactions` نمونه‌برداری | حداکثر **۱** |
| `tx_ms_max` | **۱۲.۶ms** |
| slow statements / transactions | ۰ / ۰ |
| `database is locked` / `QueuePool limit` در لاگ | **۰** |
| PRAGMAهای واقعی | `journal_mode=wal`، `busy_timeout=10000` |
| turnهای sandbox | ۱۴۰ (۱۳۹ complete، ۱ unknown)؛ streaming=۰ |

**تفسیر:** ۳۰ درخواست هم‌زمان با pool فعلی (۱۰ + ۲۰ overflow) هیچ فشاری ایجاد نکرد؛ چون فاز ۱ اتصال را در طول تولید آزاد می‌کند، `checkedout` عملاً ۱ است نه ۳۰. صف admission (۲۵) بخشی از latency query را توضیح می‌دهد.

### ۱.۲ Quota — دو درخواست هم‌زمان با سقف کوچک

| نتیجه | مقدار |
| :--- | :--- |
| وضعیت‌ها | **200 + 429** |
| رفتار | رزرو اول ۲۰۰؛ رزرو دوم به‌درستی 429؛ بدون over-quota |

### ۱.۳ Admission — concurrency=1 و صف ۱۵۰ms

| نتیجه | مقدار |
| :--- | :--- |
| وضعیت‌ها | **200 + 503** |
| رفتار | درخواست دوم timeout کنترل‌شده گرفت؛ هیچ 500/DB error |

### ۱.۴ لغو هم‌زمان ۸ استریم

| معیار | نتیجه |
| :--- | :--- |
| پاسخ کلاینت | ۸×200 |
| turnها | ۸×`cancelled` با `client_disconnected` |
| وضعیت‌های pending/streaming باقی‌مانده | ۰ |
| حباب خالی | ۰ (placeholder حذف/partial حفظ) |

### ۱.۵ دو Reindex هم‌زمان

| نتیجه | مقدار |
| :--- | :--- |
| وضعیت‌ها | **200 + 409** |
| jobها | دقیقاً یک job؛ `COMPLETED`، ۲۲/۲۲ |

### ۱.۶ Restart وسط Reindex (lease تستی = ۲s)

| مرحله | نتیجه |
| :--- | :--- |
| بعد از kill و restart فوری | job همچنان `RUNNING` (heartbeat تازه) |
| پس از عبور از lease و درخواست جدید | درخواست ۲۰۰؛ job قدیمی `INTERRUPTED`؛ job جدید `COMPLETED` |

**نکته:** با lease پیش‌فرض ۳۰۰s، restart سریع تا ۵ دقیقه job را RUNNING نگه می‌دارد و درخواست جدید 409 می‌گیرد. برای deployment تک‌process می‌توان lease را کوتاه‌تر کرد؛ برای چند worker، lease امن‌تر است.

### ۱.۷ Restart وسط تولید چت

| مورد | نتیجه |
| :--- | :--- |
| turn پس از kill | `streaming` (id=111) |
| بعد از restart | `streaming_turns=1` — **recovery خودکار ندارد** |
| retry دستی | ۲۰۰؛ turn جدید `complete`، `attempt_no=2`، لینک به ۱۱۱ |

**شکاف باقی‌مانده:** turnهای `pending/streaming` بعد از crash تا ابد در آن وضعیت می‌مانند (UI ممکن است آن‌ها را در حال تولید نشان دهد). retry کار می‌کند ولی recovery خودکار نیاز به یک قدم کوچک دارد (پیشنهاد پایین).

---

## ۲) تصمیم تنظیمات (داده‌محور)

| تنظیم | مقدار فعلی | تصمیم فاز ۴ | دلیل |
| :--- | :--- | :--- | :--- |
| `pool_size` / `max_overflow` | ۱۰ / ۲۰ | **بدون تغییر** | با ۳۰ درخواست هم‌زمان `checkedout_max=1` و صفر خطای pool |
| `busy_timeout` | ۱۰۰۰۰ms | **بدون تغییر** | صفر `database is locked` در بار نوشتن |
| `journal_mode` | WAL | **بدون تغییر** | خواندن/نوشتن هم‌زمان بدون خطا |
| worker | ۱ | **بدون تغییر** | SQLite + quota حافظه‌ای؛ چند worker نیازمند Postgres/quota مشترک است |
| quota | حافظه‌ای | **بدون تغییر** | 429 درست؛ محدودیت چند worker مستند است |

**نتیجه:** هیچ شاهدデータمحوری برای تغییر pool/WAL/busy_timeout/worker در این فاز وجود ندارد. تغییرات این تنظیمات به فاز ۵ (اختیاری، فقط با نیاز واقعی) موکول می‌شود.

---

## ۳) پیشنهاد اصلاح کوچک (اجرا نشده — نیازمند تأیید)

> **به‌روزرسانی ۲۶ نوامبر:** این اصلاح با تأیید کاربر اجرا شد. گزارش: `phase4/CHAT_TURN_RECOVERY_REPORT.md`. متن زیر سابقهٔ تصمیم است.

**Recovery برای ChatTurnهای ناتمام** (بدون migration جدید):

- در startup، turnهایی با `status IN ('pending','streaming')` و `started_at` قدیمی‌تر از یک lease (مثلاً ۵–۱۰ دقیقه) → `failed` با `error_code='interrupted'`.
- یا افزودن `heartbeat_at` در فاز بعد (نیازمند migration) برای دقت بیشتر.
- این کار جلوی نمایش دائمی «در حال تولید» بعد از crash را می‌گیرد و feedback/analytics را هم اصلاح می‌کند.
- تست: kill وسط stream + restart → turn قدیمی failed/interrupted؛ retry همچنان attempt 2.

این مورد در فاز ۳ گزارش شد و در فاز ۴ با تست واقعی تأیید شد؛ چون فاز ۴ «تست و تصمیم» است، تغییر رفتار در آن اعمال نشد.

---

## ۴) محدودیت‌ها

1. **Mock و تأخیر مصنوعی:** اعداد latency قابل مقایسه با Kaggle/LM Studio واقعی نیستند؛ فقط رفتار DB/pool/SSE سنجیده شد.
2. **تک‌process:** چند worker واقعی تست نشد (خارج از دامنه).
3. **Windows/زمان‌بندی:** p95 تحت تأثیر زمان‌بندی threadpool ویندوز است.
4. **شبکه محلی:** کلاینت و سرور روی همان ماشین؛ تأخیر شبکه صفر.
5. **Reindex fake:** remote جعلی ۵۰ms؛ رفتار شبکه واقعی پوشش داده نشده.

harness پیشنهادی برای فاز ۵:

- دو process مستقل روی همان DB (quota/قفل/lease).
- Kaggle/LM Studio واقعی با ۱۰–۲۰ کاربر.
- fault injection شبکه (timeout/reset) و DB (lock/trigger).
- soak طولانی ۳۰–۶۰ دقیقه با SSE و cancel.

---

## ۵) تست‌ها

| تست | نتیجه |
| :--- | :---: |
| `test_chat_guard` | ✅ |
| `test_token_budget` | ✅ |
| `test_memory` | ✅ |
| `test_memory_autocapture` | ✅ |
| `test_memory_injection` | ✅ |
| `test_documents_phase21` | ✅ |
| `test_observability` | ✅ |
| `phase4/load_test.py` (۷ سناریو) | ✅ |
| لاگ سرورها (locked/queue/traceback) | ✅ clean |

---

## ۶) داده و Git

- DB زنده قبل/بعد: ۲۲ سند، ۱۰۱ session، ۲۲۴ پیام، ۱ assistant خالی، ۱۱۰ turn — بدون تغییر؛ `integrity=ok`.
- تمام بارها روی sandbox اجرا شدند؛ `kntu_rag.db` زنده دست‌نخورده است.
- فایل‌های تغییرکردهٔ اپ در فاز ۴: **هیچ**.
- ابزار جدید: `project-audit/phase4/{run_load_server.py, load_test.py, results/*}`.
- **هیچ commit ای انجام نشد.**

---

## ۷) جمع‌بندی و فاز بعد

- اهداف فاز ۴ برآورده شد: صفر `database is locked`، صفر `QueuePool`، صفر تراکنش باز در تولید، صفر پیام کاربر گم‌شده، صفر Reindex موازی، job ناتمام قابل بازیابی، بدون regression در تست‌ها.
- تنظیمات فعلی حفظ می‌شود.
- فاز ۵ (اختیاری) فقط در صورت نیاز واقعی: Postgres، quota مشترک، قفل توزیع‌شده، چند worker.
- قبل از فاز ۵ پیشنهاد می‌شود اصلاح کوچک **ChatTurn recovery** (بخش ۳) انجام شود.

**پایان فاز ۴. بدون commit. برای هر اقدام بعدی (ChatTurn recovery یا فاز ۵) منتظر تأیید صریح هستم.**
