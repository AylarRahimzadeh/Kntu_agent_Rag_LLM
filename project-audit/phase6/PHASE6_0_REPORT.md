# گزارش فاز ۶.۰ — پایهٔ Benchmark و قراردادهای اندازه‌گیری

**تاریخ:** ۲ دسامبر ۲۰۲۶  
**دامنه:** فقط فاز ۶.۰ رودمپ `project-audit/plans/PHASE6_BENCHMARK_ROADMAP.md`  
**وضعیت:** فاز ۶.۰ کامل شد؛ **هیچ commit ای انجام نشد**؛ فاز ۶.۱ شروع نشده است.  
**Git HEAD:** `12ed8f5416e2cc5c8d941b6d26414a9ecafee7cd` (branch: `master`)

---

## ۰) خلاصهٔ اجرایی

یک harness واحد ساخته شد که با **یک دستور** یک اجرای smoke روی sandbox انجام می‌دهد و
artifact کامل (`run.json` + `run.md` + `server.log`) می‌سازد:

```powershell
cd D:\Thesis\final_match
KNTU-Agentic-RAG-Chatbot-main\backend\.venv\Scripts\python.exe `
  project-audit\phase6\bench\run_scenario.py --scenario smoke
```

نتیجهٔ smoke:

| مورد | نتیجه |
| :--- | :--- |
| درخواست‌ها | **۱۱۵** (۸۶ query + ۲۹ stream) در ۱۵.۲۲ ثانیه |
| موفقیت | **۱۱۵/۱۱۵ (۱۰۰٪)**؛ ۰ خطای 4xx/5xx/429/503/timeout |
| Throughput موفق | **۷.۵۵۵ req/s** |
| query p50/p95/p99 | **۲۲۰.۲ / ۲۳۹.۳ / ۲۴۲.۱ ms** |
| stream p50/p95 | **۸۸.۹ / ۱۲۳.۸ ms** |
| stream TTFB p50/p95 | **۱۲.۷ / ۲۲.۲ ms** |
| stream TTFT p50/p95/p99 | **۵۲.۵ / ۶۸.۲ / ۸۵.۱ ms** |
| SLO (p95 query<500، TTFT<300، 5xx=0) | **PASS** |
| `checkedout` / `open_tx` بیشینه | **۱ / ۱** |
| `tx_ms_max` / `tx_ms_p95` | ۶۰.۹ / ۵.۴۲ ms (تک‌نمونهٔ outlier؛ slow_tx=۰) |
| `database is locked` / `QueuePool limit` | **۰ / ۰** |
| process CPU / RSS | میانگین ۱۲.۹٪ (یک core=۱۰۰) / ۱۰۹.۶ MiB |
| DB زنده | دست‌نخورده؛ `integrity=ok`، sha256 بدون تغییر |
| فایل‌های tracked | بدون تغییر (digest قبل/بعد یکسان) |

هیچ کد اپلیکیشن، مدل، embedding، reranker، GPU/LLM، RLock موتور RAG،
`pool_size/max_overflow/busy_timeout/WAL/worker` تغییر نکرد. هیچ migration ای انجام نشد.

---

## ۱) وضعیت Git و Working Tree

| مورد | مقدار |
| :--- | :--- |
| HEAD | `12ed8f5416e2cc5c8d941b6d26414a9ecafee7cd` |
| Branch | `master` |
| آخرین commit | `2026-11-21T21:07:24+03:30 | docs(hardware): add thesis-ready hardware phase report` |
| Working tree قبل از فاز | ۳۲۹ خط dirty (۲۱۰ untracked) — از قبل موجود |
| Working tree بعد از فاز | همان ۳۲۹/۲۱۰؛ `tracked_modified_digest` یکسان: `6339287f0ed28a3a…` |
| commit جدید | **هیچ** |

تغییرات نامرتبط working tree (فایل‌های فرانت‌اند، report، testing و …) دست‌نخورده ماندند.
همهٔ فایل‌های جدید این فاز داخل `project-audit/phase6/` هستند که از قبل untracked است.

---

## ۲) چه ساخته شد (فایل / تابع / خط)

> شماره خطوط بر اساس فایل نهایی است.

| فایل | تابع / کلاس / خط | نقش |
| :--- | :--- | :--- |
| `bench/collect_metrics.py` (جدید، ۸۱۸ خط) | `install_breakdown_hooks` ۱۵۷ | wrap فقط‌خواندنی روی توابع DB/retrieval/inference در **پروسهٔ تست** |
| همان | `BenchTimingMiddleware` ۱۹۲ | middleware خام ASGI (سازگار با SSE؛ `BaseHTTPMiddleware` بافر می‌کند) |
| همان | `_install_delay_wrapper` ۲۴۸ | تأخیر mock قابل‌اندازه‌گیری در `simulated_ms` |
| همان | `_configure_app` ۲۸۸ | snapshot تنظیمات/PRAGMA/engine + تعریف routeهای `/__bench/*` |
| همان | `serve` ۳۷۱ | routeهای `health/config/metrics/reset/breakdowns/db` + اجرای uvicorn |
| همان | `ResourceSampler` ۶۵۴ | sampler CPU/RAM پروسه و host با ctypes/`/proc` (بدون psutil) |
| همان | `_WindowsProcess` ۴۷۴ | `GetProcessMemoryInfo` + `GetProcessTimes` با امضای صحیح ۶۴-بیتی |
| `bench/run_scenario.py` (جدید، ۱۰۷۸ خط) | `git_baseline` ۱۰۲، `hardware_baseline` ۱۶۴ | ثبت baseline نسخه/سخت‌افزار |
| همان | `db_fingerprint` ۱۸۳ | اثرانگشت read-only DB زنده (sha256 + integrity + counts) |
| همان | `resolve_scenario` ۲۴۴ | ادغام `defaults` با سناریو |
| همان | `one_request` ۳۵۸ | اندازه‌گیری client-side: latency/TTFB/TTFT/frames/status |
| همان | `closed_loop` ۴۵۳ | users هم‌زمان، think-time، mix query/stream |
| همان | `metric_sampler` ۴۹۸ | polling `/__bench/metrics` |
| همان | `summarize_requests` ۵۶۸، `summarize_breakdown` ۶۳۶ | P50/P95/P99، نرخ خطا، تفکیک مراحل |
| همان | `summarize_pool_samples` ۶۵۴ | checkedout/open_tx/admission |
| همان | `evaluate_slo` ۶۹۱ | verdict قابل‌اتکا به YAML |
| همان | `phase4_reference` ۷۴۴ | خواندن artifact فاز ۴ (نه عدد دستی) |
| همان | `execute` ۷۸۲ | چرخهٔ کامل: sandbox → warmup → measure → final → artifact |
| `bench/report.py` (جدید، ۵۲۴ خط) | `render` ۸۰ | JSON → Markdown با جدول‌ها و verdict |
| همان | `_stage_table` ۴۹، `_pct_delta` ۷۴ | جدول مراحل و delta نسبت به فاز ۴ |
| `bench/scenarios.yaml` (جدید، ۱۹۹ خط) | defaults + smoke + B1..B8 | ماتریس فاز ۶.۱ (با `status: planned`) |
| `bench/README.md` (جدید، ۱۱۹ خط) | — | قرارداد شاخص‌ها، فرمول‌ها، محدودیت‌ها، دستور اجرا |

**هیچ فایلی از `backend/` یا `frontend/` تغییر نکرد.** همهٔ hookها فقط در پروسهٔ
bench server و روی sandbox اعمال می‌شوند (همان الگوی `phase4/run_load_server.py`).

---

## ۳) Baseline ثبت‌شده در artifact

### ۳.۱ نسخه و سخت‌افزار

| مورد | مقدار |
| :--- | :--- |
| OS | `Windows-10-10.0.26300-SP0` |
| CPU | Intel Core i9-14900HX، ۳۲ logical CPU |
| RAM | ۳۱.۶ GiB |
| GPU | NVIDIA GeForce RTX 4060 Laptop، ۸۱۸۸ MiB، ۰ MiB مصرف idle، driver 555.97 |
| Python | 3.11.16 (venv پروژه) |
| Node | v24.18.1 |
| VRAM تحت بار | **اندازه‌گیری نشد** (فاز ۶.۰ مدلی load نمی‌کند) |

### ۳.۲ تنظیمات مؤثر (از سرور bench)

| تنظیم | مقدار |
| :--- | :--- |
| pool | `QueuePool` size=10، max_overflow=20، timeout=10s |
| SQLite | `journal_mode=wal`، `busy_timeout=10000`، `synchronous=1`، `foreign_keys=0` |
| admission | `CHAT_MAX_CONCURRENCY=20`، queue timeout=30s، rate limit=120/min |
| quota | ۱٬۰۰۰٬۰۰۰ توکن/روز، backend=`memory` |
| engine | `agentic_v2=true`، `remote_enabled=false`، model=`gemma-4-e4b` |
| DB | dialect=`sqlite` |

### ۳.۳ دیتاست و DB زنده

| مورد | مقدار |
| :--- | :--- |
| DB زنده | `KNTU-Agentic-RAG-Chatbot-main/backend/kntu_rag.db` |
| `integrity_check` | **ok** |
| sha256 | `c02200e4b92cb791f83b9c5cc47adaac42429a78b272e168f3a42e41303e3e10` (قبل = بعد) |
| documents | **۲۳ ردیف** = **۲۲ سند indexed** (دیتاست مقررات) + **۱ ردیف `error`** |
| chat_sessions | ۱۰۳ |
| chat_messages | ۲۲۸ |
| chat_turns | ۱۱۲ |
| document_index_events | ۱۳۳ |
| assistant خالی | ۱ (legacy، از فاز ۰) |
| reindex_jobs / reindex_items | ۰ / ۰ |
| token_usage_daily | ۰ |
| uploaded_docs | ۸۴ فایل، ۲۰٬۳۵۴٬۶۶۳ بایت |

**نکتهٔ صریح دربارهٔ اختلاف با اعداد تاریخی ۲۲/۱۰۱/۲۲۴/۱۱۰:**
اعداد گزارش‌های قبلی (۲۲ سند، ۱۰۱ session، ۲۲۴ پیام، ۱۱۰ turn) تا تاریخ ۲۶ نوامبر درست بودند.
DB زنده **قبل از شروع این چت** (بدون دخالت این فاز) به‌خاطر استفادهٔ عادی/تست دستی به
۲۳/۱۰۳/۲۲۸/۱۱۲ رسیده بود:

* سند اضافه: `documents.id=24`، فایل `01de1c8a-….md` (۳۵۰۳ بایت)، upload در
  `2026-11-30 21:23:05` توسط `admin`، وضعیت **`error`** (indexed نیست). بنابراین
  **دیتاست ۲۲ سند indexed سالم و بدون تغییر است** و فقط یک ردیف error اضافه شده.
* ۲ session + ۴ پیام + ۲ turn مربوط به استفاده در ۲۸ و ۳۰ نوامبر است.

این فاز هیچ ردیفی اضافه/حذف/بازنویسی نکرد؛ اثرانگشت قبل و بعد دقیقاً یکسان است
(`run.json → integrity.live_db_before/after`). اگر بخواهید اعداد به baseline تاریخی
برگردند، حذف ردیف error یک تصمیم جداگانه و نیازمند تأیید شماست (انجام نشد).

---

## ۴) قرارداد شاخص‌ها (خلاصه؛ کامل در `bench/README.md`)

| شاخص | تعریف دقیق |
| :--- | :--- |
| `latency_ms` (query) | client: ارسال درخواست → خواندن کامل JSON |
| `ttfb_ms` (stream) | client: ارسال → دریافت headerها |
| `ttft_ms` (stream) | client: ارسال → اولین frame از نوع `token` |
| `server_ms` | ASGI: دریافت درخواست → پایان body |
| `queue_ms` | انتظار در `chat_guard.acquire` |
| `db_ms` | زمان `prepare_turn` + `save_assistant_message` + `update_assistant_message` + `set_turn_status` + `committed_usage` |
| `rag_ms` | کل `rag_service.answer_events` |
| `retrieval_ms` | فقط `_search_real` / v2 `collect_evidence` |
| `inference_ms` | فقط `_mock_answer` / `_generate_events` / v2 `_chat`/`_stream_chat` |
| `simulated_ms` | تأخیر مصنوعی harness (زیرمجموعهٔ `rag_ms`) |
| `engine_other_ms` | `rag_ms − retrieval − inference − simulated` |
| `overhead_ms` | `server_ms − queue − db − rag` |
| `checkedout` / `open_transactions` | نمونه‌برداری هر ۲۵۰ms + بیشینهٔ instrumentation |
| `tx_ms` | از `services/db_metrics.py` (max و p95) |
| `database is locked` | شمارش در `server.log` |
| `rps_success` | درخواست‌های 2xx ÷ ثانیه‌های پنجرهٔ اندازه‌گیری |
| خطا | `success / 4xx / 429 / 503 / 5xx / timeout / connection_error / unknown` |
| percentiles | درون‌یابی خطی روی پاسخ‌های موفق (همان برآوردگر فاز ۴) |

---

## ۵) نتیجهٔ Smoke

**Artifact:** `project-audit/phase6/bench/results/smoke-20261202T182409Z/`
(`run.json`، `run.md`، `server.log`)
**سناریو:** mock، ۳ کاربر closed-loop، ۸۰٪ query / ۲۰٪ stream، warmup ۵s، اندازه‌گیری ۱۵s،
think-time 200ms، تأخیر mock: query=200ms، stream=30ms/token، concurrency=20.

### ۵.۱ Latency و throughput

| kind | n | موفق | p50 | p95 | p99 | max |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| query | ۸۶ | ۸۶ | ۲۲۰.۲ | ۲۳۹.۳ | ۲۴۲.۱ | ۲۴۵.۵ |
| stream | ۲۹ | ۲۹ | ۸۸.۹ | ۱۲۳.۸ | ۱۴۱.۹ | ۱۴۴.۸ |

| stream timing | p50 | p95 | p99 | max |
| :--- | ---: | ---: | ---: | ---: |
| TTFB | ۱۲.۷ | ۲۲.۲ | ۵۴.۵ | ۶۶.۹ |
| TTFT | ۵۲.۵ | ۶۸.۲ | ۸۵.۱ | ۹۰.۸ |
| total | ۸۸.۹ | ۱۲۳.۸ | ۱۴۱.۹ | ۱۴۴.۸ |

قرارداد SSE (`meta`+`token`+`done`) برای **۲۹/۲۹** استریم برقرار بود.
Warmup: ۴۰ درخواست، ۸.۰ req/s (از آمار حذف شد).

### ۵.۲ تفکیک مراحل (server-side)

| مرحله | query p50 / p95 | stream p50 / p95 |
| :--- | ---: | ---: |
| queue | ۰.۰ / ۰.۰ | ۰.۰ / ۰.۰ |
| db | ۱۲.۰ / ۱۴.۹ | ۱۴.۷ / ۱۹.۶ |
| retrieval | ۰.۰ / ۰.۰ (mock) | ۰.۰ / ۰.۰ (mock) |
| inference | ۰.۰۵ / ۰.۱۰ (mock) | ۰.۰۵ / ۰.۰۷ (mock) |
| simulated | ۲۰۰.۹ / ۲۱۷.۳ | ۶۷.۴ / ۸۱.۳ |
| engine other | ۰.۱ / ۰.۲ | ۷.۹ / ۹.۴ |
| rag total | ۲۰۱.۰ / ۲۱۷.۵ | ۷۵.۳ / ۸۸.۹ |
| overhead | ۲.۳ / ۱۰.۹ | ۰.۰ / ۴.۴ |
| server total | ۲۱۶.۱ / ۲۳۳.۷ | ۸۶.۲ / ۱۲۱.۱ |

**تفسیر:** در mock، «retrieval» اجرا نمی‌شود (۰) و «inference» فقط responder کلیدواژه‌ای
است (زیر ۰.۲ms). آنچه latency را می‌سازد `simulated` (برای مقایسه‌پذیری با فاز ۴) و
`db` (نوشتن session/turn/message) است. `overhead` شامل HTTP/JSON و پردازش باقی‌مانده است.
در stream، TTFT علاوه بر تأخیر شبیه‌سازی‌شده، **نوشتن `meta` در DB (~۱۵ms)** را هم شامل
می‌شود؛ این رفتار واقعی کد است، نه artifact اندازه‌گیری.

### ۵.۳ DB، pool و قفل

| مورد | مقدار |
| :--- | :--- |
| `checkedout` نمونه‌برداری‌شده | max **۱**، میانگین ۰.۰۳۳ |
| `open_transactions` | max **۱**، میانگین ۰.۰۳۳ |
| `checkedout_max` (instrumentation) | **۱** |
| transactions | ۶۳۳؛ `tx_ms_max=60.9`، `tx_ms_p95=5.42`، slow_tx=۰ |
| statements | ۱۴۹۶؛ avg ۰.۱۵ms؛ slow_stmt=۰ |
| `database is locked` | **۰** |
| `QueuePool limit` | **۰** |
| Traceback در لاگ سرور | **۰** |
| admission | active max ۳، waiting max ۰ |
| PRAGMA | `wal` / `busy_timeout=10000` |

`tx_ms_max=60.9ms` یک تک‌نمونه است (p95=۵.۴ms) و artifact آن را پنهان نمی‌کند؛
با آستانهٔ ۲۰۰ms هیچ slow transaction ثبت نشد. علت محتمل: یک وقفهٔ scheduler/checkpoint
روی Windows در لحظهٔ ثبت. در ۶.۱ با تکرار ۳ باره مشخص می‌شود پایدار است یا نویز.

---

## ۶) مقایسه با فاز ۴ (artifact تازه، همان روز)

برای مقایسهٔ منصفانه، `phase4/load_test.py` **دوباره اجرا شد**:
artifact `project-audit/phase4/results/phase4-20261202T182350Z.json`.

| metric | smoke 6.0 | phase 4 (۲ دسامبر) | delta |
| :--- | ---: | ---: | ---: |
| query p50 | ۲۲۰.۲ | ۳۷۷.۵ | −۴۱.۷٪ |
| query p95 | ۲۳۹.۳ | ۳۹۰.۰ | −۳۸.۶٪ |
| stream p50 | ۸۸.۹ | ۲۰۷.۲ | −۵۷.۱٪ |
| stream p95 | ۱۲۳.۸ | ۲۵۸.۴ | −۵۲.۱٪ |
| `checkedout_max` | ۱ | ۱ | برابر |
| `tx_ms_max` | ۶۰.۹ | ۲۸.۵ | تک‌نمونه (p95=۵.۴) |
| خطا | ۰ | ۰ | برابر |

**چرا اختلاف؟** مقایسه هم‌جنس نیست:

1. فاز ۴ **۳۰ درخواست را هم‌زمان** شلیک می‌کند (۲۰ query + ۱۰ stream، burst) و
   صف admission و رقابت threadpool را می‌بیند؛ smoke یک **closed-loop با ۳ کاربر** و
   think-time ۲۰۰ms است.
2. هر دو همان تأخیر mock را دارند (query=200ms، stream=30ms/token) و هر دو همان
   برآوردگر percentile را؛ بنابراین **باند latency یکسان است** و اختلاف عمدتاً از
   هم‌زمانی می‌آید، نه از رگرسیون.
3. خود فاز ۴ نسبت به artifact ۲۶ نوامبر (`query p95=490.7`, `stream p95=349.7`)
   امروز ~۲۰–۲۵٪ سریع‌تر است (نویز ماشین/روز)؛ پس بخشی از delta مربوط به baseline است.
4. `checkedout_max=1` در هر دو، مستقل از بار، تأیید می‌کند فاز ۱ (آزادسازی اتصال در
   طول RAG/LLM) پس از تغییرات ۲–۵ نیز برقرار است.

---

## ۷) تفکیک Mock از Real

| مؤلفه | وضعیت در این اجرا |
| :--- | :--- |
| HTTP app، SQLite، pool، تراکنش، SSE، admission، quota، lifecycle turn | **real** (همان کد production) |
| retrieval (`retrieval_ms`) | **mock / اجرا نشد** — هیچ تماس engine نیست |
| generation (`inference_ms`) | **mock** — responder کلیدواژه‌ای |
| latency موتور | **simulated** توسط harness (`simulated_ms`) |
| GPU / VRAM | **اندازه‌گیری نشد** (مدل load نمی‌شود؛ فقط idle probe) |
| شبکهٔ client↔server | loopback؛ تأخیر WAN صفر |
| Kaggle / LM Studio / ngrok | **استفاده نشد** (LM Studio عمداً روی `127.0.0.1:9`) |
| Docker / Postgres واقعی | **اجرا نشد** (در این فاز لازم نبود) |

برای فاز ۶.۳ همین schema با `engine_mode: real` و URLهای واقعی استفاده می‌شود؛
فقط `retrieval_ms`/`inference_ms` مقدار واقعی می‌گیرند و VRAM/GPU اضافه می‌شود.

---

## ۸) تست‌ها (همه روی sandbox، venv پروژه)

| تست | نتیجه | لاگ |
| :--- | :---: | :--- |
| `tests/test_chat_guard.py` | ✅ 2/2 | `phase6/results/test-test_chat_guard.log` |
| `tests/test_token_budget.py` | ✅ 3/3 | `...test-token_budget.log` |
| `tests/test_memory.py` | ✅ همه | `...test-memory.log` |
| `tests/test_memory_autocapture.py` | ✅ 7/7 | `...test-memory_autocapture.log` |
| `tests/test_memory_injection.py` | ✅ 7/7 | `...test-memory_injection.log` |
| `tests/test_documents_phase21.py` | ✅ 6/6 | `...test-documents_phase21.log` |
| `tests/test_observability.py` | ✅ همه | `...test-observability.log` |
| `phase4/load_test.py` (۷ سناریو) | ✅ همه | `phase6/results/phase4-load-regression.log` |

نتیجهٔ regression فاز ۴ در اجرای امروز: quota=`200+429`، admission=`200+503`،
cancellation=`8×200` و همه `cancelled`، reindex هم‌زمان=`200+409`،
restart/recovery=`True`، restart تولید=`auto_recovered=True` و retry=۲۰۰.

**تست جدید این فاز:** `run_scenario.py` (harness) — چون هیچ تست موجودی P99/throughput/
TTFT/تفکیک مراحل/منابع را اندازه نمی‌گرفت. اجرای smoke خودش تست پذیرش ۶.۰ است.

---

## ۹) محدودیت‌ها و ریسک‌های ۶.۱ (صریح)

1. **Mock:** اعداد latency قابل استناد به ظرفیت واقعی RAG/LLM نیستند؛ فقط رفتار
   DB/pool/SSE/admission را می‌سنجند.
2. **Windows:** نویز scheduler و outlierهای تک‌نمونه (مثل `tx_ms_max`) دیده می‌شود؛
   ۶.۱ باید ۳ تکرار برای نقاط کلیدی داشته باشد.
3. **رشد DB در هر turn:** هر درخواست یک `chat_session` جدید می‌سازد. در soak ۳۰–۶۰
   دقیقه‌ای با ۲۵ کاربر، sandbox می‌تواند به ده‌ها هزار session برسد؛ برای ۶.۱ باید
   `session_id` پایدار یا سقف حجم artifact در نظر گرفته شود.
4. **Sampler:** هر نمونهٔ `/__bench/metrics` یک SELECT کوتاه اضافه می‌کند
   (`statements` ~۱ به‌ازای هر نمونه). در تفسیر آمار statements لحاظ شود.
5. **Runnerهای ویژهٔ ۶.۱** (`burst/ramp/cancel/quota/admission/multiworker`) فقط در
   `scenarios.yaml` تعریف شده‌اند؛ اجرای آن‌ها در ۶.۱ پیاده می‌شود (اجرای فعلی با
   پیام صریح `exit=2` رد می‌شود).
6. **VRAM/GPU، Kaggle، LM Studio، Docker/Postgres** در این محیط اجرا نشدند.
7. **venv shim:** `python.exe` در venv روی Windows یک launcher است؛ sampler عمداً
   PID واقعی گزارش‌شده توسط `/__bench/config` را نمونه‌برداری می‌کند (نه PID shim).

---

## ۱۰) فایل‌های ایجاد/تغییر‌یافته

**جدید (همه untracked؛ هیچ فایل tracked تغییر نکرد):**

```
project-audit/phase6/PHASE6_0_REPORT.md          ← همین گزارش
project-audit/phase6/bench/README.md             (119 lines)
project-audit/phase6/bench/scenarios.yaml        (199 lines)
project-audit/phase6/bench/collect_metrics.py    (818 lines)
project-audit/phase6/bench/run_scenario.py       (1078 lines)
project-audit/phase6/bench/report.py             (524 lines)
project-audit/phase6/bench/results/smoke-20261202T182409Z/
    run.json / run.md / server.log / sandbox_path.txt
project-audit/phase6/bench/runs/smoke-20261202T182409Z/sandbox-…/   ← sandbox اجرا
project-audit/phase6/results/test-*.log (۷ فایل) + phase4-load-regression.log
```

**Artifact جانبی برای مقایسه:** `project-audit/phase4/results/phase4-20261202T182350Z.json`
(اجرای مجدد regression فاز ۴؛ داخل پوشهٔ از قبل untracked).

**تغییر‌یافته در کد اپ:** هیچ. **Migration:** هیچ. **commit:** هیچ.

---

## ۱۱) معیار خروج ۶.۰

| معیار | وضعیت |
| :--- | :---: |
| یک دستور → artifact کامل JSON + Markdown | ✅ |
| SLO mock (p95 query<500، TTFT<300، 5xx=0) | ✅ PASS |
| DB زنده دست‌نخورده، `integrity=ok` | ✅ (sha قبل=بعد) |
| دیتاست ۲۲ سند indexed سالم | ✅ (۲۲ indexed؛ ۱ ردیف error از قبل موجود) |
| تفکیک روشن mock/real | ✅ (بخش ۷ + `mode_label` در JSON) |
| هم‌خوانی با فاز ۴ یا توضیح اختلاف | ✅ (بخش ۶) |
| بدون regression در تست‌های موجود | ✅ (۷ تست + ۷ سناریوی فاز ۴) |
| بدون commit | ✅ |

---

## ۱۲) آماده‌سازی ۶.۱ (اجرا نشده — نیازمند تأیید)

ماتریس در `bench/scenarios.yaml` آماده است:

* **B1** chat-mix: ۱/۵/۱۰/۲۵/۵۰/۱۰۰ کاربر، ۳۰۰s + warmup ۶۰s
* **B2** stream-heavy: ۱۰/۲۵/۵۰ کاربر
* **B3** burst ۰→۵۰/۱۰۰
* **B4** stress ramp تا شکست
* **B5** soak ۳۰–۶۰ دقیقه
* **B6** quota/rate (429) و admission (503)
* **B7** cancellation (۱۰/۵۰)
* **B8** multiworker (۲ worker)

کارهای ۶.۱: پیاده‌سازی runnerهای `burst/ramp/cancel/quota/admission/multiworker`،
تکرار ۳ باره + میانگین/انحراف، جدول ظرفیت و زانو (knee)، و **فقط پیشنهاد**
تنظیمات (بدون اعمال). هیچ تغییری در pool/WAL/busy_timeout/worker در ۶.۱ مجاز نیست.

---

**پایان فاز ۶.۰. بدون commit. منتظر تأیید صریح برای فاز ۶.۱ هستم.**
