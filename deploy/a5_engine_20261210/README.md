# A5 engine deploy bundle (2026-12-10)

## وضعیت فعلی

- Kaggle engine بالاست: `/health` = 1861/1861/1861.
- chunks جدید با `POST /chunks` روی index رفت (۱۸۶۱ رکورد، ۲۰۰ OK).
- `approval_date=1402/07/01` در search live دیده می‌شود.
- اما `calendar`/`amendment_date`/`effective_date` هنوز null هستند و
  `/chunks/status?build_id=phase3-v1` صفر است → **کد deployشده قدیمی است**.

## فایل‌هایی که باید در notebook جایگزین شوند

همهٔ این پنج فایل از commit `8dc5035` (PE-T22 prep) لازم‌اند:

| فایل | چرا لازم است |
|---|---|
| `serving/phase3_indexer.py` | `amendment_date`/`parent_doc_id` و `build_id` را در metadata chunk می‌نویسد |
| `serving/engine_manager.py` | `_to_source` فیلدهای `amendment_date`/`parent_doc_id`/`calendar`/`effective_date`/`valid_until` را برمی‌گرداند |
| `modules/vector_store/chroma_store.py` | default metadata keys برای `amendment_date`/`parent_doc_id`/`calendar` را نگه می‌دارد |
| `pipeline/rag_orchestrator.py` | فیلدهای metadata را در source/prompt عبور می‌دهد |
| `modules/generation/rag_prompt.py` | header پرامپت شامل اصلاحیه/اعتبار/سند والد می‌شود |

> `serving/app.py` لازم نیست؛ endpointهای `/chunks` و `/chunks/status` در نسخهٔ
> deployشده وجود دارند (همین الان با آن‌ها push کردیم).

## دیتاست chunks

فایل جدید:

```
dataset-audit/knowledge/chunks.jsonl
sha256 = e648ffdc744a47640c097b48d798f555f286b5154363203bcae39a5a4d178fa1
```

مسیر فعلی engine:

```
/kaggle/input/datasets/aylarrahimzadeh/kntu-phase3-chunks/chunks.jsonl
```

> ⚠️ اگر notebook با `RAG_INDEX_SEED=1` و همان dataset قدیمی restart شود،
> index با chunks قدیمی seed می‌شود و push فعلی از بین می‌رود.
> یکی از این دو کار لازم است:
>
> - dataset `kntu-phase3-chunks` را با `dataset-audit/knowledge/chunks.jsonl`
>   جدید جایگزین کن؛ یا
> - با `RAG_INDEX_SEED=0` restart کن و بعد از بالا آمدن دوباره
>   `POST /chunks` را با chunks جدید بزن.

### خطای `corpus hash is '480a565d4976'`

این hash مربوط به نسخهٔ **قبل از A2c** است و دقیقاً با این فایل محلی برابر است:

```
dataset-audit/backups/p1_apply_20261209_193346/knowledge/chunks.jsonl
sha256 = 480a565d497632e82b3b8aa94ae891f39b2757bb44b592f5b46b456d37b16c17
```

یعنی دیتاست Kaggle هنوز chunks قدیمی (۳.۰۵ MB) را دارد، نه فایل نهایی (۳.۱۰ MB).
گارد عمداً جلوی rebuild را گرفته تا تاریخ‌ها به عقب برنگردند.

نسخهٔ درست:

```
dataset-audit/knowledge/chunks.jsonl
sha256 = e648ffdc744a47640c097b48d798f555f286b5154363203bcae39a5a4d178fa1
size   = ~3.10 MB
```

دو راه:

1. **دیتاست را به‌روز کن (توصیه‌شده):** در Kaggle → دیتاستی که سلول دیتاست
   چاپ می‌کند (`chunks.jsonl: ...`) → Upload → New version با فایل
   `dataset-audit/knowledge/chunks.jsonl` → Save. بعد سلول‌های ۲ به بعد را
   دوباره اجرا کن.
2. **آپلود سریع:** `chunks.jsonl` جدید را در `/kaggle/working/` بگذار و در
   سلول دیتاست `CHUNKS_FILE = "/kaggle/working/chunks.jsonl"` را ست کن
   (متغیر از قبل در نوتبوک وجود دارد). این راه فقط برای همان سشن است.

> سلول دیتاست خط `chunks.jsonl: <path>` و `corpus hash:` را چاپ می‌کند؛
> همان مسیر، دیتاستی است که باید عوض شود. اگر هم `phase3-engine` و هم
> `kntu-phase3-chunks` فایل chunks داشته باشند، اولی انتخاب می‌شود.

## ساخت bundle آماده

```powershell
powershell -ExecutionPolicy Bypass -File deploy\a5_engine_20261210\prepare_upload.ps1
```

خروجی در `deploy/a5_engine_20261210/upload/` ساخته می‌شود:

```
upload/
  serving/phase3_indexer.py
  serving/engine_manager.py
  modules/vector_store/chroma_store.py
  pipeline/rag_orchestrator.py
  modules/generation/rag_prompt.py
  chunks.jsonl
```

## زیپ آمادهٔ engine

```
D:\Thesis\kntu-rag-release\deploy\a5_engine_20261210\upload\Agentic-RAG-Edu-engine-a5-20261210.zip
```

- ۱۸۳ فایل، ~۰.۹۵ MB
- نسخهٔ کپی‌شده روی Desktop:
  `C:\Users\USER\Desktop\Agentic-RAG-Edu-engine-a5-20261210.zip`
- شامل `serving/`, `modules/`, `pipeline/`, `core/`, `config/`, `requirements.txt` و
  `A5_DEPLOY_README.md`
- پنج فایل A5 داخل زیپ هستند.

ساخت مجدد با PowerShell:

```powershell
powershell -ExecutionPolicy Bypass -File deploy\a5_engine_20261210\build_engine_zip.ps1
```

دو راه آپلود در Kaggle، هر دو پشتیبانی می‌شوند:

1. **زیپ فایل** در `/kaggle/working/Agentic-RAG-Edu-engine-a5-20261210.zip`
2. **دیتاست** — Kaggle زیپ را خودش استخراج می‌کند و مسیرش این‌طور می‌شود:

```
/kaggle/input/phase3-engine/Agentic-RAG-Edu-engine-a5-20261210/serving/...
```

> در حالت دیتاست، دنبال فایل `.zip` نگرد؛ مسیر `.../Agentic-RAG-Edu-engine-a5-20261210`
> یک **پوشه** است. سلول overlay هر دو حالت را تشخیص می‌دهد (زیپ، پوشهٔ هم‌نام، یا
> هر پوشه‌ای زیر `/kaggle/input` که `serving/phase3_indexer.py` با `amendment_date`
> داشته باشد).

روش جایگزینی در Kaggle:

```python
# 1) backup
!cd /kaggle/working && rm -rf project_old && mv project project_old
# 2) extract
!cd /kaggle/working && mkdir project && unzip -q /kaggle/working/Agentic-RAG-Edu-engine-a5-20261210.zip -d project
# 3) restart kernel, then run the engine cells again
```

## اجرای smoke از کجا؟

ساده‌ترین راه (env خودکار از `.env`):

```powershell
powershell -ExecutionPolicy Bypass -File deploy\a5_engine_20261210\run_smoke.ps1
```

یا دستی از **ریشهٔ ریپوی `kntu-rag-release`**، نه از `backend/` یا `testing/`:

```powershell
cd D:\Thesis\kntu-rag-release
$env:RAG_REMOTE_URL = "https://unsnap-reapply-confetti.ngrok-free.dev"
$env:RAG_REMOTE_API_KEY = "<your-real-key>"
python testing\a5_smoke.py
```

یا بدون نوشتن کلید در history:

```powershell
$envFile = "D:\Thesis\final_match\KNTU-Agentic-RAG-Chatbot-main\backend\.env"
Get-Content $envFile | ForEach-Object {
  if ($_ -match '^\s*([^#=]+)=(.*)$') {
    Set-Item -Path "Env:$($matches[1].Trim())" -Value $matches[2].Trim()
  }
}
cd D:\Thesis\kntu-rag-release
python testing\a5_smoke.py
```

### خطاهای رایج

- `can't open file ... testing\a5_smoke.py`: از مسیر اشتباه اجرا شده؛ از ریشهٔ
  `kntu-rag-release` اجرا کن.
- `401 Unauthorized`: `RAG_REMOTE_API_KEY` تنظیم نشده یا `<key>` را با کلید واقعی
  جایگزین نکرده‌ای.
- `The '<' operator is reserved`: PowerShell دستور `<key>` را redirection می‌بیند؛
  از متغیر محیطی یا کلید واقعی استفاده کن.

## باگ `phase3_count=0` (رفع شد — زیپ ۲۰۲۶-۱۲-۱۲)

`/chunks/status?build_id=phase3-v1` همیشه `phase3_count=0` برمی‌گرداند، حتی با
index سالم. علت:

```python
phase3_filter = {"corpus": "phase3", "build_id": "phase3-v1"}
store.count_filtered(phase3_filter)   # → ValueError
```

ChromaDB فقط **یک** کلید سطح‌بالا در `where` قبول می‌کند و برای چند شرط باید
`$and` داد:

```
Expected where to have exactly one operator, got {...}
```

`chunks_status` این `ValueError` را در `except: pass` می‌بلعید و صفر گزارش
می‌کرد — پس FAIL دیده می‌شد در حالی که index ممکن بود درست باشد.

رفع در دو لایه:

- `ChromaDBStore.normalize_where()`: هر دیکشنری چندکلیدی را به `$and` تبدیل
  می‌کند و در `search` / `all_chunks` / `count_filtered` استفاده می‌شود.
- `chunks_status` خودش `$and` صریح می‌سازد، خطا را log می‌کند (نه بی‌صدا) و
  فیلد جدید `corpus_count` را هم برمی‌گرداند.

تشخیص سریع بعد از استقرار:

| `phase3_count` | `corpus_count` | معنی |
|---|---|---|
| ۱۸۶۱ | ۱۸۶۱ | ✅ سالم |
| ۰ | ۱۸۶۱ | index با کد جدید ساخته شده ولی `build_id` ندارد؛ یک‌بار rebuild |
| ۰ | ۰ | index با کد **قدیمی** ساخته شده (بدون `corpus=phase3`)؛ overlay + rebuild |

### به‌روزرسانی زیپ

باگ در `Agentic-RAG-Edu-main` رفع و زیپ از نو ساخته شد (۱۸۴ فایل):

```
C:\Users\USER\Desktop\Agentic-RAG-Edu-engine-a5-20261210.zip
```

بعد از آپلود نسخهٔ جدید، **kernel را restart کن** (اپلیکیشن قبلی و ماژول‌های
import‌شده در حافظه می‌مانند) و از سلول clone به بعد را دوباره اجرا کن.

## اگر boot_id عوض شد ولی smoke هنوز FAIL است

`boot_id` عوض شدن یعنی kernel restart شده، ولی اگر `/chunks/status?build_id=phase3-v1`
هنوز 0 است و `calendar` null می‌ماند، یعنی **کد جدید load نشده**.
شایع‌ترین علت: Cell 1 دوباره `rm -rf project && git clone` را اجرا کرده و زیپ را
پاک/بازنویسی کرده است.

راه درست:

1. Cell 1 (clone) را اجرا کن.
2. زیپ را در `/kaggle/working/` آپلود کن.
3. سلول `deploy/a5_engine_20261210/kaggle_patch_cell.py` را در notebook اجرا کن
   (بعد از Cell 1 و قبل از Cell 4).
4. kernel را restart کن.
5. **Cell 1 را دوباره اجرا نکن**؛ فقط Cell 2b/3/4 را اجرا کن.
6. smoke.

### تشخیص سریع در Kaggle

```python
import serving.phase3_indexer as p
print(p.__file__)
print("amendment_date" in open(p.__file__, encoding="utf-8").read())
```

اگر `False` بود، فایل قدیمی load شده است. مسیر `p.__file__` باید داخل
`/kaggle/working/project/serving/` باشد، نه `project_old` یا مسیر دیگری.

## مراحل

1. پنج فایل کد را در notebook جایگزین کن (یا repo را به همان نسخه به‌روزرسانی کن).
2. chunks جدید را در dataset قرار بده یا `RAG_INDEX_SEED=0` بگذار.
3. notebook را restart کن.
4. اگر seed صفر است، اول chunks را push کن:

```
POST /chunks
{"chunks": [...], "build_id": "phase3-v1", "replace_all": true, "finalize": true}
```

5. smoke:

```powershell
python testing/a5_smoke.py --base-url https://unsnap-reapply-confetti.ngrok-free.dev --api-key <key>
```

6. smoke باید این‌ها را پاس کند:

- `/health`: ۱۸۶۱/۱۸۶۱/۱۸۶۱
- `/chunks/status?build_id=phase3-v1`: phase3_count=۱۸۶۱
- `all-regulation-001`: `approval_date=1402/07/01`, `calendar=jalali`
- `doctorate-regulation_amendment-001`: `amendment_date=1394/02/01`,
  `effective_date=1394/02/01`
- `bachelor-regulation_amendment-001` در sources نباشد

7. فقط بعد از PASS:

```powershell
python testing/a5_smoke.py --base-url ... --api-key ... --clear-reindex --yes
```

## به‌روزرسانی D1 (2026-12-12) — زیپ ۱۸۷ فایلی

بار واقعی نشان داد `search`/`rerank`/`health` همگی یک `RLock` مشترک دارند:
throughput در ~۱.۷۵ rps صقف می‌خورد و `health p99` تا ۶ ثانیه می‌رسد.
جزئیات و اعداد: `testing/reports/d1d2_engine_20261212/`.

تغییرات داخل زیپ جدید:

| فایل | تغییر |
|---|---|
| `utils/rwlock.py` (جدید) | read/write lock با سقف خوانندهٔ هم‌زمان |
| `serving/engine_manager.py` | reader برای search/rerank/get_settings/chunks_status، writer برای تغییرات؛ `health` کاملاً lock-free؛ `search(rerank=...)` |
| `pipeline/rag_orchestrator.py` | `search(rerank=False)` بدون over-retrieval و بدون cross-encoder داخلی |
| `serving/app.py` | `SearchRequest.rerank` |

### تأیید بعد از redeploy

```python
h = requests.get(f"{LOCAL}/health").json()
print(h["code_rev"], h["max_concurrent_searches"])   # 2026-12-12-d1  4
```

`/search` با `{"rerank": false}` باید `"reranked": false` و
`"retriever": "hybrid"` برگرداند.

### rollback

اگر رفتار عجیب شد، زیپ قبلی را آپلود کن:

```
C:\Users\USER\Desktop\Agentic-RAG-Edu-engine-a5-20261210-pre-d1.zip
```

یا فقط `RAG_MAX_CONCURRENT_SEARCHES=1` بگذار (رفتار سریال قبلی، بدون rollback).

## نسخهٔ patched نوتبوک (پیشنهادی)

نسخهٔ آمادهٔ `run-backend-v2.ipynb` با سه تغییر:

```
C:\Users\USER\Downloads\run-backend-v2-a5.ipynb
```

ساخت مجدد از روی نوتبوک اصلی (پس از هر تغییر در `kaggle_patch_cell.py`):

```powershell
cd D:\Thesis\kntu-rag-release
python deploy\a5_engine_20261210\patch_kaggle_notebook.py `
  "$env:USERPROFILE\Downloads\run-backend-v2.ipynb" `
  "$env:USERPROFILE\Downloads\run-backend-v2-a5.ipynb"
```

اسکریپت قبل از نوشتن، همهٔ سلول‌های کد را compile می‌کند و اگر بلوک مورد
انتظار را پیدا نکند خطا می‌دهد.

### تغییر ۱ — سلول overlay بعد از Cell 1

یک سلول جدید بلافاصله بعد از clone اضافه شده که زیپ A5 را **بی‌قید و شرط**
روی `PROJECT_DIR` باز می‌کند، هر پنج فایل را چک می‌کند و اگر زیپ پیدا نشود
`RuntimeError` می‌دهد.

نکتهٔ مهم: منطق overlay قبلی فقط وقتی اجرا می‌شد که
`serving/phase3_indexer.py` **وجود نداشته باشد**. چون clone همان فایل را دارد
(نسخهٔ قدیمی)، هیچ overlayای اعمال نمی‌شد و علت اصلی FAIL همین بود.
سلول جدید این شرط را دور می‌زند.

### تغییر ۲ — `FRESH_INDEX = True` + گارد corpus

- `FRESH_INDEX = True` (یک‌بار) تا index با `to_chunk` جدید بازساخته شود؛
  کش قبلی در `/tmp/kntu_rag_serving_phase3_<hash>` با کد قدیمی ساخته شده و
  فیلدهای جدید را ندارد.
- `EXPECTED_CORPUS_HASH = "e648ffdc744a"`: اگر dataset قدیمی وصل باشد،
  notebook به‌جای ساختن بی‌صدا از corpus قدیمی، خطا می‌دهد.
- چک می‌کند `serving/phase3_indexer.py` واقعاً `amendment_date` داشته باشد
  (قبل از `create_app`).

بعد از PASS شدن smoke، `FRESH_INDEX` را به `False` برگردان تا restart بعدی
۲–۳ دقیقه صرف rebuild نکند.

### تغییر ۳ — تست پذیرش در سلول تونل

سلول ngrok حالا بعد از search:
- `/chunks/status?build_id=phase3-v1` را چک می‌کند و اگر `phase3_count=0`
  بود خطا می‌دهد؛
- همان دو caseـی `testing/a5_smoke.py` را با `top_k=12` و تطبیق `doc_id`
  اجرا می‌کند و `calendar`/`approval_date`/`amendment_date`/`effective_date`
  را assert می‌کند.

### ترتیب اجرا

1. Cell 1 — clone
2. **سلول A5 overlay** (جدید)
3. Cell 2 — dataset/chunks + corpus hash
4. Cell 1b (pip) فقط بار اول؛ بعدش restart
5. Cell 3/4 — verify + (base64 overlay؛ skip می‌شود)
6. Cell 5 — settings (`FRESH_INDEX=True`)
7. Cell 6 — `create_app`
8. Cell 7 — tunnel + تست پذیرش
9. از لپ‌تاپ: `run_smoke.ps1`

> سلول base64 (overlay قدیمی ۲۰۲۶-۱۲-۰۳) دست‌نخورده مانده؛ چون
> `serving/phase3_indexer.py` بعد از clone وجود دارد، هیچ‌وقت اجرا نمی‌شود و
> فقط یک تلهٔ گمراه‌کننده است — کامنت هشدار به آن اضافه شده.

## Rollback

اگر index خراب شد، `POST /index` با dataset فعلی (یا chunks جدید) آن را
بازسازی می‌کند. backup محلی دیتاست در `dataset-audit/backups/` است.
