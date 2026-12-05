# گزارش نهایی تست‌ها و منطق پشت آن‌ها

تاریخ: ۳۰ آبان ۱۴۰۵ (۲۰۲۶-۱۱-۲۱)  
دامنه: مسیر چت وب‌اپ (`KNTU-Agentic-RAG-Chatbot-main/backend`)، موتور RAG روی Kaggle و LM Studio.

این گزارش پاسخ می‌دهد: چه تست‌هایی اجرا شد، هر تست چه سؤالی را جواب می‌دهد، چرا این‌طور طراحی شده، چه اعدادی به‌دست آمد و چه نتیجه‌ای از آن‌ها گرفته‌ایم.

---

## ۱) نقشهٔ معماری و مرزهای اندازه‌گیری

```text
مرورگر / فرانت‌اند
        │  HTTP / SSE
        ▼
FastAPI وب‌اپ (یک worker، SQLite WAL)
        │  /search + /rerank
        ▼
موتور RAG روی Kaggle (Chroma + BGE-M3 + reranker)
        │
        └── تولید پاسخ: LM Studio (gemma-4-e4b) از طریق تونل
```

سه مرز مستقل برای اندازه‌گیری وجود دارد:

1. **وب‌اپ + SQLite + SSE** (بدون موتور و LLM)
2. **موتور RAG** (`/search` و `/rerank`)
3. **تولید پاسخ LLM** (stream و non-stream)

منطق اصلی: اگر این سه را قاطی اندازه بگیریم، نمی‌فهمیم گلوگاه کجاست. بنابراین ابتدا Mock (مرز ۱)، سپس هر مرز جداگانه، و در پایان end-to-end واقعی.

---

## ۲) تست‌های پایه (حالت Mock) — چه چیزی را جدا می‌کنند؟

منبع: `testing/reports/mock-baseline.md` و `testing/jmeter/`.

| تست | سؤال | منطق |
|---|---|---|
| J01 Smoke | آیا قرارداد endpointها سالم است؟ | اجرای تک‌تک مسیرها با کد/وضعیت انتظاری |
| J02 Auth matrix | آیا نقش‌ها درست محدود شده‌اند؟ | student/admin/supervisor و هدر جعلی |
| J03 Load | وب‌اپ با ۱/۵/۱۰/۲۵/۵۰ thread چقدر ظرفیت دارد؟ | mix واقعی چت با think-time ۱–۳s |
| J04 Burst/Spike/Contention/Soak | نقطهٔ شکست کجاست؟ | burst هم‌زمان، spike، نوشتن پیوسته، ۳۰ دقیقه soak |
| J05 SSE | قرارداد استریم و TTFB/TTFT چیست؟ | ۲۰ استریم، بررسی `meta→token→done` |
| J06 Errors | ورودی بد چه پاسخی می‌گیرد؟ | JSON نامعتبر، سؤال خالی، session غلط، injection |
| J07 DB | تنظیمات SQLite چیست؟ | WAL/busy_timeout/پیوستگی DB |

### اعداد Mock

| اجرا | Threads | نمونه | Throughput | خطا | p95 |
|---|---:|---:|---:|---:|---:|
| J03a | ۱ | ۵۹ | ۰٫۵۱ req/s | ۰٪ | ۱۹ms |
| J03b | ۵ | ۷۳۲ | ۲٫۴۶ | ۰٪ | ۲۲ms |
| J03c | ۱۰ | ۱۴۰۸ | ۴٫۷۴ | ۰٪ | ۱۲۴ms |
| J03d | ۲۵ | ۳۳۵۲ | ۱۱٫۲۶ | ۰٪ | ۳۲ms |
| J03e | ۵۰ | ۶۷۷۸ | ۲۲٫۴۵ | ۰٪ | ۶۰ms |
| J04 burst (۲۰) | ۲۰ | ۲۰ | — | ۰٪ | ۴۲۵ms |
| J04 spike (۳۰/۵s) | ۳۰ | ۵۶۳ | — | ۱۰٫۶۶٪ timeout | ۳۰s |
| J04 write contention (۵۰×۱۰) | ۵۰ | ۵۰۰ | — | **۱۰۰٪** | — |
| J04 soak (۱۰×۳۰m) | ۱۰ | ۸۸۶۱ | ۴٫۹۳ | ۰٪ | ۲۶ms |
| J05 SSE | — | ۲۰ | — | ۰٪ | TTFB ۵۴ms |

**تفسیر:** این اعداد توان **وب‌اپ و SQLite** هستند، نه توان محصول. در ۵۰ thread با think-time، ۲۲٫۴۵ req/s و بدون خطا؛ اما بدون think-time و با نوشتن پیوسته، استخر DB و accept loop ویندوز می‌شکند. همین شد مبنای Finding **F1**.

---

## ۳) فاز ۱-الف — ریشه‌یابی پاسخ خالی

### مشاهده

در تست واقعی اولیه، از هم‌زمانی ۲ به بالا بیشتر پاسخ‌ها HTTP 200 اما **خالی** بودند:

| همزمانی | موفق/کل | پاسخ خالی |
|---:|---:|---:|
| ۱ | ۶/۶ | ۰ |
| ۲ | ۳/۱۲ | ۹ |
| ۴ | ۳/۲۴ | ۲۱ |
| ۸ | ۲/۳۲ | ۳۰ |

### منطق ریشه‌یابی

سه فرض را جدا آزمودیم:

1. **موتور RAG ضعیف است؟** → `/search` مستقیم: در همهٔ سطوح ۸ منبع برگشت.
2. **non-streaming LLM مشکل دارد؟** → ۸/۸ موفق.
3. **streaming LLM مشکل دارد؟** → ۱/۲، ۱/۴، ۳/۸ بدنهٔ خالی.

**نتیجه:** استریم هم‌زمان LM Studio/تونل پاسخ خالی می‌داد؛ مسیر چت از `_stream_chat` استفاده می‌کرد.

### اصلاح

- `POST /api/chat/query` به **non-streaming** منتقل شد.
- در `/stream` اگر هیچ توکنی نرسد، **fallback خودکار به non-streaming**.
- اگر باز هم خالی بود، پاسخ جایگزین + منابع برگردانده می‌شود؛ هرگز پاسخ خالی.

### نتیجه

| همزمانی | قبل موفق/کل | بعد موفق/کل | قبل p95 | بعد p95 |
|---:|---:|---:|---:|---:|
| ۱ | ۶/۶ | ۶/۶ | ۱۱٫۴s | ۱۱٫۹s |
| ۲ | ۳/۱۲ | ۹/۹ | ۱۳٫۷s | ۱۹٫۱s |
| ۴ | ۳/۲۴ | ۱۶/۱۶ | ۱۴٫۷s | ۲۰٫۶s |
| ۸ | ۲/۳۲ | ۲۴/۲۴ | ۱۹٫۱s | ۲۹٫۳s |

گزارش: `testing/reports/capacity_20261121-161915/` (قبل) و `...-163359/` (بعد).

---

## ۴) فاز ۱ — DB و کنترل همزمانی

### منطق

Finding F1 می‌گفت هر چت v2 یک `SessionLocal` دوم در `_load_history` باز می‌کند (۲ اتصال/درخواست) و استخر پیش‌فرض ۵+۱۰ تحت نوشتن پیوسته اشباع می‌شود. راه‌حل:

- همان `db` درخواست به `_load_history` پاس شود.
- `pool_size=10`، `max_overflow=20`، `pool_timeout=10`.
- admission control: حداکثر ۲۰ چت هم‌زمان، صف ۳۰ ثانیه، سپس **503**؛ rate limit ۱۲۰/دقیقه → **429**.
- `_chat_slot` قبل از `get_db` اجرا می‌شود تا درخواست در صف، اتصال DB نگیرد.

### نتایج

| همزمانی | موفق/کل | خطا | Throughput | p95 |
|---:|---:|---:|---:|---:|
| ۱ | ۶/۶ | ۰ | ۰٫۰۸۹ | ۱۲٫۲s |
| ۲ | ۹/۹ | ۰ | ۰٫۱۱۷ | ۲۸٫۳s |
| ۴ | ۱۶/۱۶ | ۰ | ۰٫۲۱۳ | ۲۲٫۱s |
| ۸ | ۲۴/۲۴ | ۰ | ۰٫۳۰۰ | ۲۹٫۱s |
| ۲۰ | **۲۰/۲۰** | ۰ | ۰٫۳۷۹ | ۵۱٫۵s |
| ۵۰ | ۲۸/۵۰ | **۲۲×503 کنترل‌شده** | ۰٫۳۱۵ | ۸۶٫۲s |

- ۵۰ هم‌زمان: هیچ 500، هیچ timeout ۳۰ ثانیه‌ای، هیچ `database is locked`، هیچ `QueuePool limit` و هیچ مرگ accept loop.
- منطق 503: بار بیشتر از ظرفیت، به‌جای انتظار بی‌پایان یا خرابی DB، سریع و قابل‌بازیابی رد می‌شود.

گزارش: `testing/reports/PHASE1_CONCURRENCY.md`.

---

## ۵) فاز ۲ — بودجه و رزرو توکن

### منطق

بدون سقف، سه خطر وجود دارد: پرامپت از context مدل عبور کند، هزینه بی‌حساب رشد کند، و چند درخواست هم‌زمان سهمیه را رد کنند. بنابراین:

- تخمین محافظه‌کارانهٔ فارسی: **۲ کاراکتر/توکن** (به‌جای `len/4` که کم‌برآورد می‌کرد).
- سقف ورودی ۱۰٬۰۰۰، خروجی ۱۰۲۴، سؤال ۲۰۰۰ کاراکتر.
- منابع تا ۶۰۰۰ توکن، تاریخچه ۶×۳۰۰ کاراکتر؛ سقف نهایی در `build_policy_messages`.
- **رزرو** `10000+1024` قبل از LLM، **تسویه** با مصرف واقعی/تخمینی بعد از پاسخ.
- سهمیهٔ روزانه per-user = ۱٬۰۰۰٬۰۰۰ توکن؛ عبور → **429**.
- ثبت `prompt_tokens`، `completion_tokens`، `token_model`، `token_estimated` روی پیام assistant.

### منطق تفکیک از Gemini

`gemini_rate_limiter` سهمیهٔ کلید Gemini را برای **تبدیل PDF** رزرو می‌کند؛ هیچ ارتباطی با توکن چت ندارد. `token_budget` مالک سهمیهٔ چت است.

### تأیید واقعی

یک پرسش واقعی: `mock=false`، ۲ منبع، `prompt_tokens=5880`، `completion_tokens=131`، مدل `gemma-4-e4b`، `token_estimated=true`.  
یعنی سقف‌ها رعایت شدند و accounting روی مسیر واقعی کار می‌کند.

گزارش: `project-audit/evidence/token_budget_evidence.md`.

---

## ۶) فاز ۳ — توان واقعی RAG + LLM

### طراحی

- سؤال ثابت، تاریخچهٔ ۴ پیامی (چندنوبتی واقعی).
- سطوح ۱/۲/۴/۸/۱۶، هر سطح ۶۰ ثانیه، closed-loop.
- معیار موفقیت: HTTP 200 + `mock=false` + پاسخ غیرخالی.
- «offline» جدا شمرده شد تا پاسخ جایگزین با پاسخ تولیدشده قاطی نشود.

### نتیجهٔ end-to-end

| همزمانی | موفق/کل | خطا | خالی | Offline | Throughput | p50 | p95 |
|---:|---:|---:|---:|---:|---:|---:|---:|
| ۱ | ۶/۶ | ۰ | ۰ | ۰ | ۰٫۰۹۵ | ۱۰٫۶s | ۱۰٫۷s |
| ۲ | ۱۰/۱۰ | ۰ | ۰ | ۰ | ۰٫۱۳۶ | ۱۴٫۲s | ۱۷٫۱s |
| ۴ | ۱۶/۱۶ | ۰ | ۰ | ۰ | ۰٫۲۱۰ | ۱۷٫۵s | ۲۲٫۵s |
| ۸ | ۲۴/۲۴ | ۰ | ۰ | ۰ | **۰٫۲۹۹** | ۲۵٫۰s | ۲۹٫۶s |
| ۱۶ | ۳۲/۳۲ | ۰ | ۰ | ۰ | ۰٫۲۸۷ | ۵۴٫۳s | ۶۶٫۰s |

### تفکیک با `/search` تنها

| همزمانی | Wall | میانگین | منابع |
|---:|---:|---:|---:|
| ۱ | ۲٫۲s | ۲٫۲s | ۸ |
| ۲ | ۲٫۸s | ۲٫۴s | ۸ |
| ۴ | ۴٫۸s | ۳٫۱s | ۸ |
| ۸ | ۸٫۶s | ۵٫۱s | ۸ |
| ۱۶ | ۱۶٫۰s | ۸٫۸s | ۸ |

در ۱۶ هم‌زمان: از ۵۴s p50، حدود ۹s موتور و بقیه تولید/صف LLM است.

**حد امن: ۸ هم‌زمان.** بعد از ۸، throughput تقریباً ثابت و latency دو برابر می‌شود.

گزارش: `testing/reports/capacity_20261121-194834/README.md`.

---

## ۷) فاز ۴ — مشاهده‌پذیری

### منطق

بدون `request_id` و زمان هر مرحله، نمی‌توان گفت کندی از کجاست. بنابراین:

- `request_id` و `session_id` در contextvars و همهٔ لاگ‌ها.
- مراحل: `queue`، `condense`، `search`، `search.condensed`، `rerank`، `generation`، `chat.total`.
- شمارنده: requests/success/error/mock/offline/429/503 و توکن.
- `GET /api/admin/metrics` برای snapshot.
- `chat/stats` از سه کوئری به یک aggregate + دو ایندکس.

### نمونهٔ ۴ هم‌زمان

| مرحله | p50 | p95 |
|---|---:|---:|
| queue | ۰٫۹ms | ۹۵ms |
| condense | ۲٬۳۲۲ms | ۲٬۸۹۲ms |
| search | ۲٬۷۰۵ms | ۳٬۴۰۷ms |
| generation | ۹٬۷۱۳ms | ۱۱٬۲۷۳ms |
| chat.total | ۱۴٬۷۶۶ms | ۱۷٬۵۸۴ms |

**نتیجه:** تولید پاسخ غالب است؛ سپس search و condense. DB و admission در این سطح گلوگاه نبودند.

گزارش: `project-audit/evidence/observability_evidence.md`.

---

## ۸) تست‌های واحد و رگرسیون

| تست | چه چیزی را تضمین می‌کند |
|---|---|
| `test_structure_analysis.py` (۳۶) | درخت ساختار، جدول به‌عنوان گره مستقل، اسپلیت سطری، حفظ ترتیب |
| `test_token_budget.py` (۳) | تخمین، رزرو/تسویه، 429 سهمیه، سقف پرامپت policy |
| `test_chat_guard.py` (۲) | صف 503 و rate limit 429 |
| `test_observability.py` (۱) | شمارنده، percentile، مجموع توکن، context |
| `test_gemini_split.py` (۴) | شکستن PDF برای Gemini |
| `test-markdown-tables.mjs` | پارسر GFM جدول در فرانت‌اند |

---

## ۹) نتیجه‌گیری و تصمیم‌ها

1. **گلوگاه Mock ≠ گلوگاه واقعی.** Mock سقف وب‌اپ را نشان می‌داد (۲۲٫۴۵ req/s)، اما محصول واقعی به موتور/LLM وابسته است.
2. **پاسخ خالی استریم** با fallback non-streaming و مسیر non-stream برای `/query` حل شد.
3. **F1** با Session مشترک، pool بزرگ‌تر و admission control کنترل شد؛ ۵۰ هم‌زمان دیگر سرور را نمی‌کشد و مازاد 503 می‌گیرد.
4. **توان واقعی** حدود **۰٫۳۰ req/s** و حد امن **۸ هم‌زمان** است؛ ۱۶ هم جواب می‌دهد اما p95 ≈ ۶۶s.
5. **بودجهٔ توکن** با تخمین محافظه‌کارانه، رزرو/تسویه و سهمیهٔ روزانه فعال است؛ توکنایزر دقیق و usage خود provider هنوز باقی است.
6. **مشاهده‌پذیری** اکنون می‌گوید هر درخواست چقدر در صف/بازیابی/تولید بوده و چقدر توکن مصرف کرده.

---

## ۱۰) محدودیت‌ها

- اعداد مطلق به Kaggle/ngrok و مدل وابسته‌اند؛ یک محیط واحد.
- تست واقعی با یک مدل (`gemma-4-e4b`) و یک collection (۲۲ سند/۳۸۰ chunk).
- توکن‌ها تخمینی‌اند (۲ کاراکتر/توکن)؛ provider usage block استفاده نشده.
- متریک‌ها in-process و تک‌worker هستند؛ با چند worker/ری‌استارت صفر می‌شوند.
- ۵۰ هم‌زمان عمداً 503 می‌دهد؛ این «شکست» نیست، backpressure طراحی‌شده است.

---

## ۱۱) بازتولید

```powershell
# Mock baseline (J03/J04/J05/J07) — نیاز به JMeter
cd D:\Thesis\final_match\testing
powershell -NoProfile -File scripts\run_load_suite.ps1 -Suite J03

# تست واقعی (موتور + LLM روشن)
cd D:\Thesis\final_match
KNTU-Agentic-RAG-Chatbot-main\backend\.venv\Scripts\python.exe `
  testing\scripts\capacity_real.py --levels 1,2,4,8,16 --duration 60

# تست‌های واحد
cd KNTU-Agentic-RAG-Chatbot-main\backend
.\.venv\Scripts\python.exe tests\test_token_budget.py
.\.venv\Scripts\python.exe tests\test_chat_guard.py
.\.venv\Scripts\python.exe tests\test_observability.py
```

---

## ۱۲) فایل‌های شاهد

| موضوع | مسیر |
|---|---|
| Mock baseline | `testing/reports/mock-baseline.md` |
| پاسخ خالی: قبل/بعد | `testing/reports/capacity_20261121-161915/`, `...-163359/` |
| فاز ۱ | `testing/reports/PHASE1_CONCURRENCY.md` |
| فاز ۳ | `testing/reports/capacity_20261121-194834/` |
| فاز ۴ | `project-audit/evidence/observability_evidence.md` |
| بودجهٔ توکن | `project-audit/evidence/token_budget_evidence.md` |
| جمع‌بندی | `testing/reports/CAPACITY_SUMMARY.md` |
| رودمپ | `testing/README.md (roadmap archived)` |
