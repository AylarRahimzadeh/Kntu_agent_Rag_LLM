# D1/D2 — بار واقعی موتور و رفع گلوگاه قفل (2026-12-12)

## خلاصه

- **D2 (baseline):** بار واقعی روی engine کگل با ۱/۵/۱۰/۲۰ درخواست هم‌زمان
  اجرا شد. throughput عملاً در ~۱.۷۵ rps اشباع می‌شود، p50 با هم‌زمانی خطی
  بالا می‌رود و `/health` تا ۶ ثانیه معطل می‌ماند. علت: یک `RLock` مشترک بین
  `search`، `rerank` و **حتی `health`**.
- **D1 (رفع):** قفل به read/write با سقف خواننده تبدیل شد، `health` کاملاً
  lock-free شد، و دو بازوی agentic می‌توانند rerank داخلی موتور را رد کنند
  (`rerank=false`) تا فقط یک `/rerank` نهایی زده شود.

## D2 — نتایج baseline (قبل از D1)

دستور:

```powershell
python testing/engine_load.py --levels 1,5,10,20 --duration 12
```

فایل خام: `load_before_d1.json`

| هم‌زمانی | درخواست | rps | p50 | p95 | p99 | health p99 | خطا |
|---|---|---|---|---|---|---|---|
| ۱ | ۱۰ | ۰.۷۸ | ۱.۲۴s | ۱.۶۶s | ۱.۷۳s | **۲۰۰۳ms** | ۰ |
| ۵ | ۲۱ | ۱.۳۵ | ۳.۵۰s | ۳.۹۸s | ۴.۵۳s | **۳۵۸۸ms** | ۰ |
| ۱۰ | ۲۷ | ۱.۵۹ | ۵.۷۰s | ۶.۶۲s | ۶.۹۵s | **۵۹۵۹ms** | ۰ |
| ۲۰ | ۴۰ | ۱.۷۵ | ۱۰.۸۱s | ۱۱.۹۴s | ۱۲.۶۶s | ۱۶۲۱ms | ۰ |

### تفسیر

- throughput از ۰.۷۸ به ۱.۷۵ rps می‌رسد و بعد **صاف می‌شود**؛ یعنی موتور
  موازی کار نمی‌کند، فقط صف می‌کشد.
- p50 تقریباً با هم‌زمانی خطی بالا می‌رود (۱.۲ → ۱۰.۸s) — نشانهٔ critical
  section سراسری.
- `health` با یک جستجوی ۱.۲ ثانیه‌ای هم گرسنه می‌شود و p99 چند ثانیه است؛
  یعنی load balancer / داشبورد در دمو می‌تواند موتور را «down» ببیند.
- صفر خطای HTTP: خود موتور پایدار است؛ مشکل **بهره‌وری** است نه پایداری.

## D1 — تغییرات پیاده‌شده

### ۱) `ReadWriteLock` (فایل جدید `utils/rwlock.py`)

- خواننده‌ها: `search`، `rerank`، `get_settings`، `chunks_status`.
- نویسنده‌ها: `update_settings`، `reindex`، `index_chunks`، `add_document`،
  `delete_document`.
- سقف خوانندهٔ هم‌زمان: `RAG_MAX_CONCURRENT_SEARCHES` (پیش‌فرض ۴) تا فشار GPU
  کنترل شود.
- نویسندهٔ در انتظار، خوانندهٔ جدید را بلاک می‌کند (جلوگیری از starvation
  هنگام rebuild).

### ۲) `health` بدون قفل

- شمارش‌های Chroma مستقیماً خوانده می‌شوند (ارزان و thread-safe)؛ اگر rebuild
  هم‌زمان باشد، exception گرفته می‌شود.
- `/health` حالا `code_rev="2026-12-12-d1"` و `max_concurrent_searches` را هم
  برمی‌گرداند تا بعد از redeploy مطمئن شویم کد جدید live است.

### ۳) `rerank=false` در `/search`

- `SearchRequest.rerank: Optional[bool]`؛ `None` = تنظیم ادمین.
- `RAGOrchestrator.search(..., rerank=False)` از over-retrieval و cross-encoder
  داخلی صرف‌نظر می‌کند و hybrid top-k را برمی‌گرداند.
- `_to_source(..., reranked=...)` برچسب `retriever` و score را درست می‌گذارد.
- سمت لپ‌تاپ: دو بازوی `collect_evidence` با
  `DUAL_RETRIEVAL_ENGINE_RERANK` (پیش‌فرض ۰ = خاموش) این فلگ را می‌فرستند؛
  پس هر turn agentic از «۲ rerank داخلی + ۱ rerank نهایی» به «۱ rerank نهایی»
  می‌رسد. برای بازگشت به رفتار قبلی: `DUAL_RETRIEVAL_ENGINE_RERANK=1`.

## تست‌ها

```
Agentic-RAG-Edu-main: 15 passed
  tests/test_rwlock.py (4)
  tests/test_engine_rerank_flag.py (5)
  tests/test_chroma_where.py (6)

backend: 525 passed
  + tests/test_dual_rerank_flag.py (3)
```

## بازتولید baseline کیفیت

`baseline_sources.json` شامل ۱۲ سؤال و top-12 منابع (doc_id/chunk_id/score) از
نسخهٔ **قبل از D1** است. بعد از redeploy، همان اسکریپت/سؤال‌ها اجرا و
overlap@10 با این فایل مقایسه می‌شود؛ افت شدید یعنی `rerank=false` به کیفیت
ضرر زده و باید `DUAL_RETRIEVAL_ENGINE_RERANK=1` شود.

```powershell
python testing/engine_quality_snapshot.py ^
  --baseline testing/reports/d1d2_engine_20261212/baseline_sources.json
```

اعتبارسنجی خودِ ابزار: همین مقایسه روی نسخهٔ فعلی (بدون تغییر) اجرا شد و
`overlap_at_10_mean = 1.0` داد؛ یعنی retrieval این build قطعی است و هر افت
بعد از redeploy واقعاً از تغییرات D1 می‌آید، نه از نویز.

## زیپ آماده برای redeploy

```
C:\Users\USER\Desktop\Agentic-RAG-Edu-engine-a5-20261210.zip   (187 فایل، D1)
C:\Users\USER\Desktop\Agentic-RAG-Edu-engine-a5-20261210-pre-d1.zip  (rollback)
```

بعد از آپلود: kernel restart → overlay → `create_app` → tunnel. تأیید:

```python
requests.get(f"{LOCAL}/health").json()["code_rev"]  # باید 2026-12-12-d1 باشد
```

سپس از لپ‌تاپ:

```powershell
python testing/engine_load.py --levels 1,5,10,20 --duration 12
```

معیار D1: throughput ≥ ۳× baseline (یعنی ≥ ~۵ rps) و `health p99 < 50ms`.

## ریسک‌ها

- اجرای هم‌زمان چند `search` روی یک مدل، به thread-safety توکنایزر/SentenceTransformer
  وابسته است؛ سقف ۴ خواننده برای همین گذاشته شد. اگر بعد از redeploy خطای
  عجیب دیدی، `RAG_MAX_CONCURRENT_SEARCHES=1` رفتار قبلی را برمی‌گرداند بدون
  rollback کد.
- `rerank=false` ترتیب بازوها را به hybrid تغییر می‌دهد؛ کیفیت نهایی به
  `/rerank` نهایی وابسته است. تا وقتی baseline overlap مقایسه نشود،
  `DUAL_RETRIEVAL_ENGINE_RERANK` پیش‌فرض خاموش است.
- load test ۲۰ هم‌زمان روی GPU اشتراکی کگل سنگین است؛ اگر session حساس است
  با `--levels 1,5` اجرا کن.
