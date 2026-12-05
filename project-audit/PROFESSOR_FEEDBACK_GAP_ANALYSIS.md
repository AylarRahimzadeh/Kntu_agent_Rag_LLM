# تحلیل پیام استاد — چه انجام شده، چه ناقص، چه انجام نشده

**مبنا:** گزارش‌های فاز ۰ تا ۵ + شواهد `project-audit/phase*/results` + گزارش‌های قبلی `testing/reports` و `agentic_v2`.
**تاریخ:** ۲ دسامبر ۲۰۲۶

> نکته: عدد «۴۲ms» در پیام استاد با گزارش فاز ۴ این کار یکی نیست؛ آخرین اندازه‌گیری ما `tx_ms_max=12.6ms` با ۳۰ درخواست هم‌زمان بود. با این حال ایراد روش‌شناختی ایشان کاملاً درست است: یک عدد تراکنش به‌تنهایی معیار ظرفیت نیست.

---

## ۱) شاخص‌های عملکرد (P95/P99، Throughput، هم‌زمانی، خطا، Peak/Stress)

| موضوع | وضعیت | شاهد / شکاف |
| :--- | :--- | :--- |
| اندازه‌گیری تراکنش و pool | ✅ انجام شد | `db_metrics` فاز ۰؛ `tx_ms_max`، `checkedout`، `open_tx` |
| P50/P95 در بار مختلط | ✅ انجام شد (محدود) | فاز ۴: ۲۰ query + ۱۰ stream؛ query p50/p95 = ۴۲۸/۴۴۰ms؛ stream = ۲۱۷/۲۷۶ms |
| نرخ خطا | ✅ در همان سناریو | ۰ خطا؛ ۲۰×200 + ۱۰×200 |
| هم‌زمانی | 🟡 فقط یک نقطه | ۳۰ درخواست هم‌زمان؛ نردبان ۱/۵/۱۰/۲۵/۵۰/۱۰۰ پس از refactor اجرا نشد |
| P99 | ❌ انجام نشد | harness فاز ۴ فقط p50/p95 محاسبه کرد؛ p99 در گزارش نیست |
| Throughput رسمی (req/s) | 🟡 ضمنی | ۳۰ درخواست در ~۴۵۳ms، ولی به‌عنوان req/s گزارش نشد |
| Peak / Stress تا نقطهٔ شکست | ❌ پس از refactor انجام نشد | فقط Admission (503) و Quota (429) جدا تست شد |
| Soak طولانی | ❌ پس از refactor انجام نشد | JMeter قدیمی soak ۳۰ دقیقه دارد، ولی **قبل از refactor** و mock |
| سنجش منابع CPU/RAM/VRAM در فاز ۴ | ❌ انجام نشد | اسکریپت‌های `profile_resources.py` و گزارش‌های قدیمی وجود دارند، ولی در فاز ۴ اجرا نشدند |

**جمع‌بندی:** معیارهای پایهٔ DB/pool اندازه‌گیری شد، اما P99، throughput رسمی، نردبان بار، stress-to-failure و soak پس از اصلاحات انجام نشده است. گزارش‌های JMeter قبلی (`mock-baseline.md`، `FINAL_TEST_REPORT.md`) baseline ارزشمندند ولی اعتبارسنجی کد فعلی نیستند.

---

## ۲) معماری Jobها (Idempotency، Retry/Backoff، تکرار، هم‌زمانی، صف، گم‌نشدن کار)

| موضوع | وضعیت | شاهد / شکاف |
| :--- | :--- | :--- |
| Job/Item پایدار | ✅ | `ReindexJob`/`ReindexItem`؛ migration فاز ۲ |
| جلوگیری از اجرای تکراری | ✅ | partial unique index «یک RUNNING» + پاسخ 409؛ تست دو Reindex هم‌زمان |
| کنترل هم‌زمانی | ✅ | قفل DB بین thread/process؛ تست دو worker در فاز ۵ |
| تراکنش کوتاه + remote بیرون از تراکنش | ✅ | `document_service.reindex_all`؛ هر سند claim/ثبت جدا |
| خطای یک سند کل کار را متوقف نکند | ✅ | تست remote failure؛ ۲۱ موفق + ۱ failed |
| ثبت وضعیت خطا/بازیابی | ✅ | `failed` + `remote_doc_id` برای «remote موفق، DB ناموفق» |
| Startup recovery | ✅ | lease + `INTERRUPTED`؛ تست kill وسط Reindex |
| Idempotency واقعی | 🟡 ناقص | فقط به idempotent بودن موتور (content-hash) اتکا شده؛ تأیید/تطبیق سمت اپ نیست |
| Retry / Backoff خودکار | ❌ انجام نشد | item شکست‌خورده خودکار retry نمی‌شود؛ نیاز به job/دستی جدید |
| صف پایدار / worker | ❌ انجام نشد | Reindex داخل request/threadpool اجرا می‌شود؛ صف و worker مستقل ندارد |
| Resume از checkpoint | 🟡 ناقص | recovery فقط job را INTERRUPTED می‌کند؛ ادامهٔ خودکار از item ناتمام ندارد |
| Reconciliation با موتور | ❌ انجام نشد | موتور `GET /documents`/manifest ندارد؛ تطبیق per-document ممکن نیست |
| تست حالت‌های شکست متنوع | 🟡 ناقص | kill/restart، remote failure، DB trigger تست شد؛ disk full، timeout/reset واقعی شبکه، power loss، clock skew تست نشد |

**جمع‌بندی:** «تکرار/هم‌زمانی/گم‌نشدن» تا حد خوبی پوشش داده شد؛ «Retry/Backoff، صف پایدار، idempotency key و reconciliation» انجام نشده یا ناقص است.

---

## ۳) ارزیابی End-to-End (Retrieval، کیفیت RAG، Inference، VRAM/RAM، بار هم‌زمان)

| موضوع | وضعیت | شاهد / شکاف |
| :--- | :--- | :--- |
| زمان Retrieval و Inference به‌صورت جدا | 🟡 قبل از refactor | `FINAL_TEST_REPORT.md` و `capacity_*` این تفکیک را داشتند؛ **پس از refactor تکرار نشد** |
| کیفیت RAG / دقت پاسخ | 🟡 قبل از refactor | `agentic_v2/report.json`، `noregression_report.json`، promptfoo؛ تاریخ ۴ نوامبر، قبل از تغییرات فاز ۱–۵ |
| بار هم‌زمان واقعی RAG+LLM | ❌ پس از refactor | فاز ۴ عمداً mock + تأخیر مصنوعی بود |
| VRAM / RAM تحت بار | 🟡 قبل از refactor | `resources_real/`، `resources_peruser_real/`، `HARDWARE_SIZING.md`؛ برای کد فعلی اندازه‌گیری نشد |
| رفتار مدل تحت هم‌زمانی | ❌ انجام نشد | نیاز به LM Studio/Kaggle واقعی و سناریوی multi-user |

**جمع‌بندی:** پروژه از قبل گزارش‌های E2E/quality دارد، اما هیچ‌کدام پس از اصلاحات SQLite/تراکنش/Job بازاجرا نشده‌اند. بنابراین برای «آمادگی عملیاتی» فعلاً قابل استناد نیستند.

---

## ۴) گزارش Benchmark مستند و قابل تکرار برای تصمیم سخت‌افزار

| موضوع | وضعیت | شاهد / شکاف |
| :--- | :--- | :--- |
| harness قابل تکرار | ✅ | `phase4/load_test.py`، `phase0/phase0_baseline.py`، `phase2/phase2_verify.py`، `phase3/cancel_abort_test.py`، `phase5/phase5_verify.py`، JMeter/promptfoo scripts |
| ایزوله بودن تست از DB زنده | ✅ | sandbox برای هر سناریو |
| گزارش واحد Benchmark | ❌ | یک گزارش واحد با ماتریس سناریو/کاربر، warmup، مدت، P50/P95/P99، throughput، خطا، منابع، کیفیت وجود ندارد |
| تکرار آماری | ❌ | فاز ۴ یک اجرای کوتاه است؛ میانگین/انحراف معیار/تکرار ۳ باره ندارد |
| تصمیم سخت‌افزار بر اساس ظرفیت واقعی | ❌ | `HARDWARE_SIZING.md` مبتنی بر گزارش‌های قدیمی است؛ پس از refactor بازمحاسبه نشده |

---

## جمع‌بندی سه‌سطری

### ✅ انجام شده
- تفکیک RAG/LLM از تراکنش DB؛ حذف Session طولانی؛ آزادسازی اتصال (فاز ۱).
- Job پایدار Reindex + قفل DB + 409 + تراکنش کوتاه هر سند + بازیابی startup (فاز ۲).
- lifecycle پیام/لغو/partial/retry (فاز ۳).
- تست بار پایه، 429/503، لغو هم‌زمان، restart و recovery (فاز ۴).
- quota مشترک DB، ۲ worker، health/readiness، مسیر Postgres (فاز ۵).

### 🟡 ناقص
- P99، throughput رسمی، نردبان بار/peak/stress/soak پس از refactor.
- Retry/backoff خودکار، idempotency key، صف پایدار، resume از checkpoint، reconciliation با موتور.
- E2E و کیفیت RAG و منابع پس از refactor (گزارش‌های قدیمی موجودند).
- تست حالت‌های شکست واقعی شبکه/دیسک/توان.

### ❌ انجام نشده
- Benchmark واحد و قابل تکرار با ماتریس کاربران و تصمیم سخت‌افزاری مبتنی بر آن.
- اندازه‌گیری VRAM/RAM و رفتار مدل تحت بار هم‌زمان واقعی پس از اصلاحات.
- گزارش نهایی capacity/SLO و مقایسهٔ before/after کامل.

---

## پیشنهاد گام بعدی (برای پاسخ به استاد)

1. **Benchmark فاز ۶:** ماتریس ۱/۵/۱۰/۲۵/۵۰/۱۰۰ کاربر، warmup، ۵–۱۰ دقیقه، ۳ تکرار، P50/P95/P99، throughput، خطا، 429/503، pool/lock، CPU/RAM/VRAM، تفکیک retrieval/inference.
2. **Job hardening:** idempotency key، retry با backoff، صف/worker، resume، reconciliation (manifest موتور).
3. **E2E واقعی:** Kaggle + LM Studio؛ همین ماتریس با mock به‌عنوان کنترل.
4. **گزارش واحد:** قالب ثابت + اسکریپت اجرای خودکار + ثبت نسخه/تنظیمات/سخت‌افزار.
