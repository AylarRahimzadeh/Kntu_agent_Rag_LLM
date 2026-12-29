# testing/

تست‌های **حالت Mock** (بدون موتور RAG و بدون مدل generation).
همهٔ نتایج این پوشه **`mock / infrastructure-only`** هستند و هیچ‌کدام معیار «کیفیت RAG» یا «عملکرد سیستم واقعی» نیستند.

- نقشهٔ راه و دامنه: [`ROADMAP_MOCK_TESTING.md`](./ROADMAP_MOCK_TESTING.md)
- گزارش baseline: [`reports/mock-baseline.md`](./reports/mock-baseline.md)
- JMeter: `jmeter/plans/` — smoke، auth، load، concurrency، streaming، errors، DB
- promptfoo: `promptfoo/` — harness smoke و assertionهای ساختاری
- اسکریپت‌ها: `scripts/`

## پیش‌نیازها (نصب‌شده در این ماشین)

| ابزار | نسخه | مسیر |
|---|---|---|
| Temurin JDK | 21.0.13 | `C:\Program Files\Eclipse Adoptium\jdk-21.0.13.9-hotspot` |
| Apache JMeter | 5.6.3 | `D:\tools\apache-jmeter-5.6.3` |
| promptfoo | 0.125.1 | `npm -g` |
| sqlite-jdbc | 3.46.1.3 | `jmeter/lib/` (gitignored) |

`run_jmeter.ps1` خودش `JAVA_HOME` و `PATH` را تنظیم می‌کند؛ نیازی به ست کردن دستی نیست.

## ۱) بکاپ و اجرای بک‌اند mock

```powershell
# بکاپ (یک‌بار pristine ساخته می‌شود + نسخهٔ timestamp‌دار در هر اجرا)
cd testing
powershell -NoProfile -File scripts\backup_db.ps1

# بک‌اند با RAG_REMOTE_URL اجباری خالی (بدون Kaggle/ngrok)
& ..\KNTU-Agentic-RAG-Chatbot-main\backend\.venv\Scripts\python.exe scripts\run_backend_mock.py
```

`run_backend_mock.py` یک هارنس تست است: قبل از import کردن `main` مقدار `RAG_REMOTE_URL=""` را در همان پروسه می‌گذارد. دلیل: در ویندوز مقداردهی `$env:X=""` متغیر را حذف می‌کند و بعد `load_dotenv` مقدار `.env` را برمی‌گرداند.

Smoke:

```powershell
& ..\KNTU-Agentic-RAG-Chatbot-main\backend\.venv\Scripts\python.exe scripts\smoke.py
```

## ۲) JMeter

همهٔ دستورها از پوشهٔ `testing/` اجرا می‌شوند (مسیرهای CSV نسبی‌اند):

```powershell
# functional / auth / streaming / errors
powershell -NoProfile -File scripts\run_jmeter.ps1 -Plan J01_smoke.jmx -Label J01
powershell -NoProfile -File scripts\run_jmeter.ps1 -Plan J02_auth_matrix.jmx -Label J02
powershell -NoProfile -File scripts\run_jmeter.ps1 -Plan J05_streaming.jmx -Label J05
powershell -NoProfile -File scripts\run_jmeter.ps1 -Plan J06_errors.jmx -Label J06

# load: J03a (1) … J03e (50 thread)
powershell -NoProfile -File scripts\run_load_suite.ps1 -Suite J03

# concurrency: burst + spike + write contention
# NOTE: a continuous 50-writer contention run kills uvicorn's accept loop on
# Windows (finding F1) — restart the backend before the soak:
powershell -NoProfile -File scripts\run_jmeter.ps1 -Plan J04_concurrency_burst.jmx `
  -Label J04_fast -ExtraArgs "-Jsoak.threads=0 -Jsoak.duration=5"

# restart backend, then soak 30m alone:
powershell -NoProfile -File scripts\start_backend.ps1
powershell -NoProfile -File scripts\run_jmeter.ps1 -Plan J04_concurrency_burst.jmx `
  -Label J04_soak -ExtraArgs "-Jburst.loops=0 -Jspike.threads=0 -Jcontention.threads=0 -Jsoak.threads=10 -Jsoak.duration=1800"

# database checks (بعد از load)
powershell -NoProfile -File scripts\run_load_suite.ps1 -Suite J07
```

خلاصهٔ متریک‌ها:

```powershell
& ..\KNTU-Agentic-RAG-Chatbot-main\backend\.venv\Scripts\python.exe scripts\jtl_stats.py `
  jmeter\results\J03c.jtl jmeter\results\J03d.jtl jmeter\results\J03e.jtl
```

خروجی‌ها: `jmeter/results/*.jtl`، `*.summary.json`، `*-report/index.html`، و `J05_sse_metrics.jsonl`.

تغییر هدف/پارامترها بدون ویرایش JMX:

```powershell
-Jhost=127.0.0.1 -Jport=8000 -Juser=student
-Jthreads=10 -Jramp=30 -Jduration=300
```

## ۳) promptfoo

```powershell
cd promptfoo
promptfoo eval -c promptfooconfig.yaml            --no-cache -o results/P01.json  # harness + self-test (۱ fail عمدی)
promptfoo eval -c promptfooconfig.structural.yaml --no-cache -o results/P02.json  # ۷۰ سناریو، فقط ساختاری
promptfoo eval -c promptfooconfig.routing.yaml    --no-cache -o results/P03.json
promptfoo eval -c promptfooconfig.negative.yaml   --no-cache -o results/P04.json
promptfoo eval -c promptfooconfig.judge.yaml      --no-cache -o results/P05.json  # اختیاری
```

برای P05 (فقط judge، نه کیفیت):

```powershell
$env:NODE_USE_ENV_PROXY = "1"
$env:HTTPS_PROXY = "http://127.0.0.1:10808"
$env:GOOGLE_API_KEY = "<از backend/.env>"
```

> **هشدار دامنه:** `P02` و `P03` صریحاً `mock === true` را assert می‌کنند و فقط
> برای فاز mock هستند. در حالت واقعی **نباید** به‌عنوان نتیجهٔ پایان‌نامه گزارش
> شوند؛ برای حالت واقعی از `P06` استفاده کن (زیر).

## ۳ب) حالت واقعی — `P06` (غیرماک)

پیش‌نیاز: بک‌اند روی ۸۰۰۰ بالا باشد و `RAG_REMOTE_URL` + `LMSTUDIO_*` به موتور و
سرویس تولیدِ زنده وصل باشند.

```powershell
cd testing
powershell -NoProfile -File scripts\run_real.ps1 -Limit 5   # دود (۵ سؤال، ~۱ دقیقه)
powershell -NoProfile -File scripts\run_real.ps1            # کامل (۶۲ سؤال تک‌نوبتی، ~۱۲ دقیقه)
```

`P06` از `agentic_v2/scenarios.jsonl` ساخته می‌شود و برخلاف `P02`:

- `mock === false` را الزامی می‌کند (اگر تونل/موتور بخوابد، تست fail می‌شود نه اینکه
  عدد جعلی بدهد)،
- سیاست استناد هر سناریو را از `checks` می‌خواند: `required` ⇒ وجود `[n]`،
  `forbidden` ⇒ نبود آن، و ایندکس استناد باید در بازهٔ منابع باشد،
- اگر پاسخ «یافت نشد» باشد، منابع باید خالی باشند،
- `score ∈ [0,1]`، `doc_name/excerpt/retriever` غیرخالی، و آستانهٔ تأخیر ۹۰ ثانیه.

خروجی‌ها (timestamp‌دار، baselineهای mock را overwrite نمی‌کنند):

```
promptfoo/results/P06_real_<ts>.json
promptfoo/results/P06_real_<ts>.meta.json   # boot_id، مدل‌ها، chunks، git HEAD
```

اجرای سریالی (`--max-concurrency 1`) عمدی است: خط لوله GPU-bound است و SQLite
تک‌نویسنده؛ همزمانی فقط ۵۰۰ تولید می‌کند. (برای رفع همان مشکل، `PRAGMA
journal_mode=WAL` و `busy_timeout` در `backend/database.py` فعال شده است.)


بازتولید test caseها از `agentic_v2/scenarios.jsonl`:

```powershell
& ..\..\KNTU-Agentic-RAG-Chatbot-main\backend\.venv\Scripts\python.exe scripts\gen_cases.py
```

## ۴) بازگردانی دیتابیس

بعد از پایان تست‌ها بک‌اند را ببندید و:

```powershell
powershell -NoProfile -File scripts\restore_db.ps1
```

## نکته‌های فنی

- `X-Demo-User` یک **شیم دمو** است، نه توکن. جعل آن آسان است و در گزارش به‌عنوان known limitation ثبت شده.
- CSVهای JMeter با UTF-8 **بدون BOM** ذخیره می‌شوند تا نام ستون اول خراب نشود؛ JVM با `-Dfile.encoding=UTF-8` اجرا می‌شود.
- درایور JDBC در `jmeter/lib` است و با `-Juser.classpath` به JMeter داده می‌شود؛ همچنین `JDBCDataSource` به فیلد اجباری `timeout` (Max Wait) نیاز دارد و هر `JDBCSampler` باید `queryType` صریح داشته باشد.
- `busy_timeout` در فایل SQLite ذخیره نمی‌شود؛ J07 آن را فقط به‌صورت اطلاعاتی ثبت می‌کند.
- `POST /api/chat/stream` با HTTP Sampler معمولی تست نمی‌شود (بافر می‌کند). J05/J01 از JSR223 + `java.net.http.HttpClient` با **HTTP/1.1** استفاده می‌کنند (uvicorn درخواست h2c upgrade جاوا را با 400 رد می‌کند).
- برای وزن ۷۰/۱۵/۱۰/۵ از `RandomController` با ۱۴/۳/۲/۱ فرزند استفاده شده (بدون نیاز به پلاگین).

## ۵) سنجه و آزمایش‌های node-aware (فاز ۰ تا ۲)

- کارت امتیاز چرخهٔ توسعه (k=1/4/5/10، strict/canonical/alias، تفکیک جدولی/دسته و diff برد/باخت):
  ```powershell
  python testing\node_scorecard.py --run testing\reports\<run> --baseline testing\reports\phase1_prod_v3_all167_20261228 --out-dir testing\reports\<scorecard>
  ```
- بازتولید آزمایش فاز ۲ روی سرور زنده (استخر hybrid ← امتیاز `/rerank` ← grid ← ساخت اجرای نهایی):
  ```powershell
  python testing\phase2_collect_candidates.py --out-dir testing\reports\phase2_prod_v3_hybrid40_20261228 --top-k 40 --workers 2
  python testing\phase2_rerank_collect.py --pools-dir testing\reports\phase2_prod_v3_hybrid40_20261228 --out-dir testing\reports\phase2_prod_v3_rerank_pathprefix_20261228 --passage-mode path_prefix --skip-negatives --workers 3
  python testing\phase2_ab_grid.py --pools-dir testing\reports\phase2_prod_v3_hybrid40_20261228 --rerank-dir testing\reports\phase2_prod_v3_rerank_pathprefix_20261228 --out-dir testing\reports\phase2_prod_v3_grid_pathprefix_20261228
  python testing\phase2_score_rerank.py --pools-dir testing\reports\phase2_prod_v3_hybrid40_20261228 --rerank-dir testing\reports\phase2_prod_v3_rerank_pathprefix_20261228 --out-dir testing\reports\phase2_prod_v3_path32_alpha005_20261228 --pool-limit 32 --alpha 0.05 --dedup-path
  ```
- گزارش کامل فاز ۲: `testing/reports/phase2_v3/PHASE2_REPORT.md`.
